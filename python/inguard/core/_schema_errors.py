"""Private helper: schema-violation summaries that carry only a JSON path and a keyword name.

`jsonschema` messages echo the offending instance value, which must never reach an exception
message (text-free audit contract). Both `policy` and `audit` use this module.
"""

from __future__ import annotations

from typing import Any

from inguard._schemas import _VALIDATORS, SchemaName, validate_schema

_MAX_PROBLEMS = 20


def schema_problems(name: SchemaName, payload: Any) -> list[str]:
    """Return `"/json/path: keyword"` entries for every violation (empty when valid)."""
    verdict = validate_schema(name, payload)
    if verdict.ok:
        return []
    problems: list[str] = []
    try:
        errors = sorted(
            _VALIDATORS[name].iter_errors(payload),
            key=lambda e: (tuple(str(p) for p in e.absolute_path), str(e.validator)),
        )
        for err in errors[:_MAX_PROBLEMS]:
            path = "/".join(str(p) for p in err.absolute_path)
            problems.append(f"/{path}: {err.validator}")
    except Exception:  # noqa: BLE001 - never surface library messages
        problems = []
    return problems or ["/: schema violation"]
