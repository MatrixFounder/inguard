"""Decision reducer enforcing action precedence (`stop > hold > mark > audit > pass`).

Maps verified findings through `severity_actions`, resolves detector errors (always-`hold`
codes unconditionally, A1 codes via `channel_error_overrides[channel] or on_detector_error`),
and fails closed on anything malformed.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from inguard.core.types import (
    ACTIONS,
    ERROR_CODES,
    SEVERITIES,
    DecideOptions,
    Decision,
    DetectorError,
    Finding,
    ResolvedPolicy,
    Severity,
)

_ACTION_RANK: dict[str, int] = {"pass": 0, "audit": 1, "mark": 2, "hold": 3, "stop": 4}
# `detector_error` (AD-2) is deliberately NOT here: it is an A1 code, so `on_detector_error` and
# `channel_error_overrides` can relax it like any other detector failure.
_ALWAYS_HOLD = frozenset(
    {"policy_missing", "policy_invalid", "judge_invalid", "critical_span_unverified"}
)
_KNOWN_CODES = frozenset(ERROR_CODES)


def _is_action(value: Any) -> bool:
    return isinstance(value, str) and value in ACTIONS


def _own(obj: Any, key: str) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(key)
    return getattr(obj, key, None)


def _valid_finding(finding: Any) -> bool:
    return type(finding) is Finding or isinstance(finding, Mapping)


def _to_tuple(value: Any) -> tuple[Any, ...] | None:
    """Materialize an iterable; strings, bytes, and mappings count as non-iterable."""
    if isinstance(value, (str, bytes, Mapping)) or value is None:
        return None
    try:
        return tuple(value)
    except TypeError:
        return None


def decide(
    findings: Sequence[Finding],
    policy: ResolvedPolicy,
    errors: Sequence[DetectorError],
    opts: DecideOptions | None = None,
) -> Decision:
    """Select final enforcement `Decision` under `stop > hold > mark > audit > pass`.

    Args:
        findings: Verified findings (`severity is None` entries do not map to actions).
        policy: Flattened immutable `ResolvedPolicy`.
        errors: Closed-code detector, tokenizer, judge, or policy errors.
        opts: Optional `channel` and `dropped` findings.

    Returns:
        Frozen `Decision`; `severity` is the max non-null finding severity (or `None`).
    """
    action: str = "pass"

    def raise_to(candidate: str) -> None:
        nonlocal action
        if _ACTION_RANK[candidate] > _ACTION_RANK[action]:
            action = candidate

    extra_errors: list[DetectorError] = []
    top: Severity | None = None
    severity_actions = _own(policy, "severity_actions")
    if not (
        all(_is_action(_own(severity_actions, sev)) for sev in SEVERITIES)
        and _is_action(_own(policy, "on_detector_error"))
    ):
        raise_to("hold")
        extra_errors.append(DetectorError(source="core:decide", code="policy_invalid"))

    finding_list = _to_tuple(findings)
    error_list = _to_tuple(errors)
    if finding_list is None or error_list is None:
        raise_to("hold")

    for finding in finding_list or ():
        if not _valid_finding(finding):
            raise_to("hold")
            extra_errors.append(DetectorError(source="core:decide", code="judge_invalid"))
            continue
        severity = _own(finding, "severity")
        if severity is None:
            continue
        if not isinstance(severity, str) or severity not in SEVERITIES:
            raise_to("hold")
            extra_errors.append(DetectorError(source="core:decide", code="judge_invalid"))
            continue
        if top is None or SEVERITIES.index(severity) < SEVERITIES.index(top):
            top = severity  # type: ignore[assignment]
        mapped = _own(severity_actions, severity)
        raise_to(mapped if _is_action(mapped) else "hold")

    channel = opts.channel if opts is not None else None
    overrides = _own(policy, "channel_error_overrides")
    channel_override = overrides.get(channel) if isinstance(overrides, Mapping) and channel else None
    detector_default = _own(policy, "on_detector_error")
    if _is_action(channel_override):
        a1_action = channel_override
    elif channel_override is not None:
        a1_action = "hold"
    elif _is_action(detector_default):
        a1_action = detector_default
    else:
        a1_action = "hold"

    for error in error_list or ():
        code = _own(error, "code")
        if not isinstance(code, str) or code in _ALWAYS_HOLD or code not in _KNOWN_CODES:
            raise_to("hold")
        else:
            raise_to(a1_action)

    return Decision(
        action=action,  # type: ignore[arg-type]
        severity=top,
        findings=finding_list or (),
        dropped=(_to_tuple(opts.dropped) or ()) if opts is not None else (),
        errors=(*(error_list or ()), *extra_errors),
    )


__all__ = ["decide"]
