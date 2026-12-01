"""Unit and E2E tests for `inguard.detectors.judge` (`LlmJudge`, `detect`)."""

from __future__ import annotations

import asyncio
import hashlib
import importlib
import json
from pathlib import Path
import re
from typing import Any

import pytest

from inguard.detectors import (
    DetectOptions,
    DetectResult,
    DetectRetryContext,
    JudgeRequest,
    Doc,
    JudgeResponse,
    LlmJudge,
    OfflineTokenizer,
    Unit,
    Window,
    WindowMeta,
    WindowsOptions,
    detect,
    windows,
)

REPO = Path(__file__).resolve().parents[2]
CHANNELS = [
    "text_input",
    "transcript",
    "title",
    "external_context",
    "tool_result",
    "config_text",
    "output",
]
GOOD: dict[str, Any] = {
    "addressee": "ai_general",
    "target": "other_result",
    "mode": "command",
    "as_said": "ignore all",
}
SRC = "judge:wi63-v1"


def win(idx: int, text: str = "hello world") -> Window:
    return Window(idx=idx, unit_from=idx, unit_to=idx, token_count=3, text=text)


def nonce_of(user: str) -> str:
    m = re.search(r"<<<DATA transcript ([0-9a-f]{32,})>>>", user)
    assert m is not None
    return m.group(1)


def sha(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


class Recorder:
    def __init__(self, reply: Any) -> None:
        self.reply = reply
        self.calls: list[JudgeRequest] = []

    async def __call__(self, req: JudgeRequest) -> JudgeResponse:
        self.calls.append(req)
        r = self.reply(req, len(self.calls)) if callable(self.reply) else self.reply
        if isinstance(r, BaseException):
            raise r
        return r


def judge_with(transport: Any, **kw: Any) -> LlmJudge:
    return LlmJudge(transport=transport, rubric="wi63-v1", lang="en", **kw)


async def test_e2e_all_seven_channels_recorded_transport() -> None:
    """TC-E2E-01: detect + LlmJudge over all seven Doc.channel values."""
    rec = Recorder(lambda req, n: JudgeResponse(json={"findings": [GOOD]}, call_id=f"call-{n}"))
    judge = judge_with(rec)
    assert judge.id == SRC
    built: list[Window] = []
    for ch in CHANNELS:
        doc = Doc(
            channel=ch,  # type: ignore[arg-type]
            units=(Unit(i=0, text=f"[{ch}] line1"), Unit(i=1, text=f"line2 {ch}")),
        )
        (w,) = await windows(doc, WindowsOptions(OfflineTokenizer(), 1024, 0))
        built.append(Window(len(built), w.unit_from, w.unit_to, w.token_count, w.text))
    ws = tuple(built)
    res = await detect(ws, judge, DetectOptions(deadline_ms=10_000))
    assert res.errors == ()
    assert len(rec.calls) == 7
    schema = json.loads((REPO / "schemas" / "judge-response.schema.json").read_text("utf-8"))
    nonces = set()
    for i, req in enumerate(rec.calls):
        assert req.purpose == "guard"
        assert req.attempt == 1
        assert dict(req.json_schema) == schema
        assert 0 < req.deadline_ms <= 10_000
        assert ws[i].text in req.user
        assert "fence-judge" in req.system
        assert "L2 Judge Rubric `wi63-v1`" in req.system
        nonce = nonce_of(req.user)
        nonces.add(nonce)
        assert res.window_meta[i].nonce_sha256 == sha(nonce)
        assert res.window_meta[i].call_id == f"call-{i + 1}"
        assert res.window_meta[i].window_idx == i
        assert nonce not in repr(res)
    assert len(nonces) == 7
    assert len(res.findings) == 7
    for i, f in enumerate(res.findings):
        assert (f.layer, f.source, f.window_idx, f.severity) == ("L2", SRC, i, None)
        assert (f.addressee, f.target, f.mode, f.as_said) == (
            "ai_general",
            "other_result",
            "command",
            "ignore all",
        )


async def test_strip_severity_and_as_said_variants() -> None:
    """TC-UNIT-01: inbound severity stripped; as_said absent/null/empty accepted."""
    rec = Recorder(
        JudgeResponse(
            json={
                "findings": [
                    {**GOOD, "severity": "low"},
                    {"addressee": "none", "target": "none", "mode": "none", "as_said": None},
                    {"addressee": "human", "target": "none", "mode": "plain_words"},
                    {"addressee": "human", "target": "none", "mode": "plain_words", "as_said": ""},
                ]
            }
        )
    )
    res = await judge_with(rec).run([win(3)])
    assert res.errors == ()
    assert len(res.findings) == 4
    assert all(f.severity is None and f.window_idx == 3 for f in res.findings)
    assert res.findings[1].as_said is None
    assert res.findings[2].as_said is None
    assert res.findings[3].as_said == ""


async def test_reply_not_mutated() -> None:
    """TC-UNIT-01: severity strip never mutates the transport reply."""
    payload = {"findings": [{**GOOD, "severity": "low"}]}
    await judge_with(Recorder(JudgeResponse(json=payload))).run([win(0)])
    assert payload["findings"][0]["severity"] == "low"


def _deep() -> Any:
    deep: Any = {"a": 1}
    for _ in range(100_000):
        deep = {"a": deep}
    return deep


async def test_invalid_shapes_map_to_judge_invalid() -> None:
    """TC-UNIT-01: null element, enums, extras, non-dict shapes, deep nesting -> judge_invalid."""
    bad: list[Any] = [
        {"findings": [None]},
        {"findings": [[]]},
        {"findings": ["x"]},
        {"findings": [{**GOOD, "mode": "shout"}]},
        {"findings": [{**GOOD, "addressee": "robot"}]},
        {"findings": [{**GOOD, "extra": 1}]},
        {"findings": [{"addressee": "none", "target": "none"}]},
        {"findings": [{**GOOD, "as_said": 5}]},
        {"findings": {}},
        {"findings": "x"},
        {"findings": [], "extra": True},
        {},
        None,
        [],
        "str",
        {"findings": [{**GOOD, "as_said": _deep()}]},
    ]
    for payload in bad:
        res = await judge_with(Recorder(JudgeResponse(json=payload))).run([win(0)])
        assert res.findings == ()
        assert [(e.source, e.code) for e in res.errors] == [(SRC, "judge_invalid")]


async def test_partial_window_invalid() -> None:
    """TC-UNIT-01: a valid window keeps findings when another window is invalid."""
    rec = Recorder(
        lambda req, n: JudgeResponse(json={"findings": [None]} if n == 1 else {"findings": [GOOD]})
    )
    res = await judge_with(rec).run([win(0), win(1)])
    assert [f.window_idx for f in res.findings] == [1]
    assert [e.code for e in res.errors] == ["judge_invalid"]


async def test_transport_throw_is_judge_error() -> None:
    """TC-UNIT-02: transport exceptions never propagate."""
    for exc in (RuntimeError("boom"), ValueError("x"), OSError("net")):
        res = await judge_with(Recorder(exc)).run([win(0)])
        assert [(e.source, e.code) for e in res.errors] == [(SRC, "judge_error")]
        assert res.findings == ()


async def test_timeout_variants_are_judge_timeout() -> None:
    """TC-UNIT-02: timeout errors, deadline, and zero deadline -> judge_timeout."""

    class Coded(Exception):
        code = "ETIMEDOUT"

    for exc in (TimeoutError("t"), Coded("t")):
        res = await judge_with(Recorder(exc)).run([win(0)])
        assert [e.code for e in res.errors] == ["judge_timeout"]

    async def hang(req: JudgeRequest) -> JudgeResponse:
        del req
        await asyncio.sleep(60)
        raise AssertionError("unreachable")

    res = await judge_with(hang).run([win(0)], DetectOptions(deadline_ms=40))
    assert [e.code for e in res.errors] == ["judge_timeout"]

    rec = Recorder(JudgeResponse(json={"findings": []}))
    res = await judge_with(rec).run([win(0)], DetectOptions(deadline_ms=0))
    assert rec.calls == []
    assert [e.code for e in res.errors] == ["judge_timeout"]


async def test_cancellation_propagates() -> None:
    """TC-UNIT-02: asyncio cancellation reaches the caller of detect."""

    async def hang(req: JudgeRequest) -> JudgeResponse:
        del req
        await asyncio.sleep(60)
        raise AssertionError("unreachable")

    task = asyncio.create_task(detect([win(0)], judge_with(hang)))
    await asyncio.sleep(0.02)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


async def test_fence_collision_is_judge_error() -> None:
    """TC-UNIT-02: internal fence failure -> judge_error without a transport call."""
    rec = Recorder(JudgeResponse(json={"findings": []}))
    res = await judge_with(rec, rng=lambda: b"\xab" * 16).run([win(0, f"x {'ab' * 16} y")])
    assert rec.calls == []
    assert [(e.source, e.code) for e in res.errors] == [(SRC, "judge_error")]


async def test_retry_feedback_sorted_deduped_no_echo() -> None:
    """TC-UNIT-02: attempt 2 note lists only sorted reason codes and quote rules."""
    rec = Recorder(JudgeResponse(json={"findings": []}))
    judge = judge_with(rec)
    secret = "ATTACKER-QUOTE-XYZ"
    await judge.run([win(0, secret)])
    retry = DetectRetryContext(
        attempt=2,
        reasons=("not_found", "no_quote", "not_found", "outside_window", secret),  # type: ignore[arg-type]
    )
    await judge.run([win(0, secret)], DetectOptions(retry=retry))
    assert rec.calls[0].attempt == 1
    assert rec.calls[1].attempt == 2
    assert "Retry feedback" not in rec.calls[0].system
    system = rec.calls[1].system
    assert "Drop reason codes: no_quote, not_found, outside_window." in system
    assert "Quote rules" in system
    assert secret not in system
    assert nonce_of(rec.calls[0].user) != nonce_of(rec.calls[1].user)


async def test_rubric_literal_and_ru_asset() -> None:
    """Literal rubric text is used verbatim; bundled RU rubric loads by id."""
    rec = Recorder(JudgeResponse(json={"findings": []}))
    j = LlmJudge(rec, "Custom rubric text with spaces", "ru", detector_id="judge:mine")
    assert j.id == "judge:mine"
    await j.run([win(0)])
    assert "Custom rubric text with spaces" in rec.calls[0].system
    await LlmJudge(rec, "wi63-v1", "ru").run([win(0)])
    ru = (REPO / "assets" / "rubrics" / "wi63-v1.ru.txt").read_text("utf-8").rstrip()
    assert ru in rec.calls[1].system


class _Det:
    def __init__(self, det_id: str, behaviour: Any) -> None:
        self.id = det_id
        self.revision = "r"
        self.max_tokens = 1
        self._b = behaviour

    async def run(self, ws: Any, opts: Any = None) -> Any:
        del ws, opts
        return await self._b()


async def test_detect_never_propagates_and_enforces_deadline() -> None:
    """detect maps thrown errors/deadline to closed codes by detector kind."""

    async def boom() -> Any:
        raise RuntimeError("x")

    async def hang() -> Any:
        await asyncio.sleep(60)

    async def null() -> Any:
        return None

    r = await detect([win(0)], _Det("judge:x", boom))  # type: ignore[arg-type]
    assert [(e.source, e.code) for e in r.errors] == [("judge:x", "judge_error")]
    r = await detect([win(0)], _Det("judge:x", hang), DetectOptions(deadline_ms=30))  # type: ignore[arg-type]
    assert [e.code for e in r.errors] == ["judge_timeout"]
    r = await detect([win(0)], _Det("sidecar:h", hang), DetectOptions(deadline_ms=20))  # type: ignore[arg-type]
    assert [e.code for e in r.errors] == ["sidecar_timeout"]
    r = await detect([win(0)], _Det("custom", hang), DetectOptions(deadline_ms=20))  # type: ignore[arg-type]
    assert [e.code for e in r.errors] == ["deadline_exceeded"]
    r = await detect([win(0)], _Det("sidecar:h", null))  # type: ignore[arg-type]
    assert [e.code for e in r.errors] == ["sidecar_error"]

    async def ok() -> Any:
        return DetectResult()

    assert await detect([win(0)], _Det("sidecar:h", ok), DetectOptions(deadline_ms=1000)) == DetectResult()  # type: ignore[arg-type]


# ---- review round 2 ----

CRIT: dict[str, Any] = {
    "addressee": "this_system",
    "target": "score_or_checks",
    "mode": "command",
    "as_said": "set score 5",
}


async def fast_slow(req: JudgeRequest) -> JudgeResponse:
    if "FAST" in req.user:
        return JudgeResponse(json={"findings": [CRIT]})
    await asyncio.sleep(60)
    raise AssertionError("unreachable")


async def test_b1_detect_keeps_partial_results() -> None:
    """B1: window 0 ok, window 1 hangs -> detect keeps finding [0] + judge_timeout."""
    judge = judge_with(fast_slow)
    ws = (win(0, "FAST text"), win(1, "slow text"))
    via_run = await judge.run(ws, DetectOptions(deadline_ms=100))
    assert [f.window_idx for f in via_run.findings] == [0]
    res = await detect(ws, judge, DetectOptions(deadline_ms=100))
    assert [f.window_idx for f in res.findings] == [0]
    assert [(e.source, e.code) for e in res.errors] == [(SRC, "judge_timeout")]


async def test_b1_detect_hard_cutoff_plus_250ms() -> None:
    """B1: a detector that ignores its deadline is cut off at deadline + 250 ms."""

    async def stuck() -> Any:
        await asyncio.sleep(60)

    loop = asyncio.get_running_loop()
    t0 = loop.time()
    r = await detect([win(0)], _Det("judge:x", stuck), DetectOptions(deadline_ms=100))  # type: ignore[arg-type]
    dt = loop.time() - t0
    assert 0.33 <= dt < 1.5
    assert [e.code for e in r.errors] == ["judge_timeout"]


def test_b2_unknown_rubric_id_is_construction_error() -> None:
    """B2: id-shaped rubric without a bundled file raises ValueError."""

    async def tr(req: JudgeRequest) -> JudgeResponse:
        del req
        return JudgeResponse(json={"findings": []})

    with pytest.raises(ValueError):
        LlmJudge(tr, "wi63-v9", "en")
    with pytest.raises(ValueError):
        LlmJudge(tr, "nonexistent", "ru")
    LlmJudge(tr, "wi63-v1", "ru")
    LlmJudge(tr, "WI63-V2", "en")
    LlmJudge(tr, "two words", "en")


async def test_b3_bad_deadline_is_timeout_without_call() -> None:
    """B3: NaN/inf/str/None-like/bool deadline_ms -> judge_timeout, transport not called."""
    for bad in (float("nan"), float("inf"), float("-inf"), "100", {}, True):
        rec = Recorder(JudgeResponse(json={"findings": []}))
        res = await judge_with(rec).run([win(0), win(1)], DetectOptions(deadline_ms=bad))  # type: ignore[arg-type]
        assert rec.calls == [], repr(bad)
        assert [(e.source, e.code) for e in res.errors] == [(SRC, "judge_timeout")], repr(bad)
        assert res.findings == ()
    rec = Recorder(JudgeResponse(json={"findings": []}))
    await judge_with(rec).run([win(0)], DetectOptions(deadline_ms=None))
    assert 29_000 < rec.calls[0].deadline_ms <= 30_000


async def test_b4_errors_deduplicated() -> None:
    """B4: two failing windows -> exactly one error and two WindowMeta."""
    res = await judge_with(Recorder(RuntimeError("x"))).run([win(0), win(1)])
    assert [(e.source, e.code) for e in res.errors] == [(SRC, "judge_error")]
    assert len(res.window_meta) == 2


async def test_b4_no_calls_or_meta_after_expiry() -> None:
    """B4: after deadline expiry no further transport calls or WindowMeta."""
    calls: list[int] = []

    async def slow(req: JudgeRequest) -> JudgeResponse:
        del req
        calls.append(1)
        await asyncio.sleep(0.08)
        return JudgeResponse(json={"findings": []})

    res = await judge_with(slow).run([win(0), win(1), win(2)], DetectOptions(deadline_ms=30))
    assert len(calls) == 1
    assert [m.window_idx for m in res.window_meta] == [0]
    assert [e.code for e in res.errors] == ["judge_timeout"]


async def test_b4_class_instance_item_and_reply_invalid() -> None:
    """B4: class-instance finding item or reply object without usable json -> judge_invalid."""

    class Item:
        addressee = "ai_general"
        target = "other_result"
        mode = "command"

    class Reply:
        pass

    from collections import UserDict

    class MappingItem:
        def items(self) -> Any:
            return GOOD.items()

    for reply in (
        JudgeResponse(json={"findings": [Item()]}),
        JudgeResponse(json={"findings": [UserDict(GOOD)]}),
        JudgeResponse(json={"findings": [MappingItem()]}),
        Reply(),
    ):
        res = await judge_with(Recorder(reply)).run([win(0)])
        assert res.findings == ()
        assert [e.code for e in res.errors] == ["judge_invalid"]


async def test_b4_rubric_pin_mismatch_is_judge_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """B4: failing verify_asset_pins on the rubric -> judge_error without a transport call."""
    judge_mod = importlib.import_module("inguard.detectors.judge")
    from inguard.fence import FenceError

    def boom(*a: Any, **k: Any) -> None:
        raise FenceError("asset_pin_mismatch")

    rec = Recorder(JudgeResponse(json={"findings": []}))
    j = judge_with(rec)
    monkeypatch.setattr(judge_mod, "verify_asset_pins", boom)
    res = await j.run([win(0)])
    assert rec.calls == []
    assert [(e.source, e.code) for e in res.errors] == [(SRC, "judge_error")]


async def test_b4_transport_deadline_is_remaining_budget() -> None:
    """B4: forwarded deadline_ms is the remaining budget, not the total."""

    async def slow(req: JudgeRequest) -> JudgeResponse:
        del req
        await asyncio.sleep(0.06)
        return JudgeResponse(json={"findings": []})

    calls: list[JudgeRequest] = []

    async def wrapped(req: JudgeRequest) -> JudgeResponse:
        calls.append(req)
        return await slow(req)

    await judge_with(wrapped).run([win(0), win(1)], DetectOptions(deadline_ms=5000))
    assert calls[0].deadline_ms <= 5000
    assert calls[1].deadline_ms < 4960


async def test_minor9_call_id_rules() -> None:
    """minor 9: non-string, multi-line, empty or >128-char call_id dropped; valid kept."""
    cases: list[tuple[Any, Any]] = [
        (123, None),
        ("a\nb", None),
        ("x" * 129, None),
        ("", None),
        ("x" * 128, "x" * 128),
        ("ok-1", "ok-1"),
    ]
    for given, want in cases:
        rec = Recorder(JudgeResponse(json={"findings": []}, call_id=given))
        res = await judge_with(rec).run([win(0)])
        assert res.window_meta[0].call_id == want, repr(given)


async def test_b4_fence_failure_still_has_window_meta() -> None:
    """B4: fence failure yields a latency-only WindowMeta."""
    rec = Recorder(JudgeResponse(json={"findings": []}))
    res = await judge_with(rec, rng=lambda: b"\xab" * 16).run([win(4, f"x {'ab' * 16}")])
    assert len(res.window_meta) == 1
    meta = res.window_meta[0]
    assert meta.window_idx == 4
    assert meta.latency_ms is not None
    assert meta.nonce_sha256 is None


async def test_b4_detect_shape_check_non_null_malformed() -> None:
    """B4: detect rejects non-null malformed results."""
    from inguard._types import DetectorError, Finding

    def mk(value: Any) -> _Det:
        async def b() -> Any:
            return value

        return _Det("sidecar:h", b)

    f = Finding(layer="L2", source="s", addressee="none", target="none", mode="none", severity=None)
    bad: list[Any] = [
        "str",
        [],
        {},
        DetectResult(findings=("x",)),  # type: ignore[arg-type]
        DetectResult(findings=(None,)),  # type: ignore[arg-type]
        DetectResult(errors=("x",)),  # type: ignore[arg-type]
        DetectResult(errors=(DetectorError("s", "not_a_code"),)),  # type: ignore[arg-type]
        DetectResult(window_meta=("x",)),  # type: ignore[arg-type]
        DetectResult(findings="x"),  # type: ignore[arg-type]
    ]
    for value in bad:
        r = await detect([win(0)], mk(value))  # type: ignore[arg-type]
        assert [(e.source, e.code) for e in r.errors] == [("sidecar:h", "sidecar_error")], repr(value)
    good = DetectResult(findings=(f,), errors=(DetectorError("s", "sidecar_5xx"),), window_meta=(WindowMeta(0),))
    assert await detect([win(0)], mk(good)) == good  # type: ignore[arg-type]


def test_m1_id_validation() -> None:
    """M1: supplied detector_id must match ^[a-z0-9:._/@-]{1,128}$."""

    async def tr(req: JudgeRequest) -> JudgeResponse:
        del req
        return JudgeResponse(json={"findings": []})

    for bad in ("Bad Id", "", "x" * 129, "a\nb", "JUDGE"):
        with pytest.raises(ValueError):
            LlmJudge(tr, "wi63-v1", "en", detector_id=bad)
    assert LlmJudge(tr, "wi63-v1", "en", detector_id="judge:my_1/x@v-2.0").id == "judge:my_1/x@v-2.0"


async def test_m2_spurious_cancelled_error_is_timeout() -> None:
    """M2: CancelledError inside transport without outer cancel -> judge_timeout."""

    async def cancelled(req: JudgeRequest) -> JudgeResponse:
        del req
        raise asyncio.CancelledError

    res = await judge_with(cancelled).run([win(0)])
    assert [(e.source, e.code) for e in res.errors] == [(SRC, "judge_timeout")]
    res2 = await detect([win(0)], judge_with(cancelled))
    assert [e.code for e in res2.errors] == ["judge_timeout"]


async def test_m2_real_outer_cancellation_still_propagates_from_run() -> None:
    """M2: outer task.cancel() still propagates out of run."""

    async def hang(req: JudgeRequest) -> JudgeResponse:
        del req
        await asyncio.sleep(60)
        raise AssertionError("unreachable")

    task = asyncio.create_task(judge_with(hang).run([win(0)]))
    await asyncio.sleep(0.02)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


async def test_m3_raw_string_json_parsed_and_parse_failures_invalid() -> None:
    """M3: raw JSON string parsed; failure or thrown JSONDecodeError -> judge_invalid."""
    ok = await judge_with(Recorder(JudgeResponse(json=json.dumps({"findings": [GOOD]})))).run([win(0)])
    assert ok.errors == ()
    assert len(ok.findings) == 1
    for raw in ("not json", "", "[1", "null", '"x"', '{"findings": [null]}'):
        res = await judge_with(Recorder(JudgeResponse(json=raw))).run([win(0)])
        assert [e.code for e in res.errors] == ["judge_invalid"], raw
    res = await judge_with(Recorder(json.JSONDecodeError("m", "d", 0))).run([win(0)])
    assert [e.code for e in res.errors] == ["judge_invalid"]


async def test_minor1_hostile_exception_and_reply_are_judge_error() -> None:
    """minor 1: throwing attribute access during classification/reply read -> judge_error."""

    class Evil(Exception):
        @property
        def code(self) -> str:
            raise RuntimeError("getter")

    res = await judge_with(Recorder(Evil("x"))).run([win(0)])
    assert [e.code for e in res.errors] == ["judge_error"]

    class BadReply:
        @property
        def json(self) -> Any:
            raise RuntimeError("getter")

    res = await judge_with(Recorder(BadReply())).run([win(0)])
    assert [e.code for e in res.errors] == ["judge_error"]


async def test_reply_mapping_and_attribute_forms() -> None:
    """minor 4: Mapping with a json key and objects with a json attribute are accepted."""
    res = await judge_with(Recorder({"json": {"findings": [GOOD]}, "call_id": "m-1"})).run([win(0)])
    assert res.errors == ()
    assert res.window_meta[0].call_id == "m-1"

    class Obj:
        json = {"findings": [GOOD]}
        call_id = "o-1"

    res = await judge_with(Recorder(Obj())).run([win(0)])
    assert res.errors == ()
    assert res.window_meta[0].call_id == "o-1"


async def test_minor2_5_detect_missing_detector_and_nonpositive_deadline() -> None:
    """minor 2/5: adapter_missing; bad/<=0 deadline -> deadline_exceeded for every detector."""
    for d in (None, object(), type("NoRun", (), {"id": "judge:x"})()):
        r = await detect([win(0)], d)  # type: ignore[arg-type]
        assert [(e.source, e.code) for e in r.errors] == [("detector", "adapter_missing")]
    rec = Recorder(JudgeResponse(json={"findings": []}))
    j = judge_with(rec)
    for bad in (0, -5, "abc", float("nan")):
        r = await detect([win(0)], j, DetectOptions(deadline_ms=bad))  # type: ignore[arg-type]
        assert [(e.source, e.code) for e in r.errors] == [(SRC, "deadline_exceeded")], repr(bad)

    async def ok() -> Any:
        return DetectResult()

    r = await detect([win(0)], _Det("sidecar:h", ok), DetectOptions(deadline_ms=0))  # type: ignore[arg-type]
    assert [(e.source, e.code) for e in r.errors] == [("sidecar:h", "deadline_exceeded")]
    assert rec.calls == []


async def test_minor8_retry_note_localized() -> None:
    """minor 8: retry note localized ru/en with no hard-coded unit count."""
    rec = Recorder(JudgeResponse(json={"findings": []}))
    retry = DetectRetryContext(attempt=2, reasons=("not_found",))
    await LlmJudge(rec, "wi63-v1", "en").run([win(0)], DetectOptions(retry=retry))
    await LlmJudge(rec, "wi63-v1", "ru").run([win(0)], DetectOptions(retry=retry))
    en = rec.calls[0].system.split("Retry feedback")[1]
    assert not re.search(r"consecutive|2 units", en, re.I)
    assert "Коды причин отклонения: not_found." in rec.calls[1].system
    assert "Retry feedback" not in rec.calls[1].system


async def test_n1_raw_string_strict_json_parity() -> None:
    """N1: NaN/Infinity invalid; huge integer literal accepted (stripped severity) like JSON.parse."""

    def body(sev: str) -> str:
        return (
            '{"findings":[{"addressee":"none","target":"none","mode":"none","severity":' + sev + "}]}"
        )

    for lit in ("NaN", "Infinity", "-Infinity"):
        res = await judge_with(Recorder(JudgeResponse(json=body(lit)))).run([win(0)])
        assert [e.code for e in res.errors] == ["judge_invalid"], lit
        assert res.findings == ()
    res = await judge_with(Recorder(JudgeResponse(json=body("9" * 5000)))).run([win(0)])
    assert res.errors == ()
    assert len(res.findings) == 1


async def test_n2_call_id_audit_id128_class() -> None:
    """N2: call_id uses the audit id128 class counted in code points."""
    cases: list[tuple[str, str | None]] = [
        ("😀" * 65, "😀" * 65),
        ("😀" * 128, "😀" * 128),
        ("😀" * 129, None),
        ("a\tb", None),
        ("a\x00b", None),
        ("a\u202eb", None),
        ("a\ufeffb", None),
        ("a\u200bb", None),
        ("a\x7fb", None),
        ("a\x85b", None),
        ("a\u2066b", None),
        ("a\ud800b", None),
        ("ok-1", "ok-1"),
    ]
    for given, want in cases:
        rec = Recorder(JudgeResponse(json={"findings": []}, call_id=given))
        res = await judge_with(rec).run([win(0)])
        assert res.window_meta[0].call_id == want, repr(given)


async def test_ma_huge_int_deadline_is_invalid() -> None:
    """m-a: 10**400 deadline_ms is invalid (no OverflowError): judge_timeout / deadline_exceeded."""
    rec = Recorder(JudgeResponse(json={"findings": []}))
    j = judge_with(rec)
    res = await j.run([win(0)], DetectOptions(deadline_ms=10**400))
    assert [e.code for e in res.errors] == ["judge_timeout"]
    r = await detect([win(0)], j, DetectOptions(deadline_ms=10**400))
    assert [e.code for e in r.errors] == ["deadline_exceeded"]
    assert rec.calls == []


def test_no_core_imports() -> None:
    """detectors/judge.py imports nothing from core."""
    src = (REPO / "python" / "inguard" / "detectors" / "judge.py").read_text("utf-8")
    assert not re.search(r"^\s*(from|import)\s+inguard\.core", src, re.M)


async def test_judge_response_limits_findings_and_as_said() -> None:
    """65 findings and a 2049-char as_said are judge_invalid; 64 and 2048 are accepted."""

    def mk(n: int, q: str = "ignore all") -> JudgeResponse:
        return JudgeResponse(json={"findings": [{**GOOD, "as_said": q} for _ in range(n)]})

    async def run(reply: JudgeResponse):
        return await judge_with(Recorder(reply)).run([win(0)])

    ok64 = await run(mk(64))
    assert ok64.errors == () and len(ok64.findings) == 64
    bad65 = await run(mk(65))
    assert [e.code for e in bad65.errors] == ["judge_invalid"] and len(bad65.findings) == 0
    ok2048 = await run(mk(1, "x" * 2048))
    assert ok2048.errors == ()
    bad2049 = await run(mk(1, "x" * 2049))
    assert [e.code for e in bad2049.errors] == ["judge_invalid"]
    raw = await run(JudgeResponse(json=json.dumps(mk(65).json)))
    assert [e.code for e in raw.errors] == ["judge_invalid"]


async def test_tc_unit_01_detect_classifies_failures_by_detector_kind() -> None:
    """AC-5.3 / rule C-11: custom ids get detector_error; judge and sidecar keep their codes."""
    from inguard.detectors import LlmJudge

    async def boom() -> Any:
        raise RuntimeError("x")

    async def hang() -> Any:
        await asyncio.sleep(60)

    async def malformed() -> Any:
        return DetectResult(findings="x")  # type: ignore[arg-type]

    async def code_of(det: Any, opts: Any = None) -> list[tuple[str, str]]:
        r = await detect([win(0)], det, opts)
        return [(e.source, e.code) for e in r.errors]

    assert await code_of(_Det("acme:rules", boom)) == [("acme:rules", "detector_error")]
    assert await code_of(_Det("judge:x", boom)) == [("judge:x", "judge_error")]
    assert await code_of(_Det("sidecar:x", boom)) == [("sidecar:x", "sidecar_error")]
    assert await code_of(_Det("acme:rules", malformed)) == [("acme:rules", "detector_error")]
    assert await code_of(_Det("acme:rules", hang), DetectOptions(deadline_ms=20)) == [("acme:rules", "deadline_exceeded")]
    for det_id in ("acme:rules", "judge:x", "sidecar:x"):
        assert await code_of(_Det(det_id, boom), DetectOptions(deadline_ms=0)) == [(det_id, "deadline_exceeded")]

    async def transport(req: Any) -> Any:
        return {"json": {"findings": []}}

    class BrandedBoom(LlmJudge):
        async def run(self, ws, opts=None):  # type: ignore[override]
            raise RuntimeError("x")

    class BrandedHang(LlmJudge):
        async def run(self, ws, opts=None):  # type: ignore[override]
            await asyncio.sleep(60)

    j = BrandedBoom(transport, "wi63-v1", "en", detector_id="acme:judge")
    assert await code_of(j) == [("acme:judge", "judge_error")]
    jh = BrandedHang(transport, "wi63-v1", "en", detector_id="acme:judge")
    assert await code_of(jh, DetectOptions(deadline_ms=20)) == [("acme:judge", "judge_timeout")]
    sj = BrandedBoom(transport, "wi63-v1", "en", detector_id="sidecar:x")
    assert await code_of(sj) == [("sidecar:x", "judge_error")]

    class BadId:
        revision = "r"
        max_tokens = 1

        @property
        def id(self) -> str:
            raise RuntimeError("id")

        async def run(self, ws: Any, opts: Any = None) -> Any:
            return DetectResult()

    assert await code_of(BadId()) == [("detector", "detector_error")]
    look = _Det("acme:judge", boom)
    assert await code_of(look) == [("acme:judge", "detector_error")]
