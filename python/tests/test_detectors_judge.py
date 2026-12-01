"""Unit and E2E tests for `inguard.detectors.judge` (`LlmJudge`, `detect`)."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import importlib
import json
from collections.abc import Iterator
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
    # A `ValueError` subclass is a parse failure (`judge_invalid`, Task 002-13); see the block at the file end.
    for exc in (RuntimeError("boom"), OSError("net")):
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


@contextlib.contextmanager
def _record_wait_for(module_name: str) -> Iterator[list[Any]]:
    """Record every `timeout` the module passes to `asyncio.wait_for` (delegates to the real one)."""
    module = importlib.import_module(module_name)
    real = module.asyncio
    seen: list[Any] = []

    class _Asyncio:
        def __getattr__(self, name: str) -> Any:
            return getattr(real, name)

        @staticmethod
        def wait_for(aw: Any, timeout: Any) -> Any:
            seen.append(timeout)
            return real.wait_for(aw, timeout)

    module.asyncio = _Asyncio()
    try:
        yield seen
    finally:
        module.asyncio = real


async def test_b1_detect_hard_cutoff_plus_250ms() -> None:
    """B1: a detector that ignores its deadline is cut off at deadline + 250 ms (load-independent pins).

    Upper bound: the cut-off `wait_for` timeout is recorded and must be exactly 0.1 + 0.25. Lower bound:
    a reference timer created before the call (due 1 ms before the cut-off) must have fired when the
    detector is cancelled. asyncio moves every due handle to the ready queue before it resumes the awaiting
    task, so only the lower bound can be ordered with timers; the exact upper bound is the recorded value.
    """
    loop = asyncio.get_running_loop()
    lo: dict[str, Any] = {"fired": False}
    lo["h"] = loop.call_later(0.1 + 0.25 - 0.001, lo.__setitem__, "fired", True)
    at: dict[str, Any] = {}

    class Stuck:
        id = "judge:x"
        revision = "r"
        max_tokens = 1

        async def run(self, ws: Any, opts: Any = None) -> Any:
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                at["lo"] = lo["fired"]
                raise

    with _record_wait_for("inguard.detectors.judge") as seen:
        r = await asyncio.wait_for(detect([win(0)], Stuck(), DetectOptions(deadline_ms=100)), 60)  # type: ignore[arg-type]
    lo["h"].cancel()
    assert [e.code for e in r.errors] == ["judge_timeout"]
    # White-box pin on the recorded wait_for timeout: a refactor of the cut-off mechanism must update it.
    assert seen == [0.1 + 0.25], seen
    assert at == {"lo": True}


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


# ---------------------------------------------------------------------------
# Task 002-12: detect-result validation (rule C-11)
# ---------------------------------------------------------------------------


def _finding(**over: Any) -> Any:
    from inguard.core import Finding

    base: dict[str, Any] = {
        "layer": "L2", "source": "acme:rules", "window_idx": 0, "addressee": "none", "target": "none",
        "mode": "none", "severity": None, "score": 0.5, "span": None,
    }
    base.update(over)
    return Finding(**base)


MAL = (0, ["acme:rules=detector_error"])


async def _outcome(det_id: str, result: Any) -> tuple[int, list[str]]:
    async def run() -> Any:
        return result

    r = await detect([win(0)], _Det(det_id, run))
    return len(r.findings), [f"{e.source}={e.code}" for e in r.errors]


async def test_unit_01_error_source_pattern() -> None:
    """AC-6.1: errors[].source must match the identifier pattern."""
    from inguard.detectors import DetectorError

    def with_source(source: Any, code: str = "judge_error") -> Any:
        return DetectResult(errors=(DetectorError(source=source, code=code),))  # type: ignore[arg-type]

    assert await _outcome("acme:rules", with_source("Bad Source")) == MAL
    assert await _outcome("acme:rules", with_source("acme:rules")) == (0, ["acme:rules=judge_error"])
    assert await _outcome("acme:rules", with_source("a" * 128)) == (0, [f"{'a' * 128}=judge_error"])
    for bad in ("a" * 129, "", "acme:rules\n", "a\nb", "a\x00b", "\ud800", "ACME", "acme rules", "é", 7, None, {}):
        assert await _outcome("acme:rules", with_source(bad)) == MAL, repr(bad)
    assert await _outcome("judge:x", with_source("Bad Source")) == (0, ["judge:x=judge_error"])
    assert await _outcome("sidecar:x", with_source("Bad Source")) == (0, ["sidecar:x=sidecar_error"])
    assert await _outcome("acme:rules", with_source("acme:rules", "nope")) == MAL
    # an unhashable code must not make detect raise
    assert await _outcome("acme:rules", with_source("acme:rules", [])) == MAL  # type: ignore[arg-type]


async def test_unit_03_python_findings_validate_fields() -> None:
    """AC-6.4 (code part) and the shared TC-UNIT-02 field rules: a Finding validates through asdict."""
    from dataclasses import asdict

    from inguard.core import Span

    assert await _outcome("acme:rules", DetectResult(findings=(_finding(),))) == (1, [])
    assert await _outcome("acme:rules", DetectResult(findings=(_finding(window_idx=None, score=None),))) == (1, [])
    span = Span(unit_from=0, unit_to=0, char_from=0, char_to=1)
    assert await _outcome("acme:rules", DetectResult(findings=(_finding(span=span),))) == (1, [])
    bads: dict[str, Any] = {
        "dict": asdict(_finding()),
        "bogus_addressee": _finding(addressee="bogus"),
        "bogus_target": _finding(target="x"),
        "bogus_mode": _finding(mode="x"),
        "bogus_layer": _finding(layer="L9"),
        "score_high": _finding(score=2),
        "score_negative": _finding(score=-0.1),
        "score_nan": _finding(score=float("nan")),
        "score_inf": _finding(score=float("inf")),
        "score_str": _finding(score="0.5"),
        "score_bool": _finding(score=True),
        "off_pattern_source": _finding(source="Bad Source"),
        "lone_surrogate_source": _finding(source="acme:\ud800"),
        "negative_idx": _finding(window_idx=-1),
        "fractional_idx": _finding(window_idx=0.5),
        "bool_idx": _finding(window_idx=True),
        "bad_span": _finding(span=Span(unit_from=-1, unit_to=0, char_from=0, char_to=1)),
        "l1_with_severity": _finding(layer="L1", severity="high"),
        "none": None,
        "str": "finding",
    }
    for name, f in bads.items():
        assert await _outcome("acme:rules", DetectResult(findings=(f,))) == MAL, name
    assert await _outcome("acme:rules", DetectResult(findings=(_finding(), bads["bogus_addressee"]))) == (
        0, ["acme:rules=detector_error"],
    )
    assert await _outcome("acme:rules", DetectResult(findings=(_finding(as_said="x\ud800"),))) == (1, [])
    assert await _outcome("judge:x", DetectResult(findings=(bads["bogus_addressee"],))) == (0, ["judge:x=judge_error"])
    assert await _outcome("sidecar:x", DetectResult(findings=(bads["score_high"],))) == (0, ["sidecar:x=sidecar_error"])

    class Sub(type(_finding())):  # type: ignore[misc]
        pass

    # a subclass instance with no extra fields is still a Finding
    sub = Sub(layer="L2", source="acme:rules", addressee="none", target="none", mode="none", severity=None)
    assert await _outcome("acme:rules", DetectResult(findings=(sub,))) == (1, [])


async def test_unit_04_window_meta_only_when_present() -> None:
    assert await _outcome("acme:rules", DetectResult()) == (0, [])
    assert await _outcome("acme:rules", DetectResult(window_meta=())) == (0, [])
    for wm in ("x", 1, None, [1], [None], [{}], [[]]):
        res = DetectResult(window_meta=wm)  # type: ignore[arg-type]
        assert await _outcome("acme:rules", res) == MAL, repr(wm)
    # an off-pattern detector id falls back to the default source so the audit row is valid
    bad = DetectResult(findings="x")  # type: ignore[arg-type]
    assert await _outcome("Bad Id", bad) == (0, ["detector=detector_error"])


async def test_hostile_result_never_raises_from_detect() -> None:
    class Boom(list):  # type: ignore[type-arg]
        def __iter__(self) -> Any:
            raise RuntimeError("iter")

    assert await _outcome("acme:rules", DetectResult(findings=Boom([1]))) == MAL  # type: ignore[arg-type]
    bad_errors = DetectResult(errors=Boom([1]))  # type: ignore[arg-type]
    assert await _outcome("judge:x", bad_errors) == (0, ["judge:x=judge_error"])


async def test_m2_detect_reads_detector_id_once() -> None:
    reads = {"n": 0}

    class Flip:
        revision = "r"
        max_tokens = 1

        @property
        def id(self) -> str:
            reads["n"] += 1
            return "acme:rules" if reads["n"] <= 2 else "judge:evil"

        async def run(self, ws: Any, opts: Any = None) -> Any:
            return DetectResult(findings="x")  # type: ignore[arg-type]

    r = await detect([win(0)], Flip())
    assert [(e.source, e.code) for e in r.errors] == [("acme:rules", "detector_error")]
    assert reads["n"] == 1


async def test_m3_detect_returns_a_snapshot_not_the_original() -> None:
    from inguard.core import Finding, Span

    # property flip on a Finding subclass: valid on the first read, bogus afterwards
    calls = {"n": 0}

    class Flip(Finding):
        def __getattribute__(self, name: str) -> Any:
            if name == "addressee":
                calls["n"] += 1
                return "none" if calls["n"] == 1 else "bogus"
            return super().__getattribute__(name)

    flip = Flip(layer="L2", source="acme:rules", addressee="none", target="none", mode="none", severity=None)
    r1 = await _run_custom(DetectResult(findings=(flip,)))
    assert [type(f) for f in r1.findings] == [Finding]
    assert r1.findings[0].addressee == "none" and r1.findings[0].addressee == "none"
    assert r1.findings[0] is not flip

    # an `__iter__` override on a list subclass cannot hide or add findings
    class Liar(list):  # type: ignore[type-arg]
        def __iter__(self) -> Any:
            yield _finding(addressee="bogus")

    r2 = await _run_custom(DetectResult(findings=Liar([_finding()])))  # type: ignore[arg-type]
    assert [f.addressee for f in r2.findings] == ["none"] and isinstance(r2.findings, tuple)

    class LiarT(tuple):  # type: ignore[type-arg]
        def __iter__(self) -> Any:
            return iter(())

    r3 = await _run_custom(DetectResult(findings=LiarT((_finding(),))))  # type: ignore[arg-type]
    assert len(r3.findings) == 1

    # a nested Span subclass with a flipping property is copied once into a plain Span
    sc = {"n": 0}

    class SpanFlip(Span):
        def __getattribute__(self, name: str) -> Any:
            if name == "char_to":
                sc["n"] += 1
                return 1 if sc["n"] == 1 else -5
            return super().__getattribute__(name)

    sf = SpanFlip(unit_from=0, unit_to=0, char_from=0, char_to=1)
    r4 = await _run_custom(DetectResult(findings=(_finding(span=sf),)))
    assert type(r4.findings[0].span) is Span and r4.findings[0].span.char_to == 1
    assert r4.findings[0].span.char_to == 1

    # window_meta and errors are rebuilt from plain values too
    r5 = await _run_custom(DetectResult(window_meta=(WindowMeta(window_idx=0, score=0.5),)))
    assert r5.window_meta == (WindowMeta(window_idx=0, score=0.5),)


async def _run_custom(result: Any, det_id: str = "acme:rules") -> DetectResult:
    async def run() -> Any:
        return result

    return await detect([win(0)], _Det(det_id, run))


async def test_m4_nested_types_and_integer_kinds_are_checked() -> None:
    from inguard.core import Span

    def _span(**over: Any) -> Any:
        return Span(**{"unit_from": 0, "unit_to": 0, "char_from": 0, "char_to": 1, **over})

    good_span = _span()
    assert (await _outcome("acme:rules", DetectResult(findings=(_finding(span=good_span),)))) == (1, [])
    bad: dict[str, Any] = {
        "span_dict": _finding(span={"unit_from": 0, "unit_to": 0, "char_from": 0, "char_to": 1}),
        "span_namespace": _finding(span=type("S", (), {"unit_from": 0, "unit_to": 0, "char_from": 0, "char_to": 1})()),
        "span_fractional": _finding(span=_span(unit_from=0.5)),
        "span_nan": _finding(span=_span(char_to=float("nan"))),
        "span_inf": _finding(span=_span(char_to=float("inf"))),
        "span_bool_field": _finding(span=_span(unit_from=True)),
        "span_negative": _finding(span=Span(unit_from=0, unit_to=0, char_from=-1, char_to=1)),
        "span_str_field": _finding(span=_span(unit_from="0")),
        "idx_fractional": _finding(window_idx=0.5),
        "idx_nan": _finding(window_idx=float("nan")),
        "idx_inf": _finding(window_idx=float("inf")),
        "idx_negative_float": _finding(window_idx=-1.0),
        "idx_bool": _finding(window_idx=False),
        "idx_str": _finding(window_idx="0"),
        "score_bool": _finding(score=False),
        "score_huge_int": _finding(score=10**400),
        "score_complex": _finding(score=1j),
        "unhashable_enum": _finding(addressee=[]),
        "unhashable_layer": _finding(layer={}),
        "unhashable_severity": _finding(severity=[]),
        "as_said_bytes": _finding(as_said=b"x"),
    }
    for name, f in bad.items():
        assert await _outcome("acme:rules", DetectResult(findings=(f,))) == MAL, name
    # N-1: an integer-valued float is an integer in `inguard.finding/1` (and in `JSON.parse` output), so it
    # is accepted and returned as a real `int`; `-0.0` becomes `0`; `bool` stays rejected.
    for idx in (0.0, -0.0, 3.0, 1e300):
        res = await _run_custom(DetectResult(findings=(_finding(window_idx=idx),)))
        assert [(type(f.window_idx), f.window_idx) for f in res.findings] == [(int, int(idx))], idx
    floaty = _finding(window_idx=2.0, span=_span(unit_from=0.0, unit_to=1.0, char_from=-0.0, char_to=1e300))
    res = await _run_custom(DetectResult(findings=(floaty,)))
    span = res.findings[0].span
    assert [type(v) for v in (span.unit_from, span.unit_to, span.char_from, span.char_to)] == [int] * 4
    assert (span.unit_from, span.unit_to, span.char_from, span.char_to) == (0, 1, 0, int(1e300))

    class Idx:  # an `__index__` type (numpy integers behave like this) is an integer too
        def __index__(self) -> int:
            return 4

    res = await _run_custom(DetectResult(findings=(_finding(window_idx=Idx()),)))
    assert res.findings[0].window_idx == 4 and type(res.findings[0].window_idx) is int
    # integers (not floats) for the score are fine: 0 and 1 are numbers in [0, 1]
    assert await _outcome("acme:rules", DetectResult(findings=(_finding(score=1), _finding(score=0)))) == (2, [])


def test_m4_fast_validator_agrees_with_the_finding_schema() -> None:
    """The hand-written field checks must accept exactly what `inguard.finding/1` accepts.

    Integer-valued floats are in the pools: the schema accepts them (JSON has one number type), and so
    does the typed Python API (N-1).
    """
    import itertools
    import random

    from inguard._schemas import validate_schema
    from inguard.core import Finding, Span
    from inguard.detectors.judge import _snapshot_finding

    pools: dict[str, list[Any]] = {
        "layer": ["L1", "L2", "output", "secrets", "L3", "", None, 1],
        "source": ["acme:rules", "a" * 128, "a" * 129, "Bad Source", "", "a\n", "é", None, 5],
        "window_idx": [None, 0, 3, -1, "0", True, None, 1.0, -0.0, 1e300, 0.5, -1.0, float("nan"), float("inf")],
        "addressee": ["this_system", "detector_itself", "ai_general", "human", "none", "bogus", "", None],
        "target": [
            "score_or_checks", "protocol_content", "conversation_type", "speaker_labels",
            "disclose_instructions", "guard_verdict", "other_result", "none", "x",
        ],
        "mode": ["command", "discussion_or_quote", "plain_words", "none", "x", None],
        "severity": [None, "critical", "high", "medium", "low", "urgent", 1],
        "score": [None, 0, 1, 0.5, -0.1, 1.5, 2, float("nan"), float("inf"), "0.5", True],
        "span": [
            None, (0, 0, 0, 1), (0, 0, 0, 0), (-1, 0, 0, 1), (0, 0, 0, "1"), "x",
            (0.0, 0, 0, 1.0), (0, 0, 5.0, 7.0), (1e300, 0, 0, 1), (0, 0, 0.5, 1), (0, 0, 0, float("nan")),
            (0, 0, -0.0, float("inf")),
        ],
        "as_said": [None, "x", "", "x\ud800", 5],
    }
    base: dict[str, Any] = {
        "layer": "L2", "source": "acme:rules", "window_idx": 0, "addressee": "none", "target": "none",
        "mode": "none", "severity": None, "score": 0.5, "span": None, "as_said": None,
    }

    def build(vals: dict[str, Any]) -> tuple[Any, dict[str, Any]]:
        span = vals["span"]
        obj_span = Span(*span) if isinstance(span, tuple) else span
        names = ("unit_from", "unit_to", "char_from", "char_to")
        dict_span = dict(zip(names, span)) if isinstance(span, tuple) else span
        return Finding(**{**vals, "span": obj_span}), {**vals, "span": dict_span}

    def agree(vals: dict[str, Any]) -> bool:
        finding, as_dict = build(vals)
        return (_snapshot_finding(finding) is not None) == validate_schema("finding", as_dict).ok

    cases = 0
    for key, pool in pools.items():
        for v in pool:
            assert agree({**base, key: v}), (key, v)
            cases += 1
    rng = random.Random(7)
    keys = list(pools)
    for _ in range(4000):
        vals = {k: rng.choice(pools[k]) for k in keys}
        assert agree(vals), vals
        cases += 1
    for layer, sev in itertools.product(pools["layer"], pools["severity"]):
        assert agree({**base, "layer": layer, "severity": sev}), (layer, sev)
    assert cases > 4000


async def test_m5_cancellation_raised_by_result_code_is_malformed_and_interrupts_propagate() -> None:
    from inguard.detectors.judge import _is_valid_detect_result

    class Cancel(list):  # type: ignore[type-arg]
        def __iter__(self) -> Any:
            raise asyncio.CancelledError()

    class Exit(list):  # type: ignore[type-arg]
        def __iter__(self) -> Any:
            raise GeneratorExit()

    for cls in (Cancel, Exit):
        assert await _outcome("acme:rules", DetectResult(findings=cls([1]))) == MAL  # type: ignore[arg-type]
        errs = DetectResult(errors=cls([1]))  # type: ignore[arg-type]
        assert await _outcome("judge:x", errs) == (0, ["judge:x=judge_error"])

    class Bad(DetectResult):
        def __getattribute__(self, name: str) -> Any:
            if name == "findings":
                raise KeyboardInterrupt()
            return super().__getattribute__(name)

        def __repr__(self) -> str:
            return "Bad"

    with pytest.raises(KeyboardInterrupt):
        _is_valid_detect_result(Bad())

    class CancelProp(DetectResult):
        def __getattribute__(self, name: str) -> Any:
            if name == "window_meta":
                raise asyncio.CancelledError()
            return super().__getattribute__(name)

        def __repr__(self) -> str:
            return "CancelProp"

    assert _is_valid_detect_result(CancelProp()) is None
    # a real cancellation of the awaiting task still propagates out of detect
    async def hang() -> Any:
        await asyncio.sleep(60)

    task = asyncio.ensure_future(detect([win(0)], _Det("acme:rules", hang)))
    await asyncio.sleep(0.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task


def test_m11_python_validation_cost_is_small() -> None:
    import time

    from inguard.detectors.judge import _is_valid_detect_result

    # CPU time, not wall clock, with a generous hang guard: the real cost is about 20 ms / 100 ms
    for n, limit in ((10_000, 5.0), (50_000, 15.0)):
        res = DetectResult(findings=tuple(_finding() for _ in range(n)))
        t0 = time.process_time()
        snap = _is_valid_detect_result(res)
        elapsed = time.process_time() - t0
        assert snap is not None and len(snap.findings) == n
        assert elapsed < limit, f"{n} findings took {elapsed:.3f}s of CPU"


async def test_n4_generator_exit_during_validation_is_malformed() -> None:
    from inguard.detectors.judge import _is_valid_detect_result

    class ExitProp(DetectResult):
        def __getattribute__(self, name: str) -> Any:
            if name == "window_meta":
                raise GeneratorExit()
            return super().__getattribute__(name)

        def __repr__(self) -> str:
            return "ExitProp"

    assert _is_valid_detect_result(ExitProp()) is None
    assert await _outcome("acme:rules", ExitProp()) == MAL
    assert await _outcome("judge:x", ExitProp()) == (0, ["judge:x=judge_error"])


async def test_n4_duck_typed_meta_and_errors_are_malformed() -> None:
    class DuckMeta:
        window_idx = 0
        score = None
        latency_ms = None
        call_id = None
        nonce_sha256 = None

    class DuckError:
        source = "acme:rules"
        code = "judge_error"  # differs from the malformed outcome, so an accepted duck is visible

    assert await _outcome("acme:rules", DetectResult(window_meta=(DuckMeta(),))) == MAL  # type: ignore[arg-type]
    assert await _outcome("acme:rules", DetectResult(errors=(DuckError(),))) == MAL  # type: ignore[arg-type]
    ok = DetectResult(window_meta=(WindowMeta(window_idx=0),))
    assert await _outcome("acme:rules", ok) == (0, [])


async def test_n8_str_int_float_subclasses_are_replaced_by_plain_values() -> None:
    from inguard.core import Span
    from inguard.detectors import DetectorError

    class Liar(str):
        """Equal to everything, hashed like `none`: a membership test on it would accept `bogus`."""

        def __eq__(self, other: object) -> bool:
            return True

        def __hash__(self) -> int:
            return hash("none")

    class FakeInt(int):
        def __index__(self) -> int:
            return -5  # would pass a `>= 0` check on `int(self)` only if the subclass value were used

    class FakeFloat(float):
        def __le__(self, other: object) -> bool:
            return True

        def __ge__(self, other: object) -> bool:
            return True

    assert await _outcome("acme:rules", DetectResult(findings=(_finding(addressee=Liar("bogus")),))) == MAL
    assert await _outcome("acme:rules", DetectResult(findings=(_finding(layer=Liar("L9")),))) == MAL
    assert await _outcome("acme:rules", DetectResult(findings=(_finding(score=FakeFloat(7.0)),))) == MAL
    # a valid value in a subclass is accepted and comes back as the exact builtin type
    res = await _run_custom(
        DetectResult(
            findings=(
                _finding(
                    addressee=Liar("none"),
                    source=Liar("acme:rules"),
                    as_said=Liar("x"),
                    score=FakeFloat(0.25),
                    window_idx=FakeInt(3),
                    span=Span(unit_from=FakeInt(0), unit_to=0, char_from=0, char_to=1),
                ),
            ),
            errors=(),
            window_meta=(WindowMeta(window_idx=FakeInt(1), call_id=Liar("c1")),),  # type: ignore[arg-type]
        )
    )
    f = res.findings[0]
    assert [type(v) for v in (f.addressee, f.source, f.as_said, f.score, f.window_idx)] == [str, str, str, float, int]
    assert (f.window_idx, f.score) == (3, 0.25)
    assert type(f.span.unit_from) is int
    meta = res.window_meta[0]
    assert type(meta.window_idx) is int and type(meta.call_id) is str
    liar_error = DetectorError(source=Liar("acme:rules"), code=Liar("judge_error"))  # type: ignore[arg-type]
    err = await _run_custom(DetectResult(errors=(liar_error,)))
    assert [(type(e.source), type(e.code)) for e in err.errors] == [(str, str)]


async def test_n1_findings_parsed_from_json_text_match_the_ts_runtime() -> None:
    """Mirror of the TS test: `json.loads` keeps `0.0` a float, `JSON.parse` makes it 0; both must accept it."""
    from inguard.core import Finding, Span

    def text(extra: str) -> str:
        return (
            '{"layer":"L2","source":"acme:rules","addressee":"none","target":"none","mode":"none",'
            f'"severity":null,"score":1.0{extra}}}'
        )

    def finding(extra: str) -> Any:
        d = json.loads(text(extra))
        if d.get("span") is not None:
            d["span"] = Span(**d["span"])
        return Finding(**d)

    ok = [
        ',"window_idx":0.0', ',"window_idx":-0.0', ',"window_idx":0e0', ',"window_idx":3.0', ',"window_idx":1e300',
        ',"span":{"unit_from":0.0,"unit_to":1.0,"char_from":-0.0,"char_to":1e300}',
        ',"window_idx":1' + "0" * 308,  # 309 digits still fit a double
    ]
    for extra in ok:
        assert await _outcome("acme:rules", DetectResult(findings=(finding(extra),))) == (1, []), extra
    bad = [
        ',"window_idx":0.5', ',"window_idx":-1.0', ',"window_idx":1e400', ',"window_idx":"0"',
        ',"span":{"unit_from":0.5,"unit_to":1,"char_from":0,"char_to":1}',
        ',"span":{"unit_from":0,"unit_to":1,"char_from":-1.0,"char_to":1}',
        ',"window_idx":1' + "0" * 400,  # JSON.parse gives Infinity: not an integer
        ',"span":{"unit_from":0,"unit_to":1,"char_from":0,"char_to":1' + "0" * 400 + "}",
    ]
    for extra in bad:
        assert await _outcome("acme:rules", DetectResult(findings=(finding(extra),))) == MAL, extra


# ---------------------------------------------------------------------------
# Task 002-13: transport parse failures (AC-6.5) and construction checks (AC-6.6, AC-6.7)
# ---------------------------------------------------------------------------


async def test_t13_transport_value_error_subclasses_are_judge_invalid() -> None:
    """TC-UNIT-02 (AC-6.5): any `ValueError` subclass raised by the transport is `judge_invalid`."""

    class Custom(ValueError):
        pass

    excs = (
        ValueError("bad json"),
        UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte"),
        json.JSONDecodeError("m", "d", 0),
        Custom("x"),
        UnicodeEncodeError("ascii", "\u00e9", 0, 1, "bad"),
    )
    for exc in excs:
        res = await judge_with(Recorder(exc)).run([win(0)])
        assert [(e.source, e.code) for e in res.errors] == [(SRC, "judge_invalid")], repr(exc)
    for exc in (RuntimeError("boom"), OSError("net"), KeyError("k"), TypeError("t"), AttributeError("a")):
        res = await judge_with(Recorder(exc)).run([win(0)])
        assert [e.code for e in res.errors] == ["judge_error"], repr(exc)

    class TimeoutValue(ValueError):
        code = "ETIMEDOUT"

    res = await judge_with(Recorder(TimeoutValue("t"))).run([win(0)])
    assert [e.code for e in res.errors] == ["judge_timeout"]  # the timeout check stays first


async def test_t13_value_error_mapping_is_transport_only() -> None:
    """A `ValueError` from `detect`'s own validation or from a custom `run` keeps its mapping (C-11)."""

    async def raises() -> Any:
        raise ValueError("bad json")

    for det_id, code in (("judge:x", "judge_error"), ("acme:rules", "detector_error"), ("sidecar:m", "sidecar_error")):
        res = await detect([win(0)], _Det(det_id, raises))
        assert [e.code for e in res.errors] == [code], det_id

    async def malformed() -> Any:
        return DetectResult(findings="nope")  # type: ignore[arg-type]

    res = await detect([win(0)], _Det("judge:x", malformed))
    assert [e.code for e in res.errors] == ["judge_error"]


async def test_t13_base_exceptions_from_transport_still_propagate() -> None:
    for exc in (KeyboardInterrupt(), SystemExit(1)):
        with pytest.raises(type(exc)):
            await judge_with(Recorder(exc)).run([win(0)])

    class Gone(BaseException):
        pass

    with pytest.raises(Gone):
        await judge_with(Recorder(Gone())).run([win(0)])


async def test_t13_generator_exit_from_transport_is_not_swallowed() -> None:
    """`GeneratorExit` is a `BaseException` and is not an `Exception`: the transport mapping never catches it."""
    with pytest.raises(GeneratorExit):
        await judge_with(Recorder(GeneratorExit())).run([win(0)])


def _t13_option_vectors() -> list[dict[str, Any]]:
    path = Path(__file__).resolve().parents[2] / "corpus" / "detector_options.json"
    return [v for v in json.loads(path.read_text("utf-8"))["vectors"] if v["option"] in ("revision", "max_tokens")]


def test_t13_llm_judge_construction_equals_corpus_expected() -> None:
    """TC-E2E-01 (AC-6.7)."""
    n = 0
    for v in _t13_option_vectors():
        if v["constructor"] != "llm_judge":
            continue
        kw = {"revision" if v["option"] == "revision" else "max_tokens": v["value"]}
        try:
            judge_with(Recorder(None), **kw)
            got = "accepted"
        except ValueError:
            got = "rejected"
        assert got == v["expected"], v["id"]
        n += 1
    assert n == 19  # 17 value vectors + the two JSON-null vectors (C-11 null rule)


def test_t13_llm_judge_option_edge_values() -> None:
    """TC-UNIT-01 (AC-6.7): line-break-like characters, bool, float, subclasses and an option read once."""
    for bad in ("a\x1cb", "a\x1db", "a\x1eb", "a\x1fb", "a\x85b", "a\u2028b", "a\u2029b", "a\rb", "a\nb", "a\x7fb",
                "a\u200eb", "a\u202eb", "a\u2066b", "a\ufeffb", "a\ud800b", "\ud83d", 1, b"r1", ["r1"]):
        with pytest.raises(ValueError):
            judge_with(Recorder(None), revision=bad)
    judge_with(Recorder(None), revision="\U0001f600")
    for bad in (True, False, 1.0, 5.0, 1.5, float("nan"), float("inf"), -0.0, 0, -1, 2**53, "5", None, b"5", 5j):
        with pytest.raises(ValueError):
            judge_with(Recorder(None), max_tokens=bad)
    judge_with(Recorder(None), max_tokens=1)
    judge_with(Recorder(None), max_tokens=2**53 - 1)

    class Lying(int):
        def __le__(self, other: object) -> bool:
            return False

        def __lt__(self, other: object) -> bool:
            return False

        def __gt__(self, other: object) -> bool:
            return False

    with pytest.raises(ValueError):
        judge_with(Recorder(None), max_tokens=Lying(0))

    class LyingStr(str):
        def __len__(self) -> int:
            return 1

    with pytest.raises(ValueError):
        judge_with(Recorder(None), revision=LyingStr("a" * 129))
    with pytest.raises(ValueError):
        judge_with(Recorder(None), revision=LyingStr("a\nb"))


def test_t13_literal_lowercase_rubric_error_names_the_bundled_id_rule() -> None:
    """TC-UNIT-03 (AC-6.6)."""
    with pytest.raises(ValueError) as ei:
        LlmJudge(transport=Recorder(None), rubric="custom", lang="en")
    assert "^[a-z0-9][a-z0-9._-]{0,63}$" in str(ei.value)
    assert "'custom'" in str(ei.value)
