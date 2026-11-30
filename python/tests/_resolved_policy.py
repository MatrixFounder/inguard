"""Test helper: build a fully-specified `ResolvedPolicy` (the dataclasses have no defaults)."""

from __future__ import annotations

from types import MappingProxyType
from typing import Any

from inguard._types import (
    CANONICAL_SECRET_KINDS,
    PolicyUrlConfig,
    ResolvedAuditConfig,
    ResolvedL0Config,
    ResolvedL1Config,
    ResolvedL2Config,
    ResolvedNormalizeConfig,
    ResolvedOutputConfig,
    ResolvedPolicy,
    ResolvedSecretsConfig,
    ResolvedSpanConfig,
    SeverityActions,
)


def make_resolved_secrets(**overrides: Any) -> ResolvedSecretsConfig:
    """Return a `ResolvedSecretsConfig` with explicit values; `overrides` replace fields."""
    fields: dict[str, Any] = {
        "enabled": True,
        "kinds": CANONICAL_SECRET_KINDS,
        "extra_patterns": (),
        "exclude_patterns": (),
        "placeholder": "[удалено: <kind>]",
        "max_encoded_token_len": 4096,
    }
    fields.update(overrides)
    return ResolvedSecretsConfig(**fields)


def make_resolved_output(**overrides: Any) -> ResolvedOutputConfig:
    """Return a `ResolvedOutputConfig` with explicit values; `overrides` replace fields."""
    fields: dict[str, Any] = {
        "on_hit": "mark",
        "protected": (),
        "urls": PolicyUrlConfig(allow_schemes=("https",), allow_prefixes=()),
        "secrets": True,
    }
    fields.update(overrides)
    return ResolvedOutputConfig(**fields)


def make_resolved_policy(**overrides: Any) -> ResolvedPolicy:
    """Return a `ResolvedPolicy` with every field explicit; `overrides` replace fields."""
    fields: dict[str, Any] = {
        "policy_id": "default-v1",
        "version": "1.0.0",
        "policy_sha256": "0" * 64,
        "tenant": "default",
        "type": "default",
        "composite_of": None,
        "channels": ("transcript",),
        "l0": ResolvedL0Config(enabled=True, lang="ru"),
        "normalize": ResolvedNormalizeConfig(format_chars=True, nfkc=True),
        "secrets": make_resolved_secrets(),
        "l1": ResolvedL1Config(packs=(), on_hit="escalate"),
        "l2": ResolvedL2Config(
            prefilter=None,
            judge=None,
            judge_coverage="flagged_windows",
            threshold=0.5,
            max_tokens=1024,
            overlap_tokens=128,
        ),
        "severity_actions": SeverityActions(critical="mark", high="mark", medium="audit", low="pass"),
        "on_detector_error": "hold",
        "channel_error_overrides": MappingProxyType({}),
        "span": ResolvedSpanConfig(
            required=True, max_units=2, max_retries=1, on_invalid_critical_span="hold"
        ),
        "output": make_resolved_output(),
        "audit": ResolvedAuditConfig(enabled=True),
    }
    fields.update(overrides)
    return ResolvedPolicy(**fields)
