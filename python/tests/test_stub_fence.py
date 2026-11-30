"""E2E module-contract tests for `inguard.fence`."""

from __future__ import annotations

from dataclasses import FrozenInstanceError
import re

import pytest

from inguard.fence import (
    FENCE_LABELS,
    FenceError,
    FenceOptions,
    fence,
    verify_asset_pins,
)

RU_STD_SHA256 = "6e84da2511fa375d00519317ad47ab614913dc4a9f509476eff958ce15137c5f"


def test_e2e_stub_fence_shapes_and_kwargs() -> None:
    """TC-E2E-01: fence and verify_asset_pins satisfy positional & keyword contracts."""
    assert FENCE_LABELS == ("transcript", "title", "context", "tool_result")
    fixed = "0123456789abcdef0123456789abcdef"
    opts = FenceOptions(lang="ru", label="transcript", nonce=fixed)
    res_pos = fence("Hello world", opts)
    res_kw = fence(text="Hello world", opts=opts)
    assert res_pos == res_kw
    assert res_pos.nonce == fixed
    assert res_pos.template_id == "fence-standard.ru"
    assert res_pos.template_sha256 == RU_STD_SHA256
    assert res_pos.text == res_pos.user
    assert f"<<<DATA transcript {fixed}>>>\nHello world\n<<<END DATA transcript {fixed}>>>" in res_pos.user
    assert fixed in res_pos.system

    gen = fence("Hello world", FenceOptions(lang="en", label="transcript"))
    assert re.fullmatch(r"[0-9a-f]{32}", gen.nonce)

    assert verify_asset_pins() is None
    with pytest.raises(FenceError) as exc_missing:
        verify_asset_pins(assets_dir="/nonexistent/inguard-assets")
    assert exc_missing.value.code == "asset_pin_mismatch"

    err = FenceError("asset_pin_mismatch")
    assert isinstance(err, ValueError)
    assert err.code == "asset_pin_mismatch"
    assert str(err) == "asset_pin_mismatch"
    assert str(FenceError("invalid_nonce", "")) == ""

    with pytest.raises(FrozenInstanceError):
        res_pos.nonce = "abc"  # type: ignore[misc]
