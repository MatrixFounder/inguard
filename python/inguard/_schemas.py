"""Compiled Draft 2020-12 JSON Schema loaders and validators for `inguard`.

Loads all nine schemas from `schemas/` once at module import time using
`jsonschema.Draft202012Validator` extended with ECMA-262 `pattern` matching
(`$` translated to `\\Z` + `re.ASCII`) and finite-number/strict-bool enforcement
matching TypeScript `ajv/dist/2020` semantics.
"""

from __future__ import annotations

import copy
import itertools
import json
import math
import re
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Literal

from jsonschema import Draft202012Validator, ValidationError, validators
from jsonschema.protocols import Validator
from referencing import Registry
from referencing.jsonschema import DRAFT202012

from inguard._resources import resolve_resource_path

SchemaName = Literal[
    "policy",
    "finding",
    "decision",
    "audit",
    "tool-policy",
    "judge-response",
    "sidecar-score",
    "rules",
    "doc",
]

SCHEMA_NAMES: tuple[SchemaName, ...] = (
    "policy",
    "finding",
    "decision",
    "audit",
    "tool-policy",
    "judge-response",
    "sidecar-score",
    "rules",
    "doc",
)

_SCHEMA_FILES: dict[SchemaName, str] = {
    "policy": "policy.schema.json",
    "finding": "finding.schema.json",
    "decision": "decision.schema.json",
    "audit": "audit.schema.json",
    "tool-policy": "tool-policy.schema.json",
    "judge-response": "judge-response.schema.json",
    "sidecar-score": "sidecar-score.schema.json",
    "rules": "rules.schema.json",
    "doc": "doc.schema.json",
}


@dataclass(frozen=True)
class SchemaValidationResult:
    """Result of validating a payload against an `inguard` JSON Schema."""

    ok: bool
    errors: tuple[str, ...]


def _is_finite_number(_checker: Any, instance: object) -> bool:
    if isinstance(instance, bool):
        return False
    if isinstance(instance, int):
        return True
    if isinstance(instance, float):
        return math.isfinite(instance)
    return False


def _is_strict_integer(_checker: Any, instance: object) -> bool:
    if isinstance(instance, bool):
        return False
    if isinstance(instance, int):
        return True
    if isinstance(instance, float):
        return math.isfinite(instance) and instance.is_integer()
    return False


@lru_cache(maxsize=256)
def _compile_ecma_pattern(pattern: str) -> re.Pattern[str]:
    """Translate unescaped `$` outside `[...]` character classes to `\\Z` and compile ASCII."""
    out: list[str] = []
    in_class = False
    i = 0
    length = len(pattern)
    while i < length:
        ch = pattern[i]
        if ch == "\\" and i + 1 < length:
            out.append(pattern[i : i + 2])
            i += 2
            continue
        if ch == "[" and not in_class:
            in_class = True
            out.append(ch)
            i += 1
            if i < length and pattern[i] == "^":
                out.append("^")
                i += 1
            if i < length and pattern[i] == "]":
                out.append("]")
                i += 1
            continue
        if ch == "]" and in_class:
            in_class = False
            out.append(ch)
            i += 1
            continue
        if ch == "$" and not in_class:
            out.append(r"\Z")
            i += 1
            continue
        out.append(ch)
        i += 1
    return re.compile("".join(out), re.ASCII)


def _ecma_pattern(
    validator: Validator,
    patrn: str,
    instance: Any,
    _schema: Any,
) -> Iterator[ValidationError]:
    if not validator.is_type(instance, "string"):
        return
    if not _compile_ecma_pattern(patrn).search(instance):
        yield ValidationError(f"{instance!r} does not match {patrn!r}")


_STRICT_TYPE_CHECKER = Draft202012Validator.TYPE_CHECKER.redefine_many(
    {
        "number": _is_finite_number,
        "integer": _is_strict_integer,
    }
)

_StrictDraft202012Validator = validators.extend(
    Draft202012Validator,
    validators={"pattern": _ecma_pattern},
    type_checker=_STRICT_TYPE_CHECKER,
)


_NESTING_ERROR = "/: nesting too deep to validate"


def _check_payload_safety(value: Any) -> str | None:
    """Check payload in O(N) for cyclic containers and non-finite floats.

    Iterative (explicit stack) so attacker-controlled nesting depth can never
    exhaust the Python call stack.
    """
    ancestors: set[int] = set()
    clean: set[int] = set()
    stack: list[tuple[int, Iterator[Any]]] = []

    def visit(node: Any) -> str | None:
        if isinstance(node, float):
            if not math.isfinite(node):
                return "/: contains non-finite number (NaN or Infinity)"
            return None
        if isinstance(node, (list, tuple, dict)):
            obj_id = id(node)
            if obj_id in ancestors:
                return "/: contains cyclic reference"
            if obj_id in clean:
                return None
            ancestors.add(obj_id)
            if isinstance(node, dict):
                children: Iterator[Any] = itertools.chain.from_iterable(node.items())
            else:
                children = iter(node)
            stack.append((obj_id, children))
        return None

    err = visit(value)
    if err is not None:
        return err
    while stack:
        obj_id, children = stack[-1]
        for child in children:
            err = visit(child)
            if err is not None:
                return err
            if stack[-1][0] != obj_id:  # descended into a new container
                break
        else:
            stack.pop()
            ancestors.discard(obj_id)
            clean.add(obj_id)
    return None


_RAW_SCHEMAS: dict[SchemaName, dict[str, Any]] = {}
_VALIDATORS: dict[SchemaName, Validator] = {}
_DEF_VALIDATORS: dict[tuple[SchemaName, str], Validator] = {}


def _load_all_schemas() -> Registry[Any]:
    registry: Registry[Any] = Registry()
    for name in SCHEMA_NAMES:
        schema_path = resolve_resource_path("schemas", _SCHEMA_FILES[name])
        parsed: dict[str, Any] = json.loads(schema_path.read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(parsed)
        schema_id = parsed.get("$id")
        if not isinstance(schema_id, str):
            raise ValueError(f"Schema {name!r} is missing string $id")
        _RAW_SCHEMAS[name] = parsed
        registry = registry.with_resource(schema_id, DRAFT202012.create_resource(parsed))
    for name in SCHEMA_NAMES:
        _VALIDATORS[name] = _StrictDraft202012Validator(
            _RAW_SCHEMAS[name],
            registry=registry,
        )
    return registry


_REGISTRY: Registry[Any] = _load_all_schemas()


def get_schema(name: SchemaName) -> dict[str, Any]:
    """Return a deep copy of the parsed JSON Schema for `name`.

    Args:
        name: Canonical schema name.

    Returns:
        Deep-copied JSON Schema dict.

    Raises:
        ValueError: If `name` is not one of the nine registered schemas.
    """
    if name not in _RAW_SCHEMAS:
        raise ValueError(f"Unknown schema name: {name!r}")
    return copy.deepcopy(_RAW_SCHEMAS[name])


def validate_schema(
    name: SchemaName,
    payload: Any,
    def_name: str | None = None,
) -> SchemaValidationResult:
    """Validate `payload` against a bundled Draft 2020-12 schema or `$defs` entry.

    Args:
        name: Canonical schema name.
        payload: Untrusted Python object to validate.
        def_name: Optional `$defs` key name (e.g. `"score_request"`).

    Returns:
        `SchemaValidationResult(ok, errors)`.

    Raises:
        ValueError: If `name` or `def_name` is unknown.
    """
    if name not in _RAW_SCHEMAS:
        raise ValueError(f"Unknown schema name: {name!r}")

    try:
        safety_error = _check_payload_safety(payload)
    except RecursionError:
        return SchemaValidationResult(ok=False, errors=(_NESTING_ERROR,))
    if safety_error is not None:
        return SchemaValidationResult(ok=False, errors=(safety_error,))

    if def_name is None:
        validator = _VALIDATORS[name]
    else:
        key = (name, def_name)
        validator = _DEF_VALIDATORS.get(key)
        if validator is None:
            defs = _RAW_SCHEMAS[name].get("$defs")
            if not isinstance(defs, dict) or def_name not in defs:
                raise ValueError(f"Unknown $defs entry {def_name!r} in schema {name!r}")
            schema_id = _RAW_SCHEMAS[name]["$id"]
            validator = _StrictDraft202012Validator(
                {"$ref": f"{schema_id}#/$defs/{def_name}"},
                registry=_REGISTRY,
            )
            _DEF_VALIDATORS[key] = validator

    try:
        errors = sorted(
            validator.iter_errors(payload),
            key=lambda e: (tuple(str(p) for p in e.absolute_path), e.message),
        )
    except RecursionError:
        return SchemaValidationResult(ok=False, errors=(_NESTING_ERROR,))
    if not errors:
        return SchemaValidationResult(ok=True, errors=())

    formatted = tuple(
        f"/{'/'.join(str(p) for p in err.absolute_path)}: {err.message}"
        for err in errors
    )
    return SchemaValidationResult(ok=False, errors=formatted)
