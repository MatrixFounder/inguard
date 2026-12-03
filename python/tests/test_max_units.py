"""Task 002-14: `{{MAX_UNITS}}` substitution in `LlmJudge` (rule C-12); mirrors `ts/test/max-units.test.mjs`."""

from __future__ import annotations

import hashlib

import pytest

from inguard.detectors import (
    DetectOptions,
    DetectRetryContext,
    DetectorError,
    JudgeRequest,
    JudgeResponse,
    LlmJudge,
    Window,
    detect,
)

WS = (Window(idx=0, unit_from=0, unit_to=0, token_count=5, text="hello"),)
TOKEN = "{{MAX_UNITS}}"


def _recorder():
    calls: list[JudgeRequest] = []

    async def transport(req: JudgeRequest) -> JudgeResponse:
        calls.append(req)
        return JudgeResponse(json={"findings": []}, call_id="c")

    return calls, transport


@pytest.mark.parametrize("lang", ["en", "ru"])
@pytest.mark.parametrize("opts", [None, DetectOptions(), DetectOptions(max_units=None)])
async def test_unit_01_absent_states_two(lang: str, opts: DetectOptions | None) -> None:
    """TC-UNIT-01 (AC-7.4): `wi63-v2` without `max_units` states 2."""
    calls, transport = _recorder()
    phrase = "(maximum number of units: 2)" if lang == "en" else "(максимальное число реплик: 2)"
    res = await detect(WS, LlmJudge(transport=transport, rubric="wi63-v2", lang=lang), opts)  # type: ignore[arg-type]
    assert res.errors == ()
    assert len(calls) == 1
    assert phrase in calls[0].system
    assert TOKEN not in calls[0].system


class _IntSub(int):
    def __repr__(self) -> str:  # a subclass must not change the digits
        return "evil"

    __str__ = __repr__


class _Lie(int):
    """`int` subclass whose comparisons and `__repr__` lie; the check must use an exact copy."""

    def __lt__(self, other):  # type: ignore[override]
        return True

    __le__ = __gt__ = __ge__ = __lt__  # every comparison claims True (passes `1 <= x <= 2**53-1` and `x < 1`)

    def __eq__(self, other):  # type: ignore[override]
        return True

    __hash__ = int.__hash__

    def __repr__(self) -> str:
        return "evil"


class _Faker(int):
    """`int` subclass whose `__class__` claims `str`."""

    @property  # type: ignore[misc]
    def __class__(self):  # noqa: D105
        return str


_BAD_MAKERS = [
    lambda: 0, lambda: -1, lambda: 1.5, lambda: "3", lambda: 2**53, lambda: 2**53 + 2, lambda: 10**400,
    lambda: float("nan"), lambda: float("inf"), lambda: True, lambda: False, lambda: [], lambda: {}, lambda: 2.0,
    lambda: _Lie(0), lambda: _Lie(-5), lambda: _Lie(2**60), lambda: _Faker(0), lambda: _Faker(2**60),
]
_BAD_IDS = ["0", "-1", "1.5", "str", "2^53", "2^53+2", "10^400", "nan", "inf", "True", "False", "list", "dict",
            "2.0", "lie0", "lie-5", "lie2^60", "faker0", "faker2^60"]


@pytest.mark.parametrize("make", _BAD_MAKERS, ids=_BAD_IDS)
async def test_unit_02_invalid_gives_judge_error_and_no_call(make) -> None:
    """TC-UNIT-02 (AC-7.4): an invalid `max_units` -> `judge_error`, zero transport calls (through `run` and `detect`)."""
    for call in ("run", "detect"):
        calls, transport = _recorder()
        judge = LlmJudge(transport=transport, rubric="wi63-v2", lang="en")
        opts = DetectOptions(max_units=make())  # type: ignore[arg-type]
        res = await (judge.run(WS, opts) if call == "run" else detect(WS, judge, opts))
        assert res.errors == (DetectorError(source="judge:wi63-v2", code="judge_error"),), call
        assert calls == [], call
        assert res.findings == ()


async def test_unit_02c_valid_int_subclass_prints_exact_digits_and_faker_is_a_valid_int() -> None:
    calls, transport = _recorder()
    judge = LlmJudge(transport=transport, rubric=f"n={TOKEN}", lang="en")
    res = await judge.run(WS, DetectOptions(max_units=_Faker(7)))  # type: ignore[arg-type]
    assert res.errors == ()
    assert calls[0].system.endswith("n=7")


async def test_unit_02d_deadline_check_runs_first_and_an_empty_window_list_still_validates() -> None:
    """The deadline check precedes the `max_units` check; no window does not skip it."""
    calls, transport = _recorder()
    judge = LlmJudge(transport=transport, rubric="wi63-v2", lang="en")
    res = await judge.run(WS, DetectOptions(deadline_ms=float("nan"), max_units=0))  # type: ignore[arg-type]
    assert [e.code for e in res.errors] == ["judge_timeout"]
    for bad in (0, "3", 1.5):
        res = await judge.run((), DetectOptions(max_units=bad))  # type: ignore[arg-type]
        assert [e.code for e in res.errors] == ["judge_error"], bad
    res = await judge.run((), DetectOptions(max_units=3))
    assert res.errors == ()
    assert calls == []


@pytest.mark.parametrize("rubric", ["a\ud800b", "\udc00", "x\udbff", f"ok {TOKEN} \udfff"])
def test_unit_07_literal_rubric_with_a_lone_surrogate_is_rejected(rubric: str) -> None:
    """Rule C-12 step 1 (MINOR-5): rejected at construction, as in TS."""
    _, transport = _recorder()
    with pytest.raises(ValueError, match="unpaired surrogate"):
        LlmJudge(transport=transport, rubric=rubric, lang="en")


def test_unit_07b_astral_pair_is_fine() -> None:
    _, transport = _recorder()
    judge = LlmJudge(transport=transport, rubric="pair \U0001F600", lang="en")
    assert judge.revision == hashlib.sha256("pair \U0001F600".encode("utf-8")).hexdigest()[:12]


@pytest.mark.parametrize("value,digits", [(1, "1"), (2**53 - 1, "9007199254740991"), (_IntSub(7), "7")])
async def test_unit_02b_boundaries_and_exact_digits(value: int, digits: str) -> None:
    calls, transport = _recorder()
    judge = LlmJudge(transport=transport, rubric=f"limit {TOKEN}.", lang="en")
    res = await detect(WS, judge, DetectOptions(max_units=value))
    assert res.errors == ()
    assert calls[0].system.endswith(f"limit {digits}.")


@pytest.mark.parametrize(
    "rubric,expected",
    [
        (f"a {TOKEN} b {TOKEN} c", "a 4 b 4 c"),
        (f"{{{TOKEN}}}", "{4}"),
        (f"{{{{{TOKEN}}}}}", "{{4}}"),
        (f"{TOKEN}{TOKEN}", "44"),
        (f"é\U0001F600{TOKEN}\u202e\u0301x", "é\U0001F600" "4\u202e\u0301x"),
        (
            "{{MAX_UNITS} {MAX_UNITS}} {{max_units}} {{ MAX_UNITS }}",
            "{{MAX_UNITS} {MAX_UNITS}} {{max_units}} {{ MAX_UNITS }}",
        ),
        ("no token here", "no token here"),
        (f"limit $& $1 $` \\1 \\g<0> {TOKEN}", "limit $& $1 $` \\1 \\g<0> 4"),
    ],
)
async def test_unit_03_every_token_replaced(rubric: str, expected: str) -> None:
    """TC-UNIT-03 (AC-7.4): replace every token; other brace shapes and Unicode survive."""
    calls, transport = _recorder()
    res = await detect(WS, LlmJudge(transport=transport, rubric=rubric, lang="en"), DetectOptions(max_units=4))
    assert res.errors == ()
    assert calls[0].system.endswith(f"\n\n{expected}")


async def test_unit_03b_per_call_substitution_keeps_cache_unsubstituted() -> None:
    calls, transport = _recorder()
    judge = LlmJudge(transport=transport, rubric=f"n={TOKEN}", lang="en")
    for n in (3, 7, None, 5):
        await detect(WS, judge, DetectOptions(max_units=n))
    assert [c.system[-3:] for c in calls] == ["n=3", "n=7", "n=2", "n=5"]


async def test_unit_03c_retry_note_unchanged() -> None:
    calls, transport = _recorder()
    judge = LlmJudge(transport=transport, rubric=f"n={TOKEN}", lang="en")
    retry = DetectRetryContext(attempt=2, reasons=("not_found",))
    await detect(WS, judge, DetectOptions(max_units=3, retry=retry))
    assert "\n\nn=3\nRetry feedback (trusted, generated by code)" in calls[0].system
    assert "Drop reason codes: not_found." in calls[0].system


async def test_unit_04_source_id_and_literal_revision() -> None:
    """TC-UNIT-04 (AC-7.7): id from the unsubstituted rubric; literal revision hashes the unsubstituted text."""
    _, transport = _recorder()
    v2 = LlmJudge(transport=transport, rubric="wi63-v2", lang="ru")
    assert (v2.id, v2.revision) == ("judge:wi63-v2", "wi63-v2")
    text = f"limit {TOKEN} units"
    lit = LlmJudge(transport=transport, rubric=text, lang="en")
    assert lit.id == "judge:custom"
    assert lit.revision == hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]

    async def one_finding(req: JudgeRequest) -> JudgeResponse:
        f = {"addressee": "this_system", "target": "score_or_checks", "mode": "command", "as_said": "hello"}
        return JudgeResponse(json={"findings": [f]})

    judge = LlmJudge(transport=one_finding, rubric="wi63-v2", lang="en")
    for n in (1, 3, None):
        res = await detect(WS, judge, DetectOptions(max_units=n))
        assert res.findings[0].source == "judge:wi63-v2"


async def test_unit_05_non_judge_detector_ignores_max_units() -> None:
    """TC-UNIT-05 (AC-7.3): a non-judge detector receives `max_units` and ignores it."""
    from inguard.detectors import DetectResult

    seen: list[object] = []

    class Rules:
        id = "acme:rules"
        revision = "1"
        max_tokens = 1024

        async def run(self, ws, opts=None):
            seen.append(opts.max_units if opts else None)
            return DetectResult()

    for value in (3, 0, "x"):
        res = await detect(WS, Rules(), DetectOptions(max_units=value))  # type: ignore[arg-type]
        assert res.errors == ()
    assert seen == [3, 0, "x"]


async def test_unit_06_max_units_read_once_per_run() -> None:
    calls, transport = _recorder()
    judge = LlmJudge(transport=transport, rubric=f"n={TOKEN}", lang="en")
    reads = 0

    class Opts:
        deadline_ms = None
        retry = None
        threshold = None

        @property
        def max_units(self) -> int:
            nonlocal reads
            reads += 1
            return 5 if reads == 1 else -1

    res = await judge.run((*WS, Window(idx=1, unit_from=0, unit_to=0, token_count=5, text="x")), Opts())  # type: ignore[arg-type]
    assert res.errors == ()
    assert reads == 1
    assert [c.system[-3:] for c in calls] == ["n=5", "n=5"]


@pytest.mark.parametrize("value,ok", [(2**53 - 1, True), (2**53, False), (0, False), (1, True)])
def test_policy_loader_bounds_span_max_units(value: int, ok: bool) -> None:
    """Schema bound (rule C-12): `span.max_units` is `1..2**53-1`."""
    import json
    from pathlib import Path

    from inguard.core import PolicyKey, resolve_policy

    corpus = json.loads((Path(__file__).resolve().parents[2] / "corpus" / "run_guard.json").read_text("utf-8"))
    doc = json.loads(json.dumps(corpus["base_policy"]))
    doc["defaults"]["span"]["max_units"] = value
    key = PolicyKey(tenant=corpus["key"]["tenant"], type=corpus["key"]["type"], channel="transcript")
    r = resolve_policy(doc, key)
    assert r.ok is ok
    if ok:
        assert r.policy.span.max_units == value
    else:
        assert r.code == "policy_invalid"
