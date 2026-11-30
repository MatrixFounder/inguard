"""Unit and golden corpus tests for `inguard.fence`."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil
from typing import Any

import pytest

from inguard.fence import FenceError, FenceOptions, fence, verify_asset_pins

REPO_ROOT = Path(__file__).resolve().parents[2]
CORPUS = json.loads((REPO_ROOT / "corpus" / "fence.json").read_text(encoding="utf-8"))


def _opts_from_json(raw: dict[str, Any]) -> FenceOptions:
    return FenceOptions(
        lang=raw["lang"],
        label=raw["label"],
        mode=raw.get("mode", "standard"),
        nonce=raw.get("nonce"),
    )


def _copy_assets_to_tmp(tmp_path: Path) -> Path:
    dest = tmp_path / "assets"
    shutil.copytree(REPO_ROOT / "assets" / "templates", dest / "templates")
    shutil.copytree(REPO_ROOT / "assets" / "rubrics", dest / "rubrics")
    return dest


def test_e2e_fence_corpus_and_bundled_asset_pins() -> None:
    """TC-E2E-01: fence matches corpus/fence.json and verify_asset_pins passes on bundled assets."""
    verify_asset_pins()

    for vec in CORPUS["ok_vectors"]:
        opts = _opts_from_json(vec["opts"])
        res = fence(vec["text"], opts)
        assert res.text == res.user, vec["id"]
        assert res.nonce == vec["opts"]["nonce"], vec["id"]
        assert res.template_id == vec["expected_template_id"], vec["id"]
        assert res.template_sha256 == vec["expected_template_sha256"], vec["id"]

        assert res.nonce in res.system, vec["id"]
        assert vec["expected_open_line"] in res.system, vec["id"]
        assert vec["expected_close_line"] in res.system, vec["id"]
        assert "{LABEL}" not in res.system, vec["id"]
        assert "{NONCE}" not in res.system, vec["id"]
        assert "{UNTRUSTED_TEXT}" not in res.system, vec["id"]

        expected_block = f"{vec['expected_open_line']}\n{vec['text']}\n{vec['expected_close_line']}"
        assert res.user.startswith(expected_block), vec["id"]
        after_close = res.user[len(expected_block) :]
        assert res.nonce in after_close, vec["id"]
        assert "{LABEL}" not in after_close, vec["id"]
        assert "{NONCE}" not in after_close, vec["id"]
        assert "{UNTRUSTED_TEXT}" not in after_close, vec["id"]

    for vec in CORPUS["error_vectors"]:
        opts = _opts_from_json(vec["opts"])
        with pytest.raises(FenceError) as exc_info:
            fence(vec["text"], opts)
        assert exc_info.value.code == vec["expected_code"], vec["id"]


def test_unit_ten_thousand_generated_nonces_unique_and_32_hex() -> None:
    """TC-UNIT-01: 10,000 generated nonces match 32 lowercase hex with zero duplicates (AC-2.1)."""
    opts = FenceOptions(lang="ru", label="transcript")
    seen: set[str] = set()
    for _ in range(10_000):
        res = fence("sample transcript text", opts)
        assert re.fullmatch(r"[0-9a-f]{32}", res.nonce)
        seen.add(res.nonce)
    assert len(seen) == 10_000


def test_unit_rng_collision_retries_caller_nonce_and_asset_pin_tampering(tmp_path: Path) -> None:
    """TC-UNIT-02: RNG retries, validation guards, and exhaustive asset-pin tampering checks."""
    collide_bytes = bytes([0xAB] * 16)
    collide_hex = "ab" * 16
    fresh_bytes = bytes([0xCD] * 16)
    fresh_hex = "cd" * 16

    calls_16 = 0

    def always_collide() -> bytes:
        nonlocal calls_16
        calls_16 += 1
        return collide_bytes

    with pytest.raises(FenceError) as exc_col:
        fence(
            f"embedded {collide_hex.upper()} inside",
            FenceOptions(lang="en", label="transcript", rng=always_collide),
        )
    assert exc_col.value.code == "nonce_collision"
    assert calls_16 == 16

    calls_ok = 0

    def succeed_on_16th() -> bytes:
        nonlocal calls_ok
        calls_ok += 1
        return collide_bytes if calls_ok < 16 else fresh_bytes

    res_16 = fence(
        f"embedded {collide_hex} inside",
        FenceOptions(lang="en", label="transcript", rng=succeed_on_16th),
    )
    assert calls_ok == 16
    assert res_16.nonce == fresh_hex

    # > 16-byte bytearray RNG succeeds
    long_res = fence(
        "hello",
        FenceOptions(lang="en", label="transcript", rng=lambda: bytearray([0xEF] * 20)),
    )
    assert long_res.nonce == "ef" * 20

    # Short RNG output (< 16 bytes) -> invalid_nonce
    with pytest.raises(FenceError) as exc_short:
        fence("hello", FenceOptions(lang="en", label="transcript", rng=lambda: b"\x00" * 15))
    assert exc_short.value.code == "invalid_nonce"

    # Caller-supplied colliding nonce fails immediately without calling RNG
    rng_called = False

    def fail_if_called() -> bytes:
        nonlocal rng_called
        rng_called = True
        return fresh_bytes

    with pytest.raises(FenceError) as exc_caller:
        fence(
            f"has {collide_hex}",
            FenceOptions(lang="en", label="transcript", nonce=collide_hex, rng=fail_if_called),
        )
    assert exc_caller.value.code == "nonce_collision"
    assert rng_called is False

    # Defensive type/enum validation
    with pytest.raises(TypeError):
        fence(123, FenceOptions(lang="en", label="transcript"))  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        fence("ok", {"lang": "en", "label": "transcript"})  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        fence("ok", FenceOptions(lang="fr", label="transcript"))  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        fence("ok", FenceOptions(lang="en", label="transcript", mode="bad"))  # type: ignore[arg-type]

    # Invalid assets_dir overrides
    for bad_dir in ("", "bad\x00path", 123):
        with pytest.raises(FenceError) as exc_bad_dir:
            verify_asset_pins(bad_dir)  # type: ignore[arg-type]
        assert exc_bad_dir.value.code == "asset_pin_mismatch"

    # Exhaustive verify_asset_pins tamper checks
    assets_copy = _copy_assets_to_tmp(tmp_path)
    verify_asset_pins(assets_copy)

    tpl_dir = assets_copy / "templates"
    rub_dir = assets_copy / "rubrics"
    tpl_manifest = tpl_dir / "templates.sha256"
    orig_tpl_manifest = tpl_manifest.read_bytes()

    # 1. Tampered template
    tpl_path = tpl_dir / "fence-standard.ru.txt"
    orig_tpl = tpl_path.read_bytes()
    tpl_path.write_bytes(orig_tpl + b" tampered")
    with pytest.raises(FenceError) as exc_tpl:
        verify_asset_pins(assets_copy)
    assert exc_tpl.value.code == "asset_pin_mismatch"
    tpl_path.write_bytes(orig_tpl)

    # 2. Tampered rubric
    rub_path = rub_dir / "wi63-v1.en.txt"
    orig_rub = rub_path.read_bytes()
    rub_path.write_bytes(orig_rub + b"x")
    with pytest.raises(FenceError) as exc_rub:
        verify_asset_pins(assets_copy)
    assert exc_rub.value.code == "asset_pin_mismatch"
    rub_path.write_bytes(orig_rub)

    # 3. Unpinned extra file in templates/ and rubrics/
    rogue_tpl = tpl_dir / "rogue.txt"
    rogue_tpl.write_text("unpinned", encoding="utf-8")
    with pytest.raises(FenceError) as exc_rogue:
        verify_asset_pins(assets_copy)
    assert exc_rogue.value.code == "asset_pin_mismatch"
    rogue_tpl.unlink()

    rogue_rub = rub_dir / "rogue-rubric.txt"
    rogue_rub.write_text("unpinned", encoding="utf-8")
    with pytest.raises(FenceError) as exc_rogue_rub:
        verify_asset_pins(assets_copy)
    assert exc_rogue_rub.value.code == "asset_pin_mismatch"
    rogue_rub.unlink()

    # 4. Missing pinned template on disk
    tpl_path.unlink()
    with pytest.raises(FenceError) as exc_missing:
        verify_asset_pins(assets_copy)
    assert exc_missing.value.code == "asset_pin_mismatch"

    # 5. Missing required asset removed from BOTH disk and manifest
    pruned = "\n".join(
        line
        for line in orig_tpl_manifest.decode("utf-8").split("\n")
        if "fence-standard.ru.txt" not in line
    )
    tpl_manifest.write_text(pruned, encoding="utf-8")
    with pytest.raises(FenceError) as exc_pruned:
        verify_asset_pins(assets_copy)
    assert exc_pruned.value.code == "asset_pin_mismatch"
    tpl_manifest.write_bytes(orig_tpl_manifest)

    # 6. Symlink replacing pinned file
    outside = tmp_path / "outside.txt"
    outside.write_bytes(orig_tpl)
    tpl_path.symlink_to(outside)
    with pytest.raises(FenceError) as exc_sym:
        verify_asset_pins(assets_copy)
    assert exc_sym.value.code == "asset_pin_mismatch"
    tpl_path.unlink()
    tpl_path.write_bytes(orig_tpl)

    # 7. Duplicate manifest entries
    first_line = orig_tpl_manifest.decode("utf-8").split("\n")[0]
    tpl_manifest.write_text(orig_tpl_manifest.decode("utf-8") + first_line + "\n", encoding="utf-8")
    with pytest.raises(FenceError) as exc_dup:
        verify_asset_pins(assets_copy)
    assert exc_dup.value.code == "asset_pin_mismatch"

    # 8. Empty / blank-only manifest
    tpl_manifest.write_text("\n\n", encoding="utf-8")
    with pytest.raises(FenceError) as exc_empty:
        verify_asset_pins(assets_copy)
    assert exc_empty.value.code == "asset_pin_mismatch"

    # 9. Binary / non-UTF-8 corrupted manifest (Finding #2 regression)
    tpl_manifest.write_bytes(b"\xff\xfe\x00\n")
    with pytest.raises(FenceError) as exc_bin:
        verify_asset_pins(assets_copy)
    assert exc_bin.value.code == "asset_pin_mismatch"

    # 10. Malformed manifest line
    tpl_manifest.write_text("bad-line\n", encoding="utf-8")
    with pytest.raises(FenceError) as exc_bad_manifest:
        verify_asset_pins(assets_copy)
    assert exc_bad_manifest.value.code == "asset_pin_mismatch"

    # 11. Missing manifest file
    tpl_manifest.unlink()
    with pytest.raises(FenceError) as exc_no_manifest:
        verify_asset_pins(assets_copy)
    assert exc_no_manifest.value.code == "asset_pin_mismatch"

    # 12. Symlinked manifest file
    ext_manifest = tmp_path / "ext.sha256"
    ext_manifest.write_bytes(orig_tpl_manifest)
    tpl_manifest.symlink_to(ext_manifest)
    with pytest.raises(FenceError) as exc_sym_manifest:
        verify_asset_pins(assets_copy)
    assert exc_sym_manifest.value.code == "asset_pin_mismatch"
    tpl_manifest.unlink()
    tpl_manifest.write_bytes(orig_tpl_manifest)

    # 13. Symlinked templates/ directory
    real_tpl_dir = tmp_path / "templates_real"
    tpl_dir.rename(real_tpl_dir)
    tpl_dir.symlink_to(real_tpl_dir, target_is_directory=True)
    with pytest.raises(FenceError) as exc_sym_dir:
        verify_asset_pins(assets_copy)
    assert exc_sym_dir.value.code == "asset_pin_mismatch"
    tpl_dir.unlink()
    real_tpl_dir.rename(tpl_dir)
    verify_asset_pins(assets_copy)


def test_corpus_system_and_user_sha256() -> None:
    for vec in CORPUS["ok_vectors"]:
        res = fence(vec["text"], _opts_from_json(vec["opts"]))
        assert hashlib.sha256(res.system.encode()).hexdigest() == vec["expected_system_sha256"], vec["id"]
        assert hashlib.sha256(res.user.encode()).hexdigest() == vec["expected_user_sha256"], vec["id"]


def test_fence_reverifies_pins_itself(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """fence() checks the pin per call: tampered copy, non-UTF-8 template, no stale cache."""
    import inguard.fence as fence_mod

    assets = _copy_assets_to_tmp(tmp_path)
    monkeypatch.setattr(fence_mod, "get_resource_dir", lambda _name: assets)
    opts = FenceOptions(lang="en", label="transcript", nonce="a" * 32)
    fence("hello", opts)

    tpl = assets / "templates" / "fence-standard.en.txt"
    orig = tpl.read_bytes()
    tpl.write_bytes(orig + b" tampered")
    with pytest.raises(FenceError) as exc:
        fence("hello", opts)
    assert exc.value.code == "asset_pin_mismatch"
    tpl.write_bytes(orig)
    fence("hello", opts)

    bad = orig + b"\xff\xfe\n"
    tpl.write_bytes(bad)
    manifest = assets / "templates" / "templates.sha256"
    original_manifest = manifest.read_text(encoding="utf-8")
    manifest.write_text(
        re.sub(
            r"^[0-9a-f]{64}(  fence-standard\.en\.txt)$",
            hashlib.sha256(bad).hexdigest() + r"\1",
            original_manifest,
            flags=re.M,
        ),
        encoding="utf-8",
    )
    with pytest.raises(FenceError) as exc_utf8:
        fence("hello", opts)
    assert exc_utf8.value.code == "asset_pin_mismatch"


def test_nonce_none_dotfiles_and_lone_cr_manifest(tmp_path: Path) -> None:
    res = fence("hello", FenceOptions(lang="en", label="transcript", nonce=None))
    assert re.fullmatch(r"[0-9a-f]{32}", res.nonce)

    assets = _copy_assets_to_tmp(tmp_path)
    (assets / "templates" / ".DS_Store").write_text("junk")
    (assets / "rubrics" / ".hidden").write_text("junk")
    verify_asset_pins(assets)

    manifest = assets / "templates" / "templates.sha256"
    text = manifest.read_bytes().rstrip(b"\n")
    manifest.write_bytes(text + b"\r")
    with pytest.raises(FenceError) as exc:
        verify_asset_pins(assets)
    assert exc.value.code == "asset_pin_mismatch"
