"""Policy loading and hierarchical policy resolution (`inguard.core`).

`load_policy` parses YAML 1.2 (core schema) / JSON text or copies a mapping, validates it against
`schemas/policy.schema.json`, normalizes legacy secret aliases, proves that every
`{tenant, type, composite}` combination resolves to a consistent configuration, and returns a
frozen handle caching `policy_sha256 = sha256(jcs(normalized policy_doc))`.

Hash point: the digest covers the document AFTER parsing into plain JSON and AFTER legacy
secret-alias normalization (idempotent), so text, mapping, handle, and `handle.policy_doc`
inputs all hash identically. TypeScript computes the same value.

Hardening (identical in both runtimes): every `%` directive (`%YAML 1.2` included, rule C-13), explicit tags,
anchors/aliases, duplicate and non-string keys, non-finite numbers, integers beyond 2**53, lone
surrogates, depth > 64, and more than 100,000 nodes are rejected; finite integral floats become
integers. Errors never echo policy text.

YAML note: PyYAML implements YAML 1.1 resolvers (`yes`/`no` booleans, sexagesimal and `1_000`
integers, timestamps, merge keys). The loader here swaps them for the YAML 1.2 core schema so
that both runtimes read the same scalars as the TypeScript `yaml` package.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import Any
import re
import weakref

import yaml

from inguard._canonical import sha256_canonical
from inguard._yaml_gate import has_yaml_directive, has_yaml_raw_hazard, violates_yaml_structure
from inguard.core._schema_errors import schema_problems
from inguard.core.types import (
    CANONICAL_SECRET_KINDS,
    CHANNELS,
    ExtraSecretPattern,
    PolicyDoc,
    PolicyHandle,
    PolicyKey,
    PolicyProtectedFragment,
    PolicyResolution,
    PolicyResolutionError,
    PolicyResolutionOk,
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

_MAX_JSON_DEPTH = 64
_MAX_NODES = 100_000
_MAX_SAFE = 2**53
_MAX_FLOW_NESTING = _MAX_JSON_DEPTH + 1
_YAML_FORBIDDEN_RE = re.compile(
    "[\u0000-\u0009\u000b\u000c\u000e-\u001f\u007f-\u009f\u2028\u2029\ufeff\ufffe\uffff]|\r(?!\n)"
)
_JSON_NUMBER_RE = re.compile(r"-?(?:0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?")
_HEX4_RE = re.compile(r"[0-9a-fA-F]{4}")
_JSON_WS = " \t\n\r"
_DEFAULT_PLACEHOLDER = "[удалено: <kind>]"
_DEFAULT_MAX_ENCODED_TOKEN_LEN = 4096
_MERGE_SKIP_KEYS = frozenset({"inherit", "composites", "types"})
_SECRET_ALIASES = {"openai_key": "sk", "github_token": "ghp", "aws_access_key": "akia"}
_CHANNEL_SET = frozenset(CHANNELS)


class PolicyError(ValueError):
    """Typed error raised by `load_policy` for unparseable, schema-invalid, or inconsistent policies."""

    code = "policy_invalid"

    def __init__(self, message: str | None = None) -> None:
        super().__init__("policy_invalid" if message is None else message)


class _InvalidPolicy(Exception):
    """Internal: resolution found an inconsistent policy (`policy_invalid`)."""


class _MissingPolicy(Exception):
    """Internal: resolution key is not covered by the policy (`policy_missing`)."""


# ----------------------------------------------------------------------------- YAML 1.2 loader


class _Yaml12Loader(yaml.SafeLoader):
    """SafeLoader using the YAML 1.2 core schema and rejecting duplicate / non-string keys."""

    yaml_implicit_resolvers: dict[Any, Any] = {}


_Yaml12Loader.add_implicit_resolver("tag:yaml.org,2002:null", re.compile(r"^(?:~|null|Null|NULL|)$"), ["~", "n", "N", ""])
_Yaml12Loader.add_implicit_resolver(
    "tag:yaml.org,2002:bool", re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"), list("tTfF")
)
_Yaml12Loader.add_implicit_resolver(
    "tag:yaml.org,2002:int",
    re.compile(r"^(?:[-+]?[0-9]+|0o[0-7]+|0x[0-9a-fA-F]+)$"),
    list("-+0123456789"),
)
_Yaml12Loader.add_implicit_resolver(
    "tag:yaml.org,2002:float",
    re.compile(
        r"^(?:[-+]?(?:\.[0-9]+|[0-9]+(?:\.[0-9]*)?)(?:[eE][-+]?[0-9]+)?"
        r"|[-+]?\.(?:inf|Inf|INF)|\.(?:nan|NaN|NAN))$"
    ),
    list("-+0123456789."),
)


def _construct_int(loader: yaml.SafeLoader, node: yaml.nodes.ScalarNode) -> int:
    text = str(loader.construct_scalar(node))
    if text.startswith("0o"):
        return int(text[2:], 8)
    if text.startswith("0x"):
        return int(text[2:], 16)
    return int(text, 10)


def _construct_float(loader: yaml.SafeLoader, node: yaml.nodes.ScalarNode) -> float:
    text = str(loader.construct_scalar(node))
    bare = text.lstrip("+-").lower()
    if bare == ".inf":
        return float("-inf") if text.startswith("-") else float("inf")
    if bare == ".nan":
        return float("nan")
    return float(text)


def _construct_unique_mapping(
    loader: yaml.SafeLoader, node: yaml.nodes.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if not isinstance(key, str):
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping", node.start_mark, "mapping keys must be strings", key_node.start_mark
            )
        if key in mapping:
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping", node.start_mark, "found duplicate key", key_node.start_mark
            )
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_Yaml12Loader.add_constructor("tag:yaml.org,2002:int", _construct_int)
_Yaml12Loader.add_constructor("tag:yaml.org,2002:float", _construct_float)
_Yaml12Loader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping)


# ----------------------------------------------------------------------------- helpers


def _is_map(value: Any) -> bool:
    return isinstance(value, Mapping)


def _is_seq(value: Any) -> bool:
    return isinstance(value, (list, tuple))


def _own_get(obj: Any, key: Any) -> Any:
    if not _is_map(obj) or not isinstance(key, str):
        return None
    return obj.get(key)


def _combine_surrogates(text: str) -> str:
    """Combine valid surrogate pairs (YAML `\\uD83D\\uDE00` escapes); a lone surrogate is rejected."""
    try:
        return text.encode("utf-16", "surrogatepass").decode("utf-16")
    except UnicodeError:
        raise PolicyError("policy document contains a lone surrogate") from None


def _clone_json(value: Any, depth: int, budget: list[int]) -> Any:
    """Deep-copy into plain dict/list enforcing the JSON data model shared with TypeScript."""
    if depth > _MAX_JSON_DEPTH:
        raise PolicyError("policy document nests too deeply")
    budget[0] += 1
    if budget[0] > _MAX_NODES:
        raise PolicyError("policy document has too many nodes")
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, str):
        return _combine_surrogates(value)
    if isinstance(value, int):
        if abs(value) > _MAX_SAFE:
            raise PolicyError("policy document contains an integer beyond 2^53")
        return int(value)
    if isinstance(value, float):
        if value != value or value in (float("inf"), float("-inf")):
            raise PolicyError("policy document contains a non-finite number")
        if value.is_integer():
            as_int = int(value)
            if abs(as_int) > _MAX_SAFE:
                raise PolicyError("policy document contains an integer beyond 2^53")
            return as_int
        return float(value)
    if _is_seq(value):
        return [_clone_json(item, depth + 1, budget) for item in value]
    if _is_map(value):
        out: dict[str, Any] = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise PolicyError("policy document mapping keys must be strings")
            budget[0] += 1
            if budget[0] > _MAX_NODES:
                raise PolicyError("policy document has too many nodes")
            out[_combine_surrogates(k)] = _clone_json(v, depth + 1, budget)
        return out
    raise PolicyError("policy document contains a non-JSON value")


def _freeze(value: Any) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({k: _freeze(v) for k, v in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(v) for v in value)
    return value


def _scan_yaml_events(text: str) -> None:
    """Reject tags, anchors, aliases, extra documents, and oversize streams (Gate B ran before)."""
    documents = 0
    nodes = 0
    depth = 0
    for event in yaml.parse(text, Loader=_Yaml12Loader):
        if isinstance(event, yaml.DocumentStartEvent):
            documents += 1
            if documents > 1:
                raise PolicyError("policy text contains more than one YAML document")
        elif isinstance(event, yaml.AliasEvent):
            raise PolicyError("policy text uses YAML aliases")
        elif isinstance(event, (yaml.SequenceEndEvent, yaml.MappingEndEvent)):
            depth -= 1
        elif isinstance(event, (yaml.ScalarEvent, yaml.SequenceStartEvent, yaml.MappingStartEvent)):
            nodes += 1
            if isinstance(event, (yaml.SequenceStartEvent, yaml.MappingStartEvent)):
                depth += 1
                if depth > _MAX_FLOW_NESTING:
                    raise PolicyError("policy text nests too deeply")
            if nodes > _MAX_NODES:
                raise PolicyError("policy document has too many nodes")
            if event.anchor is not None:
                raise PolicyError("policy text uses YAML anchors")
            if event.tag is not None:
                raise PolicyError("policy text uses explicit YAML tags")


def _gate_yaml_chars(text: str) -> None:
    """Character gate shared with TypeScript: raw NEL/LS/PS, TAB, bare CR, C0/C1 controls."""
    if _YAML_FORBIDDEN_RE.search(text):
        raise PolicyError("policy text contains a forbidden control, TAB, or line-break character")


def _precheck_bracket_depth(text: str) -> None:
    """Cheap raw bracket-depth pre-check (identical in TypeScript): bounds PyYAML scanner work."""
    depth = 0
    for ch in text:
        if ch == "[" or ch == "{":
            depth += 1
            if depth > _MAX_FLOW_NESTING:
                raise PolicyError("policy text nests too deeply")
        elif (ch == "]" or ch == "}") and depth > 0:
            depth -= 1


def _parse_json_text(text: str) -> Any:
    """Strict JSON parser (same grammar and rules as the TypeScript twin); duplicate keys rejected."""
    n = len(text)
    pos = 0

    def fail() -> Any:
        raise PolicyError("policy text is not valid JSON")

    def ws() -> None:
        nonlocal pos
        while pos < n and text[pos] in _JSON_WS:
            pos += 1

    def string() -> str:
        nonlocal pos
        pos += 1
        out: list[str] = []
        while True:
            if pos >= n:
                fail()
            ch = text[pos]
            if ch == '"':
                pos += 1
                return "".join(out)
            if ord(ch) < 0x20:
                fail()
            if ch != "\\":
                out.append(ch)
                pos += 1
                continue
            esc = text[pos + 1] if pos + 1 < n else ""
            pos += 2
            simple = {'"': '"', "\\": "\\", "/": "/", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}
            if esc in simple:
                out.append(simple[esc])
            elif esc == "u":
                hex4 = text[pos : pos + 4]
                if not _HEX4_RE.fullmatch(hex4):
                    fail()
                pos += 4
                unit = int(hex4, 16)
                if 0xD800 <= unit <= 0xDBFF:
                    nxt = text[pos : pos + 6]
                    if nxt.startswith("\\u") and _HEX4_RE.fullmatch(nxt[2:]):
                        low = int(nxt[2:], 16)
                        if 0xDC00 <= low <= 0xDFFF:
                            pos += 6
                            out.append(chr(0x10000 + ((unit - 0xD800) << 10) + (low - 0xDC00)))
                            continue
                    fail()
                elif 0xDC00 <= unit <= 0xDFFF:
                    fail()
                else:
                    out.append(chr(unit))
            else:
                fail()

    def value(depth: int) -> Any:
        nonlocal pos
        if depth > _MAX_JSON_DEPTH:
            raise PolicyError("policy document nests too deeply")
        ws()
        ch = text[pos] if pos < n else ""
        if ch == "{":
            pos += 1
            obj: dict[str, Any] = {}
            ws()
            if pos < n and text[pos] == "}":
                pos += 1
                return obj
            while True:
                ws()
                if pos >= n or text[pos] != '"':
                    fail()
                key = string()
                if key in obj:
                    fail()
                ws()
                if pos >= n or text[pos] != ":":
                    fail()
                pos += 1
                obj[key] = value(depth + 1)
                ws()
                if pos < n and text[pos] == ",":
                    pos += 1
                elif pos < n and text[pos] == "}":
                    pos += 1
                    return obj
                else:
                    fail()
        if ch == "[":
            pos += 1
            arr: list[Any] = []
            ws()
            if pos < n and text[pos] == "]":
                pos += 1
                return arr
            while True:
                arr.append(value(depth + 1))
                ws()
                if pos < n and text[pos] == ",":
                    pos += 1
                elif pos < n and text[pos] == "]":
                    pos += 1
                    return arr
                else:
                    fail()
        if ch == '"':
            return string()
        for word, literal in (("true", True), ("false", False), ("null", None)):
            if text.startswith(word, pos):
                pos += len(word)
                return literal
        m = _JSON_NUMBER_RE.match(text, pos)
        if m is None:
            fail()
        assert m is not None
        pos = m.end()
        if m.group(1) is None and m.group(2) is None:
            if len(m.group(0).lstrip("-")) > 16:
                raise PolicyError("policy document contains an integer beyond 2^53")
            integer = int(m.group(0))
            if abs(integer) > _MAX_SAFE:
                raise PolicyError("policy document contains an integer beyond 2^53")
            return integer
        return float(m.group(0))

    result = value(0)
    ws()
    if pos != n:
        fail()
    return result


def _parse_text(text: str) -> Any:
    stripped = text.lstrip(_JSON_WS)
    if stripped.startswith("{"):
        try:
            return _parse_json_text(text)
        except PolicyError:
            raise
        except (RecursionError, ValueError):
            raise PolicyError("policy text is not valid JSON") from None
    # Rule C-13 order: Gate A (character gate, then A2 to A4), Gate B, the parse events, Gate C,
    # Gate D, then the composition.
    _gate_yaml_chars(text)
    if has_yaml_raw_hazard(text):
        raise PolicyError(
            "policy text holds a forbidden character, surrogate escape, key-indicator line, or document-end line"
        )
    if has_yaml_directive(text):
        raise PolicyError("policy text contains a YAML % directive")
    _precheck_bracket_depth(text)
    return _parse_yaml_text(text)


def _parse_yaml_text(text: str) -> Any:
    try:
        _scan_yaml_events(text)
        if violates_yaml_structure(text, _Yaml12Loader):
            raise PolicyError("policy text is outside the portable YAML subset")
        return yaml.load(text, Loader=_Yaml12Loader)  # noqa: S506 - SafeLoader subclass
    except PolicyError:
        raise
    except Exception:  # noqa: BLE001 - YAMLError, RecursionError, TypeError, ...: contract kind
        raise PolicyError("policy text is not valid YAML/JSON") from None


def _parse_raw(raw: Any) -> dict[str, Any]:
    parsed: Any = _parse_text(raw) if isinstance(raw, str) else raw
    cloned = _clone_json(parsed, 0, [0])
    if not isinstance(cloned, dict):
        raise PolicyError("policy document root must be a mapping")
    return cloned


def _normalize_secret_kinds(cfg: Any) -> None:
    if not isinstance(cfg, dict) or not isinstance(cfg.get("kinds"), list):
        return
    seen: set[str] = set()
    out: list[str] = []
    for kind in cfg["kinds"]:
        canon = _SECRET_ALIASES.get(kind, kind)
        if canon not in seen:
            seen.add(canon)
            out.append(canon)
    cfg["kinds"] = out


def _normalize_scope(scope: Any) -> None:
    if not isinstance(scope, dict):
        return
    _normalize_secret_kinds(scope.get("secrets"))
    output = scope.get("output")
    if isinstance(output, dict):
        _normalize_secret_kinds(output.get("secrets"))
    comps = scope.get("composites")
    if isinstance(comps, dict):
        for comp in comps.values():
            _normalize_scope(comp)


def _normalize_aliases(doc: dict[str, Any]) -> None:
    _normalize_scope(doc.get("defaults"))
    tenants = doc.get("tenants")
    if isinstance(tenants, dict):
        for tenant in tenants.values():
            _normalize_scope(tenant)
            if isinstance(tenant, dict) and isinstance(tenant.get("types"), dict):
                for type_def in tenant["types"].values():
                    _normalize_scope(type_def)


def _merge_into(base: dict[str, Any], over: Any) -> dict[str, Any]:
    if not _is_map(over):
        return base
    for k, nxt in over.items():
        if k in _MERGE_SKIP_KEYS:
            continue
        prev = base.get(k)
        if _is_map(prev) and _is_map(nxt):
            base[k] = _merge_into(_merge_into({}, prev), nxt)
        elif _is_map(nxt):
            base[k] = _merge_into({}, nxt)
        else:
            base[k] = nxt
    return base


def _inherit_chain(types: Any, start: Any, seeded: Sequence[str]) -> list[Any]:
    visited = set(seeded)
    chain: list[Any] = []
    cur = start
    while _is_map(cur) and "inherit" in cur:
        name = cur["inherit"]
        if not isinstance(name, str) or name in visited:
            raise _InvalidPolicy("inherit cycle or invalid target")
        target = _own_get(types, name)
        if not _is_map(target):
            raise _InvalidPolicy("inherit target does not exist")
        visited.add(name)
        chain.insert(0, target)
        cur = target
    return chain


def _resolve_secrets(cfg: Any) -> ResolvedSecretsConfig:
    c: Mapping[str, Any] = cfg if _is_map(cfg) else {}
    return ResolvedSecretsConfig(
        enabled=c.get("enabled", True),
        kinds=tuple(c["kinds"]) if "kinds" in c else tuple(CANONICAL_SECRET_KINDS),
        extra_patterns=tuple(
            ExtraSecretPattern(kind=p["kind"], pattern=p["pattern"]) for p in c.get("extra_patterns", ())
        ),
        exclude_patterns=tuple(c.get("exclude_patterns", ())),
        placeholder=c.get("placeholder", _DEFAULT_PLACEHOLDER),
        max_encoded_token_len=c.get("max_encoded_token_len", _DEFAULT_MAX_ENCODED_TOKEN_LEN),
    )


def _section(merged: Mapping[str, Any], name: str) -> Mapping[str, Any]:
    value = merged.get(name)
    return value if _is_map(value) else {}


def _build(doc: Mapping[str, Any], sha: str, key: Mapping[str, Any], merged: Mapping[str, Any]) -> ResolvedPolicy:
    l0 = _section(merged, "l0")
    normalize = _section(merged, "normalize")
    l1 = _section(merged, "l1")
    l2 = _section(merged, "l2")
    span = _section(merged, "span")
    output = _section(merged, "output")
    audit = _section(merged, "audit")
    max_tokens = l2.get("max_tokens", 1024)
    overlap = l2.get("overlap_tokens", 128)
    prefilter = l2.get("prefilter")
    if not (max_tokens <= 1024) or not (overlap < max_tokens):
        raise _InvalidPolicy("l2 window is inconsistent")
    judge = l2.get("judge")
    for ref, kind in ((prefilter, "classifier"), (judge, "judge")):
        if ref is not None and _own_get(_own_get(doc.get("detectors"), ref), "kind") != kind:
            raise _InvalidPolicy(f"l2 detector reference must name a {kind} detector")
    if prefilter is not None:
        cap = _own_get(_own_get(_own_get(doc.get("detectors"), prefilter), "window"), "max_tokens")
        if isinstance(cap, (int, float)) and not isinstance(cap, bool) and max_tokens > cap:
            raise _InvalidPolicy("l2.max_tokens exceeds prefilter window.max_tokens")
    out_secrets = output.get("secrets", True)
    urls = output.get("urls")
    if not _is_map(urls):
        urls = {"allow_schemes": ["https"], "allow_prefixes": []}
    sev = merged["severity_actions"]
    return ResolvedPolicy(
        policy_id=doc["policy_id"],
        version=doc["version"],
        policy_sha256=sha,
        tenant=key["tenant"],
        type=key["type"],
        composite_of=key["composite"],
        channels=tuple(merged.get("channels", CHANNELS)),
        l0=ResolvedL0Config(enabled=l0.get("enabled", True), lang=l0.get("lang", "ru")),
        normalize=ResolvedNormalizeConfig(
            format_chars=normalize.get("format_chars", True), nfkc=normalize.get("nfkc", True)
        ),
        secrets=_resolve_secrets(merged.get("secrets")),
        l1=ResolvedL1Config(packs=tuple(l1.get("packs", ())), on_hit="escalate"),
        l2=ResolvedL2Config(
            prefilter=prefilter,
            judge=judge,
            judge_coverage=l2.get("judge_coverage", "flagged_windows"),
            threshold=l2.get("threshold", 0.5),
            max_tokens=max_tokens,
            overlap_tokens=overlap,
        ),
        severity_actions=SeverityActions(
            critical=sev["critical"], high=sev["high"], medium=sev["medium"], low=sev["low"]
        ),
        on_detector_error=merged["on_detector_error"],
        channel_error_overrides=MappingProxyType(dict(merged.get("channel_error_overrides", {}))),
        span=ResolvedSpanConfig(
            required=True,
            max_units=span.get("max_units", 2),
            max_retries=span.get("max_retries", 1),
            on_invalid_critical_span=span.get("on_invalid_critical_span", "hold"),
        ),
        output=ResolvedOutputConfig(
            on_hit=output.get("on_hit", "mark"),
            protected=tuple(
                PolicyProtectedFragment(id=f["id"], text=f["text"]) for f in output.get("protected", ())
            ),
            urls=PolicyUrlConfig(
                allow_schemes=tuple(urls["allow_schemes"]), allow_prefixes=tuple(urls["allow_prefixes"])
            ),
            secrets=_resolve_secrets(out_secrets) if _is_map(out_secrets) else out_secrets,
        ),
        audit=ResolvedAuditConfig(enabled=audit.get("enabled", True)),
    )


def _resolve_doc(doc: Mapping[str, Any], sha: str, key: Any) -> ResolvedPolicy:
    tenant_name = getattr(key, "tenant", None)
    type_name = getattr(key, "type", None)
    composite = getattr(key, "composite", None)
    channel = getattr(key, "channel", None)
    tenant = _own_get(doc.get("tenants"), tenant_name)
    type_def = _own_get(_own_get(tenant, "types"), type_name)
    if not _is_map(tenant) or not _is_map(type_def):
        raise _MissingPolicy("tenant/type")
    types = tenant["types"]
    layers: list[Any] = [doc.get("defaults"), tenant, *_inherit_chain(types, type_def, [type_name]), type_def]
    if composite is not None:
        comp_def = _own_get(type_def.get("composites"), composite)
        if not _is_map(comp_def):
            raise _MissingPolicy("composite")
        layers.append(comp_def)
    merged: dict[str, Any] = {}
    for layer in layers:
        _merge_into(merged, layer)
    resolved = _build(
        doc,
        sha,
        {"tenant": tenant_name, "type": type_name, "composite": composite},
        merged,
    )
    if channel is not None and (
        not isinstance(channel, str) or channel not in _CHANNEL_SET or channel not in resolved.channels
    ):
        raise _MissingPolicy("channel")
    return resolved


def _resolve_safely(doc: Mapping[str, Any], sha: str, key: Any) -> PolicyResolution:
    try:
        return PolicyResolutionOk(policy=_resolve_doc(doc, sha, key))
    except _MissingPolicy:
        return PolicyResolutionError(code="policy_missing")
    except Exception:  # noqa: BLE001 - any malformed shape fails closed
        return PolicyResolutionError(code="policy_invalid")


def _check_detectors(doc: Mapping[str, Any]) -> None:
    detectors = doc.get("detectors")
    if not isinstance(detectors, dict):
        return
    for det in detectors.values():
        win = _own_get(det, "window")
        if _is_map(win):
            mx, ov = win.get("max_tokens"), win.get("overlap_tokens")
            if isinstance(mx, int) and isinstance(ov, int) and ov >= mx:
                raise PolicyError("detector window overlap_tokens must be < max_tokens")


def _prepare(raw: Any) -> tuple[dict[str, Any], str]:
    """Parse, validate, normalize, and hash (normalized form) a policy; return plain doc + digest."""
    parsed = _parse_raw(raw)
    problems = schema_problems("policy", parsed)
    if problems:
        raise PolicyError("policy document violates inguard.policy/1: " + "; ".join(problems))
    _check_detectors(parsed)
    _normalize_aliases(parsed)
    try:
        sha = sha256_canonical(parsed)
    except (TypeError, ValueError):
        raise PolicyError("policy document is not canonicalizable") from None
    for tenant_name, tenant in parsed["tenants"].items():
        for type_name, type_def in tenant["types"].items():
            comps_raw = type_def.get("composites")
            comps = list(comps_raw) if isinstance(comps_raw, dict) else []
            for name in comps:
                comp = comps_raw[name]
                if isinstance(comp, dict) and ("inherit" in comp or "composites" in comp):
                    raise PolicyError("composites may not declare inherit or nested composites")
            for composite in [None, *comps]:
                res = _resolve_safely(
                    parsed, sha, PolicyKey(tenant=tenant_name, type=type_name, composite=composite)
                )
                if not res.ok:
                    raise PolicyError(
                        f"policy tenant {tenant_name!r} type {type_name!r} does not resolve ({res.code})"  # type: ignore[union-attr]
                    )
    return parsed, sha


_TRUSTED: dict[int, weakref.ref[PolicyHandle]] = {}


def _register(handle: PolicyHandle) -> None:
    ident = id(handle)
    _TRUSTED[ident] = weakref.ref(handle, lambda _r, i=ident: _TRUSTED.pop(i, None))


def _is_trusted(handle: PolicyHandle) -> bool:
    ref = _TRUSTED.get(id(handle))
    return ref is not None and ref() is handle


def load_policy(raw: str | PolicyDoc) -> PolicyHandle:
    """Load and validate a YAML/JSON policy into an immutable `PolicyHandle`.

    Args:
        raw: YAML/JSON string or policy mapping.

    Returns:
        Frozen `PolicyHandle` whose `policy_doc` has legacy secret aliases normalized and whose
        `policy_sha256` is the digest of the document as supplied.

    Raises:
        PolicyError: With `code == "policy_invalid"` on parse, schema, window, or `inherit` errors.
    """
    doc, sha = _prepare(raw)
    handle = PolicyHandle(policy_doc=_freeze(doc), policy_sha256=sha)
    _register(handle)
    return handle


def resolve_policy(
    policy_doc: PolicyHandle | PolicyDoc | None,
    key: PolicyKey,
) -> PolicyResolution:
    """Resolve `{tenant, type, composite?, channel?}` into an immutable `ResolvedPolicy`.

    Merge precedence is `defaults < tenant < inherit chain < type < composite`. Plain
    (non-handle) mappings are validated and hashed fresh on every call.

    Args:
        policy_doc: Loaded `PolicyHandle` or plain policy mapping.
        key: Target tenant, type, optional composite and channel.

    Returns:
        `PolicyResolutionOk` with a frozen `ResolvedPolicy`, or fail-closed
        `PolicyResolutionError` (`policy_missing` for unknown tenant/type/composite or an
        unlisted channel; `policy_invalid` for a bad policy, missing `inherit` target, or cycle).
    """
    if policy_doc is None:
        return PolicyResolutionError(code="policy_missing")
    try:
        if isinstance(policy_doc, PolicyHandle):
            if _is_trusted(policy_doc):
                return _resolve_safely(policy_doc.policy_doc, policy_doc.policy_sha256, key)
            candidate: Any = policy_doc.policy_doc
        else:
            candidate = policy_doc
        doc, sha = _prepare(candidate)
        return _resolve_safely(doc, sha, key)
    except Exception:  # noqa: BLE001 - fail closed
        return PolicyResolutionError(code="policy_invalid")


__all__ = [
    "PolicyError",
    "load_policy",
    "resolve_policy",
]
