"""E2E module-contract tests for `inguard.secrets`."""

from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from inguard.secrets import (
    CANONICAL_SECRET_KINDS,
    RedactResult,
    SecretCut,
    SecretOptions,
    encode_variants,
    redact_secrets,
)


def test_e2e_stub_secrets_shapes_and_kwargs() -> None:
    """TC-E2E-01: redact_secrets and encode_variants satisfy positional & keyword contracts."""
    assert len(CANONICAL_SECRET_KINDS) == 19
    expected = RedactResult(
        text="[удалено: sk]",
        cuts=(SecretCut(kind="sk", at=0, len=24),),
    )
    assert redact_secrets("sk-proj-1234567890abcdef") == expected
    opts = SecretOptions(kinds=("sk",), placeholder="[удалено: <kind>]")
    assert redact_secrets(text="sk-proj-1234567890abcdef", opts=opts) == expected

    variants = encode_variants("secret-value-1234")
    assert variants == encode_variants(known_secret="secret-value-1234")
    assert "secret-value-1234" in variants
    assert "c2VjcmV0LXZhbHVlLTEyMzQ=" in variants

    with pytest.raises(FrozenInstanceError):
        opts.placeholder = "x"  # type: ignore[misc]
