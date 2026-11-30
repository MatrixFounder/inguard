"""Async E2E contract tests for `inguard.detectors` `LlmJudge` and `detect` (real fenced calls)."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
import hashlib
import re

import pytest

from inguard.detectors import (
    DetectOptions,
    DetectRetryContext,
    JudgeRequest,
    JudgeResponse,
    LlmJudge,
    Window,
    detect,
)


async def test_e2e_detectors_judge_and_detect() -> None:
    """TC-E2E-01 & TC-UNIT-01: LlmJudge and detect satisfy async positional/kw contracts."""
    calls: list[JudgeRequest] = []

    async def transport(req: JudgeRequest) -> JudgeResponse:
        calls.append(req)
        return JudgeResponse(json={"findings": []}, call_id="call-1")

    judge = LlmJudge(transport=transport, rubric="wi63-v1", lang="ru")
    assert judge.id == "judge:wi63-v1"
    assert judge.revision == "wi63-v1"
    assert judge.max_tokens == 1024

    ws = (Window(idx=0, unit_from=0, unit_to=0, token_count=5, text="hello"),)
    res = await judge.run(ws)
    assert len(calls) == 1
    assert calls[0].purpose == "guard"
    match = re.search(r"<<<DATA transcript ([0-9a-f]{32})>>>", calls[0].user)
    assert match is not None
    assert res.findings == ()
    assert res.errors == ()
    assert len(res.window_meta) == 1
    assert res.window_meta[0].call_id == "call-1"
    assert res.window_meta[0].nonce_sha256 == hashlib.sha256(match.group(1).encode()).hexdigest()

    res2 = await judge.run(ws=ws, opts=DetectOptions(deadline_ms=5000))
    assert res2.errors == ()

    retry = DetectRetryContext(attempt=2, reasons=("not_found",))
    opts = DetectOptions(deadline_ms=5000, retry=retry)
    assert (await detect(ws, judge, opts)).errors == ()
    assert (await detect(ws=ws, detector=judge, opts=opts)).errors == ()
    assert calls[-1].attempt == 2

    with pytest.raises(FrozenInstanceError):
        retry.attempt = 3  # type: ignore[misc]
