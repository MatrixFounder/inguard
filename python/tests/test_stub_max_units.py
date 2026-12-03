"""Stub-stage tests for the `wi63-v2` rubric assets, pins, and the `max_units` option (Task 002-05)."""

from __future__ import annotations

import hashlib
from pathlib import Path
import shutil

import pytest

from inguard.detectors import DetectOptions, JudgeRequest, JudgeResponse, LlmJudge, Window, detect
from inguard.fence import FenceError, verify_asset_pins

REPO_ROOT = Path(__file__).resolve().parents[2]
RUBRICS = REPO_ROOT / "assets" / "rubrics"
QUOTE_LINE = {"en": 30, "ru": 30}
V1_PINS = {
    "en": "1c4492d33bb718786e13a8aafc4df467068ab237deffcc58577411e5f889ad90",
    "ru": "9805b7f85cb453243aead32910575db51610f40a763a5a51b7595db67b1c1a04",
}
# Operator-approved wi63-v2 bytes (T2-OQ-4, PR #1 comment 7356071053, 2026-12-02).
V2_PINS = {
    "en": "729b4dd7c2541723572792a90489f3db310a42a9eba90bb453c029e3395c0e1e",
    "ru": "a0b349bef7cc09be9433809ad3e13b5e46712469e7b9f8971402842dd185530f",
}


def _lines(rev: str, lang: str) -> list[str]:
    return (RUBRICS / f"wi63-{rev}.{lang}.txt").read_bytes().decode("utf-8").split("\n")


def _copy_assets(tmp_path: Path) -> Path:
    dest = tmp_path / "assets"
    shutil.copytree(REPO_ROOT / "assets" / "templates", dest / "templates")
    shutil.copytree(RUBRICS, dest / "rubrics")
    return dest


@pytest.mark.parametrize("lang", ["en", "ru"])
def test_unit_v2_differs_from_v1_in_two_lines(lang: str) -> None:
    """TC-UNIT-01: exactly line 1 and the quote-length line differ."""
    v1, v2 = _lines("v1", lang), _lines("v2", lang)
    assert len(v1) == len(v2)
    diff = [i + 1 for i, (a, b) in enumerate(zip(v1, v2)) if a != b]
    assert diff == [1, QUOTE_LINE[lang]]
    assert "wi63-v2" in v2[0] and "wi63-v1" not in v2[0]
    assert "{{MAX_UNITS}}" in v2[QUOTE_LINE[lang] - 1]
    assert "\n".join(v2).count("{{MAX_UNITS}}") == 1


def test_unit_pins_four_lines_v1_unchanged() -> None:
    """TC-UNIT-02: four pin lines; v1 digests equal a2ba8a7, v2 the approved digests."""
    manifest = (RUBRICS / "rubrics.sha256").read_text(encoding="utf-8").strip().split("\n")
    assert len(manifest) == 4
    assert f"{V1_PINS['en']}  wi63-v1.en.txt" in manifest
    assert f"{V1_PINS['ru']}  wi63-v1.ru.txt" in manifest
    for lang in ("en", "ru"):
        digest = hashlib.sha256((RUBRICS / f"wi63-v2.{lang}.txt").read_bytes()).hexdigest()
        assert digest == V2_PINS[lang], f"{lang}: v2 file bytes equal the approved digest"
        assert f"{V2_PINS[lang]}  wi63-v2.{lang}.txt" in manifest
    verify_asset_pins()


def test_unit_v2_tamper_and_missing_fail(tmp_path: Path) -> None:
    """TC-UNIT-03: changed byte, missing file, and dropped pins+files all raise asset_pin_mismatch."""
    tampered = _copy_assets(tmp_path / "a")
    target = tampered / "rubrics" / "wi63-v2.en.txt"
    raw = bytearray(target.read_bytes())
    raw[0] ^= 0x01  # same-length flip
    target.write_bytes(bytes(raw))
    with pytest.raises(FenceError) as exc:
        verify_asset_pins(tampered)
    assert exc.value.code == "asset_pin_mismatch"

    missing = _copy_assets(tmp_path / "b")
    (missing / "rubrics" / "wi63-v2.ru.txt").unlink()
    with pytest.raises(FenceError) as exc:
        verify_asset_pins(missing)
    assert exc.value.code == "asset_pin_mismatch"

    for lang in ("en", "ru"):
        dropped = _copy_assets(tmp_path / f"c-{lang}")
        manifest = dropped / "rubrics" / "rubrics.sha256"
        kept = [
            ln
            for ln in manifest.read_text(encoding="utf-8").split("\n")
            if ln and f"wi63-v2.{lang}.txt" not in ln
        ]
        manifest.write_text("\n".join(kept) + "\n", encoding="utf-8")
        (dropped / "rubrics" / f"wi63-v2.{lang}.txt").unlink()
        with pytest.raises(FenceError) as exc:
            verify_asset_pins(dropped)
        assert exc.value.code == "asset_pin_mismatch", lang

    # Positive control: an untampered copy passes.
    verify_asset_pins(_copy_assets(tmp_path / "clean"))


@pytest.mark.parametrize("lang", ["en", "ru"])
async def test_e2e_judge_on_v2_substitutes_digits(lang: str) -> None:
    """TC-E2E-01 & TC-UNIT-04: wi63-v2 judge builds; the token becomes the digits; option builds."""
    calls: list[JudgeRequest] = []

    async def transport(req: JudgeRequest) -> JudgeResponse:
        calls.append(req)
        return JudgeResponse(json={"findings": []}, call_id="c")

    judge = LlmJudge(transport=transport, rubric="wi63-v2", lang=lang)  # type: ignore[arg-type]
    assert judge.id == "judge:wi63-v2"
    assert judge.revision == "wi63-v2"
    opts = DetectOptions(max_units=3)
    assert opts.max_units == 3
    assert DetectOptions().max_units is None
    ws = (Window(idx=0, unit_from=0, unit_to=0, token_count=5, text="hello"),)
    res = await detect(ws, judge, opts)
    assert res.errors == ()
    assert len(calls) == 1
    assert "{{MAX_UNITS}}" not in calls[0].system
    assert ("(maximum number of units: 3)" if lang == "en" else "(максимальное число реплик: 3)") in calls[0].system
