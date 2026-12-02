"""Fail-closed, deny-by-default copilot tool policy engine and approval verifier.

Mirrors `ts/src/tool_policy/index.ts` rule-for-rule (UC-5, AC-5.1..AC-5.6, Rule C-8):
- Missing/empty policy -> `ToolVerdict(verdict="deny", rule_id="policy_missing", args_sha256=...)`.
- Schema-invalid policy, unsafe `matches`/`pattern` regex (`check_regex_safety`),
  banned prototype-pollution path segments (`__proto__`/`constructor`/`prototype`),
  or invalid/external-`$ref` JSON Schema -> `rule_id="policy_invalid"`.
- Non-JCS `NaN`/`Infinity`/cyclic/non-JSON/hostile args, over-deep (> 64) or over-large
  (> 100,000 nodes) args, or a tool name > 256 code points / containing line breaks
  -> `ToolVerdict("deny", "invalid_args", None)` (never raises).
- Linear DP escaped anchored globs (`*` = `[^.]+`, `**` = `.+`) across all rules;
  no match -> `rule_id="unlisted_tool"`.
- Recursive `deny_fields`, declarative `deny_if` (`args_schema_not`, strict own-property
  dot-path `missing_item` / type-exact `equals` rejecting Python `True == 1` /
  portable ECMA `matches`), and strict Draft 2020-12 `args_schema`.
- Precedence `deny > approve > allow` with first-rule policy-order tie-breaking,
  plus Rule of Two (`"A"` in `session_labels.labels` -- omitted/`None` `session_labels` is `{"A"}` --
  raises non-`"deny"` rules labelled `"C"` (or omitting labels) to the stricter of their own
  verdict and `rule_of_two.downgrade_action`).
- `verify_approval(call, approval)` enforcing non-empty `approver_id`, non-self-approval,
  and constant-time RFC 8785 `{tool, args}` `args_sha256` binding.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from functools import lru_cache
import hmac
import math
import re
import threading
from types import MappingProxyType
from typing import Any, Literal

from jsonschema import Draft202012Validator, ValidationError, validators
from jsonschema.protocols import Validator
from referencing import Registry

from inguard._canonical import canonical_json, sha256_canonical
from inguard._redos import check_regex_safety, compile_portable_ecma_regex
from inguard._schemas import _StrictDraft202012Validator, validate_schema
from inguard._types import ApprovalReason
from inguard._unicode_sets import is_trimmable as _is_trimmable

ToolLabel = Literal["A", "B", "C"]

TOOL_LABELS: tuple[ToolLabel, ...] = ("A", "B", "C")

ToolVerdictKind = Literal["allow", "deny", "approve"]

ToolPolicy = Mapping[str, Any]

_EMPTY_ARGS: Mapping[str, Any] = MappingProxyType({})
_TOOL_LABEL_SET: frozenset[str] = frozenset(TOOL_LABELS)
_BANNED_PATH_SEGMENTS: frozenset[str] = frozenset({"__proto__", "constructor", "prototype"})
_DOT_PATH_RE = re.compile(r"^\$(?:\.[A-Za-z_][A-Za-z0-9_-]*)+\Z")
_HEX64_RE = re.compile(r"^[0-9a-f]{64}\Z")
_LINE_BREAK_RE = re.compile(r"[\r\n\u2028\u2029\u0085]")
_META_SCHEMA = "https://json-schema.org/draft/2020-12/schema"
_MAX_JSON_DEPTH = 64
_MAX_JSON_NODES = 100_000
_MAX_TOOL_NAME_CODE_POINTS = 256
_MAX_SCHEMA_CACHE = 256
# Local `$ref` pointers only; no percent-encoding or exotic characters (parity with TypeScript).
_LOCAL_REF_RE = re.compile(r"#(?:/(?:[A-Za-z0-9_$.\-]|~[01])*)+")
_ARRAY_INDEX_RE = re.compile(r"0|[1-9][0-9]*")
# Conservative Draft 2020-12 keyword allow-list on which `ajv` and `jsonschema` agree (identical in
# the TypeScript runtime). `unevaluated*`, `contains`, `dependentSchemas`, `format`, `multipleOf` rejected.
# `Object.prototype` member names: ajv treats them as present (inherited) or mishandles them, so they
# are rejected as own keys of `args` and as schema property/required names (parity with TypeScript).
_RESERVED_KEYS: frozenset[str] = frozenset(
    {
        "constructor", "__proto__", "toString", "valueOf", "hasOwnProperty", "isPrototypeOf",
        "propertyIsEnumerable", "toLocaleString", "__defineGetter__", "__defineSetter__",
        "__lookupGetter__", "__lookupSetter__",
    }
)
_SCHEMA_KEYWORDS: frozenset[str] = frozenset(
    {
        "$schema", "$ref", "$defs", "$comment", "title", "description",
        "type", "enum", "const", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum",
        "minLength", "maxLength", "pattern", "minItems", "maxItems", "uniqueItems",
        "minProperties", "maxProperties", "required", "dependentRequired",
        "allOf", "anyOf", "oneOf", "not", "if", "then", "else",
        "prefixItems", "items", "properties", "patternProperties", "additionalProperties",
        "propertyNames",
    }
)
_SCHEMA_VALUED_KEYWORDS: frozenset[str] = frozenset(
    {"not", "if", "then", "else", "items", "additionalProperties", "propertyNames"}
)
_SCHEMA_ARRAY_KEYWORDS: frozenset[str] = frozenset({"allOf", "anyOf", "oneOf", "prefixItems"})
_SCHEMA_MAP_KEYWORDS: frozenset[str] = frozenset({"properties", "patternProperties", "$defs"})
_EMPTY_REGISTRY: Registry[Any] = Registry()

_VERDICT_RANK: dict[ToolVerdictKind, int] = {
    "allow": 0,
    "approve": 1,
    "deny": 2,
}

_SCHEMA_CACHE: OrderedDict[str, Validator] = OrderedDict()
_SCHEMA_CACHE_LOCK = threading.Lock()


@dataclass(frozen=True)
class SessionLabels:
    """Session taint and privilege labels (`A`/`B`/`C`) for Rule of Two enforcement."""

    labels: frozenset[ToolLabel] = frozenset()


@dataclass(frozen=True)
class ToolCall:
    """Candidate copilot tool invocation `{tool, args}`."""

    tool: str
    args: Mapping[str, Any] = field(default_factory=lambda: _EMPTY_ARGS)


@dataclass(frozen=True)
class ToolVerdict:
    """Authorization outcome returned by `check`."""

    verdict: ToolVerdictKind
    rule_id: str
    args_sha256: str | None


@dataclass(frozen=True)
class Approval:
    """Approval token binding human approver identity to canonical `{tool, args}` digest."""

    args_sha256: str
    approver_id: str
    agent_actor_id: str


@dataclass(frozen=True)
class ApprovalResult:
    """Outcome returned by `verify_approval`."""

    verdict: Literal["allow", "deny"]
    reason: ApprovalReason | None = None


@dataclass(frozen=True)
class _GlobToken:
    kind: Literal["lit", "star", "globstar"]
    ch: str = ""


@dataclass(frozen=True)
class _CompiledRuleOfTwo:
    enabled: bool
    downgrade_action: Literal["approve", "deny"]


@dataclass(frozen=True)
class _CompiledDenyIf:
    kind: Literal["args_schema_not", "missing_item", "equals", "matches"]
    segments: tuple[str, ...] = ()
    value: Any = None
    when_missing: Literal["deny", "ignore"] = "deny"
    regex: re.Pattern[str] | None = None
    validator: Validator | None = None


@dataclass(frozen=True)
class _CompiledRule:
    id: str
    glob_tokens: tuple[_GlobToken, ...]
    verdict: ToolVerdictKind
    labels: tuple[ToolLabel, ...]
    deny_fields: frozenset[str]
    deny_if: tuple[_CompiledDenyIf, ...]
    args_schema: Validator | None


@dataclass(frozen=True)
class _CompiledPolicy:
    rule_of_two: _CompiledRuleOfTwo
    rules: tuple[_CompiledRule, ...]


@lru_cache(maxsize=512)
def _compile_portable_ecma_regex(pattern: str) -> re.Pattern[str]:
    """Cached `_redos.compile_portable_ecma_regex` (`$`, `.`, `\\s`, `\\S`; Python `re.ASCII`)."""
    return compile_portable_ecma_regex(pattern)


def _portable_schema_pattern(
    validator: Validator,
    patrn: str,
    instance: Any,
    _schema: Any,
) -> Iterator[ValidationError]:
    if not validator.is_type(instance, "string"):
        return
    if _compile_portable_ecma_regex(patrn).search(instance) is None:
        yield ValidationError(f"{instance!r} does not match {patrn!r}")


def _matches_any_pattern(patterns: Mapping[str, Any], key: str) -> bool:
    return any(_compile_portable_ecma_regex(pat).search(key) is not None for pat in patterns)


def _portable_pattern_properties(
    validator: Validator,
    pattern_properties: Mapping[str, Any],
    instance: Any,
    _schema: Any,
) -> Iterator[ValidationError]:
    if not validator.is_type(instance, "object"):
        return
    for pat, subschema in pattern_properties.items():
        compiled = _compile_portable_ecma_regex(pat)
        for k, v in instance.items():
            if compiled.search(k) is not None:
                yield from validator.descend(v, subschema, path=k, schema_path=pat)


def _find_additional_properties(instance: Mapping[str, Any], schema: Mapping[str, Any]) -> list[str]:
    properties = schema.get("properties", {})
    patterns = schema.get("patternProperties", {})
    return [
        prop
        for prop in instance
        if prop not in properties and not (patterns and _matches_any_pattern(patterns, prop))
    ]


def _portable_additional_properties(
    validator: Validator,
    additional: Any,
    instance: Any,
    schema: Any,
) -> Iterator[ValidationError]:
    if not validator.is_type(instance, "object"):
        return
    extras = _find_additional_properties(instance, schema)
    if validator.is_type(additional, "object"):
        for extra in extras:
            yield from validator.descend(instance[extra], additional, path=extra)
    elif not additional and extras:
        yield ValidationError(f"Additional properties are not allowed ({sorted(extras)!r})")


_PortableStrictValidator = validators.extend(
    _StrictDraft202012Validator,
    validators={
        "pattern": _portable_schema_pattern,
        "patternProperties": _portable_pattern_properties,
        "additionalProperties": _portable_additional_properties,
    },
)


def _to_plain_json(root: Any, reject_reserved: bool = False) -> tuple[bool, Any]:
    """Validate and copy a JSON-compatible tree into plain `dict`/`list` containers."""
    ancestors: set[int] = set()
    visited = 0

    def walk(node: Any, depth: int) -> tuple[bool, Any]:
        nonlocal visited
        visited += 1
        if visited > _MAX_JSON_NODES or depth > _MAX_JSON_DEPTH:
            return (False, None)
        # Scalars and keys are copied to exact builtin types, so the snapshot (and any cache entry
        # built from it) never holds a caller object: a `str` / `int` / `float` subclass instance
        # could otherwise carry overridden `__hash__` / `__eq__` / `__del__` into the cache.
        if node is None:
            return (True, None)
        if isinstance(node, bool):
            return (True, bool(node))
        if isinstance(node, str):
            return (True, str.__str__(node))
        if isinstance(node, int):
            # Canonical hashing rounds ints through float64; ints that are not exactly
            # representable would bind a rounded value, so they are rejected.
            exact_int = int.__int__(node)
            try:
                exact = int(float(exact_int)) == exact_int
            except OverflowError:
                exact = False
            return (True, exact_int) if exact else (False, None)
        if isinstance(node, float):
            return (True, float.__float__(node)) if math.isfinite(node) else (False, None)
        if isinstance(node, list):
            obj_id = id(node)
            if obj_id in ancestors:
                return (False, None)
            ancestors.add(obj_id)
            out_list: list[Any] = []
            for item in node:
                ok, converted = walk(item, depth + 1)
                if not ok:
                    ancestors.remove(obj_id)
                    return (False, None)
                out_list.append(converted)
            ancestors.remove(obj_id)
            return (True, out_list)
        if isinstance(node, Mapping):
            obj_id = id(node)
            if obj_id in ancestors:
                return (False, None)
            ancestors.add(obj_id)
            out_dict: dict[str, Any] = {}
            for k, v in node.items():
                if not isinstance(k, str):
                    ancestors.remove(obj_id)
                    return (False, None)
                key = str.__str__(k)
                if key in out_dict or (reject_reserved and key in _RESERVED_KEYS):
                    ancestors.remove(obj_id)
                    return (False, None)
                ok, converted = walk(v, depth + 1)
                if not ok:
                    ancestors.remove(obj_id)
                    return (False, None)
                out_dict[key] = converted
            ancestors.remove(obj_id)
            return (True, out_dict)
        return (False, None)

    return walk(root, 0)


def _is_valid_tool_name(tool: str) -> bool:
    return len(tool) <= _MAX_TOOL_NAME_CODE_POINTS and _LINE_BREAK_RE.search(tool) is None


def _prepare_call(call: Any) -> tuple[str | None, dict[str, Any] | None, str]:
    """Snapshot and hash a call once; any invalid or hostile call yields `(None, None, "")`."""
    try:
        if not isinstance(call, ToolCall):
            return (None, None, "")
        tool = call.tool
        raw_args = call.args
        if not isinstance(tool, str) or not _is_valid_tool_name(tool):
            return (None, None, "")
        if not isinstance(raw_args, Mapping):
            return (None, None, "")
        ok, plain_args = _to_plain_json(raw_args, True)
        if not ok or not isinstance(plain_args, dict):
            return (None, None, "")
        digest = sha256_canonical({"tool": tool, "args": plain_args})
        return (digest, plain_args, tool)
    except Exception:  # hostile Mapping/getter/recursion failures fail closed
        return (None, None, "")


def _tokenize_glob(pattern: str) -> tuple[_GlobToken, ...]:
    tokens: list[_GlobToken] = []
    i = 0
    n = len(pattern)
    while i < n:
        if pattern[i] == "*":
            count = 0
            while i < n and pattern[i] == "*":
                count += 1
                i += 1
            tokens.append(_GlobToken(kind="globstar" if count >= 2 else "star"))
        else:
            tokens.append(_GlobToken(kind="lit", ch=pattern[i]))
            i += 1
    return tuple(tokens)


def _match_tool_glob(tool: str, tokens: tuple[_GlobToken, ...]) -> bool:
    """O(T * P) anchored glob matcher: `*` = `[^.]+`, `**` = `.+` (immune to ReDoS; `tool` pre-bounded)."""
    if not tool:
        return False
    t_len = len(tool)
    prev = bytearray(t_len + 1)
    prev[0] = 1

    for tok in tokens:
        curr = bytearray(t_len + 1)
        if tok.kind == "lit":
            ch = tok.ch
            for j in range(t_len):
                if prev[j] and tool[j] == ch:
                    curr[j + 1] = 1
        elif tok.kind == "star":
            for j in range(t_len):
                if tool[j] != "." and (prev[j] or curr[j]):
                    curr[j + 1] = 1
        else:
            for j in range(t_len):
                if prev[j] or curr[j]:
                    curr[j + 1] = 1
        if not any(curr):
            return False
        prev = curr

    return bool(prev[t_len])


def _resolve_local_ref(root: dict[str, Any], pointer: str) -> tuple[bool, Any]:
    """Resolve a local JSON pointer `$ref`; returns `(False, None)` when it does not resolve."""
    if _LOCAL_REF_RE.fullmatch(pointer) is None:
        return (False, None)
    cur: Any = root
    for raw_part in pointer[2:].split("/"):
        seg = raw_part.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, list):
            if _ARRAY_INDEX_RE.fullmatch(seg) is None:
                return (False, None)
            idx = int(seg)
            if idx >= len(cur):
                return (False, None)
            cur = cur[idx]
        elif isinstance(cur, dict):
            if seg not in cur:
                return (False, None)
            cur = cur[seg]
        else:
            return (False, None)
    return (True, cur)


def _validate_ref(root: dict[str, Any], ref: Any, positions: set[str]) -> bool:
    """Every `$ref` must resolve locally to an object/boolean schema and not form a pure `$ref` cycle."""
    seen: set[int] = set()
    current: Any = ref
    while True:
        # The target must be a schema position recorded by the keyword walk (not `$defs`, `default`, ...).
        if not isinstance(current, str) or current not in positions:
            return False
        found, target = _resolve_local_ref(root, current)
        if not found:
            return False
        if isinstance(target, bool):
            return True
        if not isinstance(target, dict):
            return False
        if "$ref" not in target:
            return True
        if id(target) in seen:
            return False
        seen.add(id(target))
        current = target["$ref"]


def _escape_pointer_segment(seg: str) -> str:
    return seg.replace("~", "~0").replace("/", "~1")


def _validate_schema_keywords(schema: Any, pointer: str, positions: set[str]) -> bool:
    """Schema-aware keyword allow-list walk; records every schema position's JSON pointer."""
    positions.add(pointer)
    if isinstance(schema, bool):
        return True
    if not isinstance(schema, dict):
        return False
    for key, val in schema.items():
        if key not in _SCHEMA_KEYWORDS:
            return False
        child = f"{pointer}/{_escape_pointer_segment(key)}"
        if key in _SCHEMA_VALUED_KEYWORDS:
            if not _validate_schema_keywords(val, child, positions):
                return False
        elif key in _SCHEMA_ARRAY_KEYWORDS:
            if not isinstance(val, list) or not all(
                _validate_schema_keywords(sub, f"{child}/{i}", positions) for i, sub in enumerate(val)
            ):
                return False
        elif key in _SCHEMA_MAP_KEYWORDS:
            if key == "properties" and isinstance(val, dict) and not _RESERVED_KEYS.isdisjoint(val):
                return False
            if not isinstance(val, dict) or not all(
                _validate_schema_keywords(sub, f"{child}/{_escape_pointer_segment(k)}", positions)
                for k, sub in val.items()
            ):
                return False
        if key == "required" and isinstance(val, list):
            if any(isinstance(n, str) and n in _RESERVED_KEYS for n in val):
                return False
        elif key == "dependentRequired" and isinstance(val, dict):
            for trigger, needed in val.items():
                if trigger in _RESERVED_KEYS:
                    return False
                if isinstance(needed, list) and any(
                    isinstance(n, str) and n in _RESERVED_KEYS for n in needed
                ):
                    return False
    return True


def _validate_user_schema_safety(root: Any) -> bool:
    positions: set[str] = set()
    if not isinstance(root, dict) or not _validate_schema_keywords(root, "#", positions):
        return False
    ancestors: set[int] = set()
    visited = 0

    def walk(node: Any, depth: int) -> bool:
        nonlocal visited
        visited += 1
        if visited > _MAX_JSON_NODES or depth > _MAX_JSON_DEPTH:
            return False
        if isinstance(node, float):
            return math.isfinite(node)
        if not isinstance(node, (dict, list)):
            return True
        obj_id = id(node)
        if obj_id in ancestors:
            return False
        ancestors.add(obj_id)
        if isinstance(node, list):
            for item in node:
                if not walk(item, depth + 1):
                    ancestors.remove(obj_id)
                    return False
            ancestors.remove(obj_id)
            return True

        if "$ref" in node and not _validate_ref(root, node["$ref"], positions):
            ancestors.remove(obj_id)
            return False
        if "$dynamicRef" in node or "$id" in node:
            ancestors.remove(obj_id)
            return False
        if "$schema" in node:
            if node["$schema"] != _META_SCHEMA:
                ancestors.remove(obj_id)
                return False
        if "pattern" in node and isinstance(node["pattern"], str):
            if not check_regex_safety(node["pattern"]).ok:
                ancestors.remove(obj_id)
                return False
        if "patternProperties" in node and isinstance(node["patternProperties"], dict):
            for pat_key in node["patternProperties"]:
                if not isinstance(pat_key, str) or not check_regex_safety(pat_key).ok:
                    ancestors.remove(obj_id)
                    return False

        for val in node.values():
            if not walk(val, depth + 1):
                ancestors.remove(obj_id)
                return False
        ancestors.remove(obj_id)
        return True

    return walk(root, 0)


def _compile_user_schema(raw_schema: Any) -> Validator | None:
    if not _validate_user_schema_safety(raw_schema):
        return None
    try:
        cache_key = canonical_json(raw_schema)
    except (TypeError, ValueError):
        return None

    with _SCHEMA_CACHE_LOCK:
        cached = _SCHEMA_CACHE.get(cache_key)
        if cached is not None:
            _SCHEMA_CACHE.move_to_end(cache_key)
            return cached

    try:
        Draft202012Validator.check_schema(raw_schema)
        validator = _PortableStrictValidator(raw_schema, registry=_EMPTY_REGISTRY)
    except Exception:
        return None

    with _SCHEMA_CACHE_LOCK:
        while len(_SCHEMA_CACHE) >= _MAX_SCHEMA_CACHE:
            _SCHEMA_CACHE.popitem(last=False)
        _SCHEMA_CACHE[cache_key] = validator
    return validator


def _parse_dot_path(path_str: str) -> tuple[str, ...] | None:
    if _DOT_PATH_RE.match(path_str) is None:
        return None
    segments = tuple(path_str[2:].split("."))
    if any(seg in _BANNED_PATH_SEGMENTS for seg in segments):
        return None
    return segments


# Upper bound of the compiled-policy cache (rule C-14, Task 002-31).
TOOL_POLICY_CACHE_MAX_ENTRIES = 64

# Bounded LRU of compiled policies keyed by `sha256(jcs(snapshot))` (rule C-14, AD-8). The key is
# the content digest of an isolated plain-data snapshot, never object identity. An entry is the
# compiled policy only: no document text, no `args`, no reference to the caller's policy object
# (the compile consumed the snapshot). Only a successful compile is stored. The `threading.Lock`
# guards the `OrderedDict`; the compile runs outside it, so two threads that miss on the same
# digest at once may both compile. That duplicate is harmless: both results are equal, the first
# stored entry wins, the second is dropped, and the verdicts are identical.
_POLICY_CACHE: OrderedDict[str, _CompiledPolicy] = OrderedDict()
_POLICY_CACHE_LOCK = threading.Lock()


def _cache_get(digest: str) -> _CompiledPolicy | None:
    """Returns the compiled policy cached under `digest` (marking it most recently used) or `None`."""
    with _POLICY_CACHE_LOCK:
        hit = _POLICY_CACHE.get(digest)
        if hit is not None:
            _POLICY_CACHE.move_to_end(digest)
        return hit


def _cache_put(digest: str, compiled: _CompiledPolicy) -> _CompiledPolicy:
    """Stores `compiled` unless a concurrent compile already did; returns the entry now cached.

    Evicted entries are dropped only after the lock is released, so a finalizer that runs on
    their release can call `check` without deadlocking on the non-reentrant lock.
    """
    evicted: list[_CompiledPolicy] = []
    with _POLICY_CACHE_LOCK:
        existing = _POLICY_CACHE.get(digest)
        if existing is not None:
            _POLICY_CACHE.move_to_end(digest)
            result = existing
        else:
            _POLICY_CACHE[digest] = compiled
            while len(_POLICY_CACHE) > TOOL_POLICY_CACHE_MAX_ENTRIES:
                evicted.append(_POLICY_CACHE.popitem(last=False)[1])
            result = compiled
    del evicted
    return result


def _tool_policy_cache_entries() -> list[tuple[str, _CompiledPolicy]]:
    """Test-only: the cached `(digest, compiled)` pairs, least recently used first."""
    with _POLICY_CACHE_LOCK:
        return list(_POLICY_CACHE.items())


def _clear_tool_policy_cache() -> None:
    """Test-only: empties the compiled-policy cache."""
    with _POLICY_CACHE_LOCK:
        dropped = list(_POLICY_CACHE.values())
        _POLICY_CACHE.clear()
    del dropped

# Test-only compile counter (Task 002-07): each policy compile increments it.
_COMPILE_COUNT = 0


def _tool_policy_stats() -> dict[str, int]:
    """Test-only: reads the policy-compile counter as `{"compile_count": n}`."""
    return {"compile_count": _COMPILE_COUNT}


def _reset_tool_policy_stats() -> None:
    """Test-only: clears the policy-compile counter."""
    global _COMPILE_COUNT
    _COMPILE_COUNT = 0


def _compile_policy(raw_policy: dict[str, Any]) -> _CompiledPolicy | None:
    global _COMPILE_COUNT
    _COMPILE_COUNT += 1
    sv = validate_schema("tool-policy", raw_policy)
    if not sv.ok:
        return None

    raw_rot = raw_policy.get("rule_of_two")
    if raw_rot is not None:
        rule_of_two = _CompiledRuleOfTwo(
            enabled=raw_rot["enabled"],
            downgrade_action=raw_rot["downgrade_action"],
        )
    else:
        rule_of_two = _CompiledRuleOfTwo(enabled=True, downgrade_action="approve")

    compiled_rules: list[_CompiledRule] = []
    seen_ids: set[str] = set()
    for rule in raw_policy["tools"]:
        if rule["id"] in seen_ids:
            return None
        seen_ids.add(rule["id"])
        glob_tokens = _tokenize_glob(rule["match"])
        verdict: ToolVerdictKind = rule["verdict"]
        if "labels" in rule:
            labels: tuple[ToolLabel, ...] = tuple(rule["labels"])
        else:
            labels = () if verdict == "deny" else ("C",)
        deny_fields = frozenset(rule.get("deny_fields", ()))

        args_schema_val: Validator | None = None
        if "args_schema" in rule:
            args_schema_val = _compile_user_schema(rule["args_schema"])
            if args_schema_val is None:
                return None

        compiled_deny_if: list[_CompiledDenyIf] = []
        if "deny_if" in rule:
            raw_deny_if = rule["deny_if"]
            preds = raw_deny_if if isinstance(raw_deny_if, list) else [raw_deny_if]
            for pred in preds:
                if "args_schema_not" in pred:
                    validator = _compile_user_schema(pred["args_schema_not"])
                    if validator is None:
                        return None
                    compiled_deny_if.append(
                        _CompiledDenyIf(kind="args_schema_not", validator=validator)
                    )
                else:
                    segments = _parse_dot_path(pred["path"])
                    if segments is None:
                        return None
                    when_missing: Literal["deny", "ignore"] = pred.get("when_missing", "deny")
                    op = pred["op"]
                    if op == "matches":
                        val = pred["value"]
                        if not isinstance(val, str) or not check_regex_safety(val).ok:
                            return None
                        try:
                            compiled_re = _compile_portable_ecma_regex(val)
                        except re.error:
                            return None
                        compiled_deny_if.append(
                            _CompiledDenyIf(
                                kind="matches",
                                segments=segments,
                                when_missing=when_missing,
                                regex=compiled_re,
                            )
                        )
                    else:
                        compiled_deny_if.append(
                            _CompiledDenyIf(
                                kind=op,
                                segments=segments,
                                value=pred["value"],
                                when_missing=when_missing,
                            )
                        )

        compiled_rules.append(
            _CompiledRule(
                id=rule["id"],
                glob_tokens=glob_tokens,
                verdict=verdict,
                labels=labels,
                deny_fields=deny_fields,
                deny_if=tuple(compiled_deny_if),
                args_schema=args_schema_val,
            )
        )

    return _CompiledPolicy(rule_of_two=rule_of_two, rules=tuple(compiled_rules))


def _has_denied_field(root: dict[str, Any], deny_fields: frozenset[str]) -> bool:
    if not deny_fields:
        return False
    stack: list[Any] = [root]
    while stack:
        cur = stack.pop()
        if isinstance(cur, list):
            stack.extend(cur)
        elif isinstance(cur, dict):
            for k, v in cur.items():
                if k in deny_fields:
                    return True
                stack.append(v)
    return False


def _resolve_own_dot_path(
    args: dict[str, Any], segments: tuple[str, ...]
) -> tuple[Literal["found", "missing", "blocked"], Any]:
    """`missing`: own key absent at some step; `blocked`: a present intermediate is not a plain object."""
    cur: Any = args
    for seg in segments:
        if seg in _BANNED_PATH_SEGMENTS:
            return ("missing", None)
        if not isinstance(cur, dict):
            return ("blocked", None)
        if seg not in cur:
            return ("missing", None)
        cur = cur[seg]
    return ("found", cur)


def _strict_json_equal(a: Any, b: Any) -> bool:
    """Type-exact JSON equality rejecting Python `True == 1` and `False == 0`."""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a is b
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if isinstance(a, str) and isinstance(b, str):
        return a == b
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return False
        return all(_strict_json_equal(x, y) for x, y in zip(a, b, strict=True))
    if isinstance(a, dict) and isinstance(b, dict):
        if len(a) != len(b):
            return False
        for k, v in a.items():
            if k not in b or not _strict_json_equal(v, b[k]):
                return False
        return True
    return False


def _evaluate_deny_if(pred: _CompiledDenyIf, args: dict[str, Any]) -> bool:
    if pred.kind == "args_schema_not":
        assert pred.validator is not None
        try:
            return not pred.validator.is_valid(args)
        except Exception:
            return True

    status, actual = _resolve_own_dot_path(args, pred.segments)
    if status == "blocked":
        return True
    if status == "missing":
        return pred.when_missing == "deny"

    if pred.kind == "matches":
        assert pred.regex is not None
        # A present non-string target can never satisfy a string safety regex: fail closed.
        return not isinstance(actual, str) or pred.regex.search(actual) is not None

    if pred.kind == "missing_item":
        if not isinstance(actual, list):
            return True
        return not any(_strict_json_equal(item, pred.value) for item in actual)

    # pred.kind == "equals"
    return _strict_json_equal(actual, pred.value)


def _extract_session_labels(session_labels: SessionLabels | None) -> frozenset[ToolLabel]:
    if session_labels is None:
        # Fail closed: unknown session state is treated as tainted (`A` = untrusted read).
        return frozenset({"A"})
    if not isinstance(session_labels, SessionLabels):
        raise TypeError(
            f"Expected SessionLabels for session_labels, got {type(session_labels).__name__}"
        )
    raw = session_labels.labels
    if isinstance(raw, (str, bytes)) or not isinstance(raw, (frozenset, set, tuple, list)):
        raise TypeError("Expected frozenset, set, tuple, or list for session_labels.labels")
    out: set[ToolLabel] = set()
    for item in raw:
        if not isinstance(item, str) or item not in _TOOL_LABEL_SET:
            raise ValueError(f"Invalid ToolLabel: {item!r}")
        out.add(item)  # type: ignore[arg-type]
    return frozenset(out)


def check(
    call: ToolCall,
    policy: ToolPolicy | None,
    session_labels: SessionLabels | None = None,
) -> ToolVerdict:
    """Evaluate a copilot tool call against a deny-by-default `ToolPolicy`.

    Never raises on hostile `call`/`policy` values (invalid input is denied); invalid
    `session_labels` values (trusted caller input) raise `TypeError`/`ValueError`.

    Args:
        call: Candidate tool invocation `{tool, args}`.
        policy: Tool policy mapping (`None` or empty mapping denies fail-closed).
        session_labels: Session labels (`A`/`B`/`C`); `None` is evaluated as `{"A"}`.

    Returns:
        Frozen `ToolVerdict(verdict, rule_id, args_sha256)`.
    """
    labels = _extract_session_labels(session_labels)
    args_sha256, plain_args, tool = _prepare_call(call)
    if args_sha256 is None or plain_args is None:
        return ToolVerdict(verdict="deny", rule_id="invalid_args", args_sha256=None)

    compiled: _CompiledPolicy | None
    try:
        if policy is None:
            return ToolVerdict(verdict="deny", rule_id="policy_missing", args_sha256=args_sha256)
        if not isinstance(policy, Mapping):
            return ToolVerdict(verdict="deny", rule_id="policy_invalid", args_sha256=args_sha256)
        if len(policy) == 0:
            return ToolVerdict(verdict="deny", rule_id="policy_missing", args_sha256=args_sha256)
        ok_pol, plain_policy = _to_plain_json(policy)
        compiled = None
        if ok_pol and isinstance(plain_policy, dict):
            # Rule C-14: one isolated snapshot feeds both the digest and the compile.
            try:
                digest: str | None = sha256_canonical(plain_policy)
            except Exception:
                # A snapshot that is valid but not canonicalizable (a lone surrogate in a
                # `deny_fields` item or a `deny_if` value) compiles as before, uncached.
                digest = None
            if digest is None:
                compiled = _compile_policy(plain_policy)
            else:
                compiled = _cache_get(digest)
                if compiled is None:
                    compiled = _compile_policy(plain_policy)
                    if compiled is not None:
                        compiled = _cache_put(digest, compiled)
    except Exception:  # hostile policy Mapping fails closed
        compiled = None
    if compiled is None:
        return ToolVerdict(verdict="deny", rule_id="policy_invalid", args_sha256=args_sha256)

    has_untrusted_read = "A" in labels
    best_verdict: ToolVerdictKind | None = None
    best_rule_id: str | None = None

    for rule in compiled.rules:
        if not _match_tool_glob(tool, rule.glob_tokens):
            continue

        effective: ToolVerdictKind = rule.verdict
        if effective != "deny":
            if _has_denied_field(plain_args, rule.deny_fields):
                effective = "deny"
            if effective != "deny":
                for pred in rule.deny_if:
                    if _evaluate_deny_if(pred, plain_args):
                        effective = "deny"
                        break
            if effective != "deny" and rule.args_schema is not None:
                try:
                    valid = bool(rule.args_schema.is_valid(plain_args))
                except Exception:
                    valid = False
                if not valid:
                    effective = "deny"
            if (
                effective != "deny"
                and compiled.rule_of_two.enabled
                and has_untrusted_read
                and "C" in rule.labels
                and _VERDICT_RANK[compiled.rule_of_two.downgrade_action] > _VERDICT_RANK[effective]
            ):
                # Stricter-of: an `approve` rule labelled `C` becomes `deny` under `downgrade_action: deny`.
                effective = compiled.rule_of_two.downgrade_action

        if best_verdict is None or _VERDICT_RANK[effective] > _VERDICT_RANK[best_verdict]:
            best_verdict = effective
            best_rule_id = rule.id

    if best_verdict is None or best_rule_id is None:
        return ToolVerdict(verdict="deny", rule_id="unlisted_tool", args_sha256=args_sha256)

    return ToolVerdict(verdict=best_verdict, rule_id=best_rule_id, args_sha256=args_sha256)


def _trim_unicode(text: str) -> str:
    """Strip leading/trailing Unicode `White_Space` and `Cf` characters."""
    start, end = 0, len(text)
    while start < end and _is_trimmable(text[start]):
        start += 1
    while end > start and _is_trimmable(text[end - 1]):
        end -= 1
    return text[start:end]


def verify_approval(call: ToolCall, approval: Approval) -> ApprovalResult:
    """Verify a human approval bound to canonical `{tool, args}` SHA-256.

    `approver_id`/`agent_actor_id` are trimmed of Unicode `White_Space` and `Cf` characters before
    the empty check; self-approval compares the trimmed identities as exact strings (no case folding
    or Unicode normalization). `approval` is trusted caller input; a hostile object may raise.

    Args:
        call: Tool invocation to authorize.
        approval: Approval payload with `args_sha256`, `approver_id`, and `agent_actor_id`.

    Returns:
        Frozen `ApprovalResult(verdict="allow")` or `ApprovalResult(verdict="deny", reason=...)`.
    """
    if not isinstance(approval, Approval) or not isinstance(approval.approver_id, str):
        return ApprovalResult(verdict="deny", reason="empty_approver_id")
    approver_trimmed = _trim_unicode(approval.approver_id)
    if not approver_trimmed:
        return ApprovalResult(verdict="deny", reason="empty_approver_id")

    if not isinstance(approval.agent_actor_id, str):
        return ApprovalResult(verdict="deny", reason="self_approval_forbidden")
    actor_trimmed = _trim_unicode(approval.agent_actor_id)
    if not actor_trimmed or approver_trimmed == actor_trimmed:
        return ApprovalResult(verdict="deny", reason="self_approval_forbidden")

    if not isinstance(approval.args_sha256, str) or _HEX64_RE.match(approval.args_sha256) is None:
        return ApprovalResult(verdict="deny", reason="args_sha256_mismatch")

    expected_sha, _, _ = _prepare_call(call)
    if expected_sha is None:
        return ApprovalResult(verdict="deny", reason="args_sha256_mismatch")

    if not hmac.compare_digest(approval.args_sha256, expected_sha):
        return ApprovalResult(verdict="deny", reason="args_sha256_mismatch")

    return ApprovalResult(verdict="allow", reason=None)


__all__ = [
    "Approval",
    "ApprovalReason",
    "ApprovalResult",
    "SessionLabels",
    "TOOL_LABELS",
    "ToolCall",
    "ToolLabel",
    "ToolPolicy",
    "ToolVerdict",
    "ToolVerdictKind",
    "check",
    "verify_approval",
]
