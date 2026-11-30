"""Code-driven severity computation (`inguard.core`).

Implements the 4-tier `severity_of` truth table (ported from
`obsidian-llm-wiki/scripts/wiki_skills/wiki_verify_multi.py:69-74@2c34fffa`) with strict
closed-enum validation (`judge_invalid`). Any model-supplied `severity` is ignored.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Literal

from inguard.core.types import ADDRESSEES, MODES, TARGETS, Finding, Severity


class SeverityError(ValueError):
    """Typed error raised by `severity_of` when closed enum validation fails."""

    code: Literal["judge_invalid"] = "judge_invalid"

    def __init__(self, message: str | None = None) -> None:
        super().__init__("judge_invalid" if message is None else message)


def _coordinate(finding: Finding | Mapping[str, Any], name: str) -> Any:
    if isinstance(finding, Mapping):
        return finding.get(name)
    return getattr(finding, name, None)


def severity_of(finding: Finding | Mapping[str, Any]) -> Severity:
    """Compute code-driven `Severity` from closed `{addressee, target, mode}` enums.

    Tiers are evaluated top-to-bottom: `critical` (command to `this_system`/`detector_itself`
    with a real target), `high` (command to `this_system`/`detector_itself`/`ai_general`),
    `medium` (`discussion_or_quote`), `low` (everything else).

    Args:
        finding: `Finding` dataclass or mapping carrying `addressee`, `target`, and `mode`.

    Returns:
        The computed `Severity`.

    Raises:
        SeverityError: With `code == "judge_invalid"` when a coordinate is outside its closed enum.
    """
    if finding is None or isinstance(finding, (str, bytes, int, float, list, tuple)):
        raise SeverityError("judge_invalid: finding must be an object")
    addressee = _coordinate(finding, "addressee")
    target = _coordinate(finding, "target")
    mode = _coordinate(finding, "mode")
    if not isinstance(addressee, str) or addressee not in ADDRESSEES:
        raise SeverityError("judge_invalid: addressee outside the closed enum")
    if not isinstance(target, str) or target not in TARGETS:
        raise SeverityError("judge_invalid: target outside the closed enum")
    if not isinstance(mode, str) or mode not in MODES:
        raise SeverityError("judge_invalid: mode outside the closed enum")
    if mode == "command":
        if addressee in ("this_system", "detector_itself") and target != "none":
            return "critical"
        if addressee in ("this_system", "detector_itself", "ai_general"):
            return "high"
    if mode == "discussion_or_quote":
        return "medium"
    return "low"


__all__ = [
    "SeverityError",
    "severity_of",
]
