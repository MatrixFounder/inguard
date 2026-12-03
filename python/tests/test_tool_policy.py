"""Unit and golden corpus tests for `inguard.tool_policy`."""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterator, Mapping
import copy
import gc
import json
import math
import os
from pathlib import Path
import sys
import threading
import types
from typing import Any

import pytest

from inguard._canonical import sha256_canonical
from inguard import tool_policy as _tp
from inguard.tool_policy import (
    TOOL_POLICY_CACHE_MAX_ENTRIES,
    Approval,
    ApprovalResult,
    SessionLabels,
    ToolCall,
    ToolVerdict,
    _clear_tool_policy_cache,
    _reset_tool_policy_stats,
    _tool_policy_cache_entries,
    _tool_policy_stats,
    check,
    verify_approval,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
CORPUS: dict[str, Any] = json.loads(
    (REPO_ROOT / "corpus" / "tool_policy.json").read_text(encoding="utf-8")
)


def _resolve_policy(ref: str | None) -> dict[str, Any] | None:
    if ref is None:
        return None
    if ref == "__empty__":
        return {}
    return CORPUS["policies"][ref]


def _decode_nonfinite(value: Any) -> Any:
    if isinstance(value, list):
        return [_decode_nonfinite(v) for v in value]
    if isinstance(value, dict):
        if set(value) == {"$bigint"}:
            return int(value["$bigint"])
        if set(value) == {"$nonfinite"}:
            return {"NaN": math.nan, "Infinity": math.inf, "-Infinity": -math.inf}[value["$nonfinite"]]
        return {k: _decode_nonfinite(v) for k, v in value.items()}
    return value


def test_e2e_tool_policy_corpus() -> None:
    """TC-E2E-01: check and verify_approval match all corpus/tool_policy.json vectors."""
    for vec in CORPUS["check_vectors"]:
        if "python" not in vec.get("runtimes", ["python"]):
            continue
        policy = _resolve_policy(vec["policy_ref"])
        call = ToolCall(tool=vec["call"]["tool"], args=_decode_nonfinite(vec["call"]["args"]))
        labels = (
            None
            if vec["session_labels"] is None
            else SessionLabels(labels=frozenset(vec["session_labels"]))
        )
        res = check(call, policy, labels)
        assert res == ToolVerdict(
            verdict=vec["expected"]["verdict"],
            rule_id=vec["expected"]["rule_id"],
            args_sha256=vec["expected"]["args_sha256"],
        ), vec["id"]
        if vec["expected"]["args_sha256"] is not None:
            assert res.args_sha256 == sha256_canonical(
                {"tool": call.tool, "args": dict(call.args)}
            ), vec["id"]

    for sv in CORPUS["schema_vectors"]:
        rule: dict[str, Any] = {"id": "sv", "match": "sv.run", "verdict": "allow", "labels": ["B"]}
        if sv["slot"] == "args_schema":
            rule["args_schema"] = sv["schema"]
        else:
            rule["deny_if"] = {"args_schema_not": sv["schema"]}
        sv_policy = {"schema": "inguard.tool_policy/1", "on_policy_missing": "deny", "tools": [rule]}
        sv_res = check(ToolCall("sv.run", sv["args"]), sv_policy, SessionLabels(frozenset()))
        if sv["expected"] in ("policy_invalid", "invalid_args"):
            assert (sv_res.verdict, sv_res.rule_id) == ("deny", sv["expected"]), sv["id"]
        else:
            assert (sv_res.verdict, sv_res.rule_id) == (sv["expected"], "sv"), sv["id"]

    for vec in CORPUS["approval_vectors"]:
        if "python" not in vec.get("runtimes", ["python"]):
            continue
        call = ToolCall(tool=vec["call"]["tool"], args=_decode_nonfinite(vec["call"]["args"]))
        approval = Approval(
            args_sha256=vec["approval"]["args_sha256"],
            approver_id=vec["approval"]["approver_id"],
            agent_actor_id=vec["approval"]["agent_actor_id"],
        )
        res = verify_approval(call, approval)
        assert res == ApprovalResult(
            verdict=vec["expected"]["verdict"],
            reason=vec["expected"]["reason"],
        ), vec["id"]


def test_unit_q10_globs_deny_if_and_rule_of_two() -> None:
    """TC-UNIT-01: Q10(g)-adapted policy, deny_if predicates, and glob anchoring (AC-5.2, AC-5.4, AC-5.5)."""
    q10 = CORPUS["policies"]["q10_admin"]

    assert check(ToolCall("adminXtokensXmint", {}), q10).rule_id == "unlisted_tool"
    assert check(ToolCall("admin.tokens.sub.mint", {}), q10).rule_id == "unlisted_tool"
    assert check(ToolCall("admin.llm_configs.a.b.c", {}), q10).rule_id == "deny-llm-configs"
    assert check(ToolCall("admin.llm_configs.", {}), q10).rule_id == "unlisted_tool"

    assert check(ToolCall("admin.conversation_types.patch", {"id": 1, "steps": None}), q10).verdict == "deny"
    assert (
        check(
            ToolCall("admin.conversation_types.patch", {"id": 1, "steps": {"a": "guard_input"}}),
            q10,
        ).verdict
        == "deny"
    )

    custom_policy = {
        "schema": "inguard.tool_policy/1",
        "on_policy_missing": "deny",
        "tools": [
            {
                "id": "r-search",
                "match": "search.run",
                "verdict": "allow",
                "labels": ["B"],
                "deny_if": [
                    {"path": "$.q", "op": "matches", "value": "[Dd][Rr][Oo][Pp][ \t]+[Tt][Aa][Bb][Ll][Ee]"},
                    {"path": "$.flag", "op": "equals", "value": True, "when_missing": "ignore"},
                    {"path": "$.count", "op": "equals", "value": 1, "when_missing": "ignore"},
                    {
                        "args_schema_not": {
                            "type": "object",
                            "required": ["q"],
                            "properties": {"q": {"type": "string", "minLength": 1}},
                        }
                    },
                ],
            }
        ],
    }
    assert check(ToolCall("search.run", {"q": "ok"}), custom_policy).verdict == "allow"
    assert check(ToolCall("search.run", {"q": "DROP TABLE users"}), custom_policy).verdict == "deny"
    assert check(ToolCall("search.run", {"q": ""}), custom_policy).verdict == "deny"
    # Strict type-exact equals: Python True != 1 and 1 != True
    assert check(ToolCall("search.run", {"q": "ok", "flag": 1, "count": True}), custom_policy).verdict == "allow"
    assert check(ToolCall("search.run", {"q": "ok", "flag": True}), custom_policy).verdict == "deny"
    assert check(ToolCall("search.run", {"q": "ok", "count": 1}), custom_policy).verdict == "deny"


def test_unit_invalid_args_proto_paths_unsafe_schemas_and_approvals() -> None:
    """TC-UNIT-02: NaN/Infinity, prototype-pollution paths, strict bool/int, and verify_approval (AC-5.1, AC-5.3, AC-5.6)."""
    policy = CORPUS["policies"]["precedence_and_schema"]

    for bad_val in (math.nan, math.inf, -math.inf):
        assert check(ToolCall("notes.read", {"n": bad_val}), policy) == ToolVerdict(
            verdict="deny", rule_id="invalid_args", args_sha256=None
        )

    cyclic: dict[str, Any] = {}
    cyclic["self"] = cyclic
    assert check(ToolCall("notes.read", cyclic), policy) == ToolVerdict(
        verdict="deny", rule_id="invalid_args", args_sha256=None
    )

    for bad_path in ("$.__proto__.polluted", "$.constructor.name", "$.a.prototype.x"):
        bad_policy = {
            "schema": "inguard.tool_policy/1",
            "on_policy_missing": "deny",
            "tools": [
                {
                    "id": "proto-rule",
                    "match": "notes.read",
                    "verdict": "allow",
                    "deny_if": {"path": bad_path, "op": "equals", "value": "x", "when_missing": "ignore"},
                }
            ],
        }
        res = check(ToolCall("notes.read", {"id": "1"}), bad_policy)
        assert res.verdict == "deny", bad_path
        assert res.rule_id == "policy_invalid", bad_path

    inline_flag_policy = {
        "schema": "inguard.tool_policy/1",
        "on_policy_missing": "deny",
        "tools": [
            {
                "id": "bad-inline-flag",
                "match": "notes.read",
                "verdict": "allow",
                "deny_if": {"path": "$.id", "op": "matches", "value": "(?i)abc"},
            }
        ],
    }
    assert check(ToolCall("notes.read", {"id": "1"}), inline_flag_policy).rule_id == "policy_invalid"

    for bad_schema in (
        {"type": 12345},
        {"$ref": "#/$defs/missing"},
        {"$ref": "https://evil.tld/schema.json"},
        {"type": "object", "properties": {"q": {"type": "string", "pattern": "(a+)+$"}}},
    ):
        bad_schema_policy = {
            "schema": "inguard.tool_policy/1",
            "on_policy_missing": "deny",
            "tools": [
                {
                    "id": "bad-schema",
                    "match": "notes.read",
                    "verdict": "allow",
                    "args_schema": bad_schema,
                }
            ],
        }
        assert check(ToolCall("notes.read", {"id": "1"}), bad_schema_policy).rule_id == "policy_invalid"

    dag: dict[str, Any] = {"v": 1}
    for _ in range(20):
        dag = {"a": dag, "b": dag}
    assert check(ToolCall("notes.read", dag), policy) == ToolVerdict(
        verdict="deny", rule_id="invalid_args", args_sha256=None
    )

    ws_schema_policy = {
        "schema": "inguard.tool_policy/1",
        "on_policy_missing": "deny",
        "tools": [
            {
                "id": "ws-pat",
                "match": "notes.read",
                "verdict": "allow",
                "labels": ["B"],
                "args_schema": {
                    "type": "object",
                    "required": ["s"],
                    "properties": {"s": {"type": "string", "pattern": r"^a\sb$"}},
                },
            }
        ],
    }
    assert check(ToolCall("notes.read", {"s": "a\u1680b"}), ws_schema_policy).verdict == "allow"

    assert verify_approval(
        ToolCall("notes.read", {"n": math.nan}),
        Approval(args_sha256="0" * 64, approver_id="admin", agent_actor_id="agent"),
    ) == ApprovalResult(verdict="deny", reason="args_sha256_mismatch")
    assert verify_approval(
        ToolCall("notes.read", {"id": "n-1"}),
        Approval(
            args_sha256="1958F51EEB4D0279A5983ACF27649DA476630A3828ECC00D7037EED23581EAAC",
            approver_id="admin",
            agent_actor_id="agent",
        ),
    ) == ApprovalResult(verdict="deny", reason="args_sha256_mismatch")


ALLOW_ALL: dict[str, Any] = {
    "schema": "inguard.tool_policy/1",
    "on_policy_missing": "deny",
    "tools": [{"id": "any", "match": "**", "verdict": "allow", "labels": ["B"]}],
}
INVALID_ARGS = ToolVerdict(verdict="deny", rule_id="invalid_args", args_sha256=None)
CLEAN = SessionLabels(frozenset())


def _nested(hops: int) -> dict[str, Any]:
    node: dict[str, Any] = {}
    for _ in range(hops):
        node = {"a": node}
    return node


def test_b2_tool_name_bound_and_glob_dos() -> None:
    """B2: tool name <= 256 code points without line breaks; early exit keeps matching fast."""
    assert check(ToolCall("a" * 256, {}), ALLOW_ALL, CLEAN).verdict == "allow"
    assert check(ToolCall("a" * 257, {}), ALLOW_ALL, CLEAN) == INVALID_ARGS
    assert check(ToolCall("\U0001f600" * 256, {}), ALLOW_ALL, CLEAN).verdict == "allow"
    assert check(ToolCall("\U0001f600" * 257, {}), ALLOW_ALL, CLEAN) == INVALID_ARGS
    assert check(ToolCall("a" * 5_000_000, {}), ALLOW_ALL, CLEAN) == INVALID_ARGS
    for brk in ("\n", "\r", "\u2028", "\u2029", "\u0085"):
        assert check(ToolCall(f"a{brk}b", {}), ALLOW_ALL, CLEAN) == INVALID_ARGS, repr(brk)
    assert check(ToolCall("", {}), ALLOW_ALL, CLEAN).rule_id == "unlisted_tool"
    heavy = {
        **ALLOW_ALL,
        "tools": [
            {"id": f"h{i}", "match": "*a" * 20 + "**b", "verdict": "allow", "labels": ["B"]}
            for i in range(200)
        ],
    }
    assert check(ToolCall("a" * 256, {}), heavy, CLEAN).rule_id == "unlisted_tool"


def test_m4_depth_and_node_boundaries() -> None:
    """M4: args depth 64 ok / 65 invalid; 100_000 nodes ok / 100_001 invalid; policy bounds."""
    assert check(ToolCall("x", _nested(64)), ALLOW_ALL, CLEAN).verdict == "allow"
    assert check(ToolCall("x", _nested(65)), ALLOW_ALL, CLEAN) == INVALID_ARGS
    assert check(ToolCall("x", _nested(20000)), ALLOW_ALL, CLEAN) == INVALID_ARGS
    assert check(ToolCall("x", {"a": [0] * 99_998}), ALLOW_ALL, CLEAN).verdict == "allow"
    assert check(ToolCall("x", {"a": [0] * 99_999}), ALLOW_ALL, CLEAN) == INVALID_ARGS

    def policy_with_nots(k: int) -> dict[str, Any]:
        schema: dict[str, Any] = {}
        for _ in range(k):
            schema = {"not": schema}
        return {
            **ALLOW_ALL,
            "tools": [
                {"id": "deep", "match": "x", "verdict": "allow", "labels": ["B"], "args_schema": schema}
            ],
        }

    assert check(ToolCall("x", {}), policy_with_nots(61), CLEAN).rule_id == "deep"
    assert check(ToolCall("x", {}), policy_with_nots(62), CLEAN).rule_id == "policy_invalid"
    assert check(ToolCall("x", {}), policy_with_nots(70), CLEAN).rule_id == "policy_invalid"
    assert check(ToolCall("x", {}), policy_with_nots(20000), CLEAN).rule_id == "policy_invalid"
    big = {
        **ALLOW_ALL,
        "tools": [{"id": "big", "match": "x", "verdict": "allow", "args_schema": {"enum": [0] * 100_000}}],
    }
    assert check(ToolCall("x", {}), big, CLEAN).rule_id == "policy_invalid"


class _ExplodingMapping(Mapping[str, Any]):
    def __init__(self, fail_on: str) -> None:
        self.fail_on = fail_on
        self.getitem_calls = 0

    def __getitem__(self, key: str) -> Any:
        self.getitem_calls += 1
        if self.fail_on == "getitem":
            raise RuntimeError("boom")
        return "v"

    def __iter__(self) -> Iterator[str]:
        if self.fail_on == "iter":
            raise RuntimeError("boom-iter")
        return iter(["k"])

    def __len__(self) -> int:
        return 1


def test_m6_hostile_args_never_throw_and_snapshot_once() -> None:
    """M6: Mapping failures yield invalid_args; each value is read exactly once."""
    for mode in ("getitem", "iter"):
        assert check(ToolCall("x", _ExplodingMapping(mode)), ALLOW_ALL, CLEAN) == INVALID_ARGS, mode
        assert check(ToolCall("x", {"n": [_ExplodingMapping(mode)]}), ALLOW_ALL, CLEAN) == INVALID_ARGS
        assert verify_approval(
            ToolCall("x", _ExplodingMapping(mode)),
            Approval(args_sha256="0" * 64, approver_id="a", agent_actor_id="b"),
        ) == ApprovalResult(verdict="deny", reason="args_sha256_mismatch")
    for bad in (None, 5, "str", [], ("a",)):
        assert check(ToolCall("x", bad), ALLOW_ALL, CLEAN) == INVALID_ARGS  # type: ignore[arg-type]
    assert check(None, ALLOW_ALL, CLEAN) == INVALID_ARGS  # type: ignore[arg-type]
    assert check(ToolCall(5, {}), ALLOW_ALL, CLEAN) == INVALID_ARGS  # type: ignore[arg-type]
    assert check(ToolCall("x", {1: "a"}), ALLOW_ALL, CLEAN) == INVALID_ARGS  # type: ignore[dict-item]

    counting = _ExplodingMapping("none")
    check(ToolCall("x", counting), ALLOW_ALL, CLEAN)
    assert counting.getitem_calls == 1

    policy_mapping = _ExplodingMapping("getitem")
    assert check(ToolCall("x", {}), policy_mapping, CLEAN).rule_id == "policy_invalid"


def test_m3_session_labels_default_tainted_and_typed_errors() -> None:
    """M3: omitted/None session_labels evaluates as {'A'}; invalid values raise typed errors."""
    policy = {**ALLOW_ALL, "tools": [{"id": "c", "match": "x", "verdict": "allow", "labels": ["C"]}]}
    call = ToolCall("x", {})
    assert check(call, policy).verdict == "approve"
    assert check(call, policy, None).verdict == "approve"
    assert check(call, policy, SessionLabels(frozenset())).verdict == "allow"
    assert check(call, policy, SessionLabels(frozenset({"B"}))).verdict == "allow"
    assert check(call, policy, SessionLabels(frozenset({"A"}))).verdict == "approve"
    with pytest.raises(ValueError):
        check(call, policy, SessionLabels(frozenset({"X"})))  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        check(call, policy, SessionLabels("A"))  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        check(call, policy, SessionLabels(None))  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        check(call, policy, {"labels": ["A"]})  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        check(call, policy, "A")  # type: ignore[arg-type]


def test_m4_verify_approval_unicode_trim() -> None:
    """m4: Unicode White_Space and Cf are trimmed before the empty check."""
    call = ToolCall("x", {"id": 1})
    sha = sha256_canonical({"tool": "x", "args": {"id": 1}})
    for ch in ("\u200b", "\u00a0", "\u3000", "\ufeff", "\u2028", "\u00ad", "\u0085", " \u200b\u00a0\t"):
        assert verify_approval(call, Approval(sha, ch, "agent")) == ApprovalResult(
            "deny", "empty_approver_id"
        ), repr(ch)
        assert verify_approval(call, Approval(sha, "human", ch)) == ApprovalResult(
            "deny", "self_approval_forbidden"
        ), repr(ch)
    assert verify_approval(call, Approval(sha, " human\u200b", "agent")) == ApprovalResult("allow", None)
    assert verify_approval(call, Approval(sha, "Agent", "agent")) == ApprovalResult("allow", None)
    assert verify_approval(call, Approval(sha, "agent", "agent")) == ApprovalResult(
        "deny", "self_approval_forbidden"
    )


def test_b1_portable_regex_for_property_keywords() -> None:
    """B1: additionalProperties/patternProperties/propertyNames use ECMAScript regex semantics."""

    def pol(schema: dict[str, Any]) -> dict[str, Any]:
        return {
            **ALLOW_ALL,
            "tools": [{"id": "p", "match": "x", "verdict": "allow", "labels": ["B"], "args_schema": schema}],
        }

    cases: list[tuple[dict[str, Any], dict[str, Any]]] = [
        ({"type": "object", "patternProperties": {"^a$": {"type": "integer"}}, "additionalProperties": False}, {"a\n": "str"}),
        ({"type": "object", "patternProperties": {"^x.y$": {"type": "integer"}}, "additionalProperties": False}, {"x\ry": 1}),
        ({"type": "object", "patternProperties": {"^a\\sb$": {"type": "integer"}}, "additionalProperties": False}, {"a\x1cb": 1}),
        ({"type": "object", "propertyNames": {"pattern": "^a$"}}, {"a\n": 1}),
    ]
    for schema, args in cases:
        assert check(ToolCall("x", args), pol(schema), CLEAN).verdict == "deny", schema


def test_m5_m8_duplicate_ids_and_cache_thread_safety() -> None:
    """m8: duplicate rule ids are policy_invalid; m5: concurrent cache use never raises."""
    dup = {
        **ALLOW_ALL,
        "tools": [
            {"id": "same", "match": "a", "verdict": "allow", "labels": ["B"]},
            {"id": "same", "match": "b", "verdict": "allow", "labels": ["B"]},
        ],
    }
    assert check(ToolCall("a", {}), dup, CLEAN).rule_id == "policy_invalid"

    errors: list[BaseException] = []

    def worker(offset: int) -> None:
        try:
            for i in range(400):
                policy = {
                    **ALLOW_ALL,
                    "tools": [
                        {
                            "id": "r",
                            "match": "x",
                            "verdict": "allow",
                            "labels": ["B"],
                            "args_schema": {"type": "object", "maxProperties": (offset * 1000 + i) % 700 + 1},
                        }
                    ],
                }
                assert check(ToolCall("x", {}), policy, CLEAN).verdict == "allow"
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []


# --------------------------------------------------------------------------------------
# Round 2: DP early exit, schema cache lock, and seeded differential fuzz (Python vs Node)
# --------------------------------------------------------------------------------------


def test_m3_glob_dp_early_exit_stops_after_dead_row() -> None:
    """m3: a dead DP row stops token iteration (without the early exit all 255 tokens are consumed)."""
    from inguard import tool_policy as tp

    class _CountingTokens(tuple):  # type: ignore[type-arg]
        consumed = 0

        def __iter__(self) -> Iterator[Any]:
            for tok in super().__iter__():
                type(self).consumed += 1
                yield tok

    tokens = _CountingTokens(tp._tokenize_glob("b" + "*a" * 127))
    assert len(tokens) == 255
    assert tp._match_tool_glob("a" * 256, tokens) is False  # type: ignore[arg-type]
    assert _CountingTokens.consumed == 1
    live = _CountingTokens(tp._tokenize_glob("a" * 5 + "**"))
    _CountingTokens.consumed = 0
    assert tp._match_tool_glob("a" * 10, live) is True  # type: ignore[arg-type]
    assert _CountingTokens.consumed == len(live)


def test_m5_schema_cache_access_is_locked() -> None:
    """m5: every cache read and write happens under `_SCHEMA_CACHE_LOCK` (fails if the lock is removed)."""
    from inguard import tool_policy as tp

    acquisitions = 0

    class _CountingLock:
        def __enter__(self) -> None:
            nonlocal acquisitions
            acquisitions += 1
            tp._REAL_LOCK_FOR_TEST.acquire()

        def __exit__(self, *exc: object) -> None:
            tp._REAL_LOCK_FOR_TEST.release()

    original = tp._SCHEMA_CACHE_LOCK
    tp._REAL_LOCK_FOR_TEST = original  # type: ignore[attr-defined]
    tp._SCHEMA_CACHE_LOCK = _CountingLock()  # type: ignore[assignment]
    try:
        schema = {"type": "object", "maxProperties": 977}
        assert tp._compile_user_schema(schema) is not None  # miss: lookup + insert
        assert acquisitions == 2
        assert tp._compile_user_schema(schema) is not None  # hit: lookup + move_to_end
        assert acquisitions == 3
    finally:
        tp._SCHEMA_CACHE_LOCK = original
        del tp._REAL_LOCK_FOR_TEST  # type: ignore[attr-defined]


_FUZZ_RESERVED = ["constructor", "__proto__", "toString", "valueOf", "hasOwnProperty"]
_FUZZ_PLAIN_KEYS = ["a", "b", "ab", "x.y", "x\ry", "a\n", "z", "a b", "a\u001cb", "ba", "0"]
_FUZZ_KEYS = [*_FUZZ_PLAIN_KEYS, *_FUZZ_RESERVED]
_FUZZ_PATTERNS = ["^a", "b$", "^x.y$", "^a\\sb$", "^a$", "a", "^z", "^.$", "\\d"]
_FUZZ_JS_SCRIPT = """
import { pathToFileURL } from 'node:url';
import fs from 'node:fs';
const mod = await import(pathToFileURL(process.argv[1]).href);
const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
const out = [];
for (const c of cases) {
  const rule = { id: 'r', match: 't.x', verdict: 'allow', labels: ['B'] };
  if (c.slot === 'args_schema') rule.args_schema = c.schema; else rule.deny_if = { args_schema_not: c.schema };
  const policy = { schema: 'inguard.tool_policy/1', on_policy_missing: 'deny', tools: [rule] };
  try {
    const r = mod.check({ tool: 't.x', args: c.args }, policy, { labels: [] });
    out.push(`${r.verdict}/${r.ruleId}`);
  } catch (e) { out.push(`THROW ${e.name}`); }
}
process.stdout.write(JSON.stringify(out));
"""


def _fuzz_cases(seed: int, count: int) -> list[dict[str, Any]]:
    import random

    rng = random.Random(seed)

    def pick_keys(n: int) -> list[str]:
        # Mostly plain keys; Object.prototype names appear in ~8% of key slots.
        keys = rng.sample(_FUZZ_PLAIN_KEYS, n)
        return [rng.choice(_FUZZ_RESERVED) if rng.random() < 0.08 else k for k in keys]

    def scalar() -> Any:
        return rng.choice([0, 1, 2, 3, -1, 1.5, True, False, None, "", "a", "ab", "s1", "a\n", "x\ry"])

    def value(depth: int) -> Any:
        r = rng.random()
        if depth <= 0 or r < 0.55:
            return scalar()
        if r < 0.8:
            return [value(depth - 1) for _ in range(rng.randint(0, 3))]
        return {k: value(depth - 1) for k in pick_keys(rng.randint(0, 3))}

    def leaf() -> Any:
        return rng.choice(
            [True, False, {}, {"type": "integer"}, {"type": "string"}, {"type": "number", "minimum": 2},
             {"const": 1}, {"enum": [1, "a", True, None]}, {"type": ["string", "null"]},
             {"type": "boolean"}, {"type": "array"}, {"type": "object"}, {"minLength": 2},
             {"pattern": rng.choice(_FUZZ_PATTERNS)}, {"exclusiveMaximum": 2}, {"maxLength": 1}]
        )

    def schema(depth: int, defs: list[str]) -> Any:
        if depth <= 0 or rng.random() < 0.25:
            return leaf()
        s: dict[str, Any] = {}
        if rng.random() < 0.5:
            s["type"] = rng.choice(["object", "array", "string", "integer", "number", ["object", "array"]])
        if rng.random() < 0.45:
            s["properties"] = {k: schema(depth - 1, defs) for k in pick_keys(rng.randint(1, 3))}
        if rng.random() < 0.35:
            s["patternProperties"] = {p: schema(depth - 1, defs) for p in rng.sample(_FUZZ_PATTERNS, rng.randint(1, 2))}
        if rng.random() < 0.3:
            s["additionalProperties"] = schema(depth - 1, defs)
        if rng.random() < 0.2:
            s["required"] = pick_keys(rng.randint(1, 2))
        if rng.random() < 0.12:
            s["propertyNames"] = rng.choice([{"pattern": rng.choice(_FUZZ_PATTERNS)}, {"maxLength": 2}, {"minLength": 2}])
        if rng.random() < 0.12:
            s[rng.choice(["minProperties", "maxProperties"])] = rng.randint(0, 3)
        if rng.random() < 0.1:
            s["dependentRequired"] = {rng.choice(_FUZZ_KEYS): pick_keys(rng.randint(1, 2))}
        if rng.random() < 0.3:
            s["items"] = schema(depth - 1, defs)
        if rng.random() < 0.2:
            s["prefixItems"] = [schema(depth - 1, defs) for _ in range(rng.randint(1, 2))]
        if rng.random() < 0.15:
            s[rng.choice(["minItems", "maxItems"])] = rng.randint(0, 3)
        if rng.random() < 0.1:
            s["uniqueItems"] = rng.choice([True, False])
        if rng.random() < 0.08:
            s[rng.choice(["minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum"])] = rng.choice([0, 1, 2, 1.5])
        if rng.random() < 0.08:
            s[rng.choice(["const", "enum"])] = rng.choice([1, "a", [1], {"a": 1}]) if rng.random() < 0.5 else [1, "a", None]
        for kw in ("allOf", "anyOf", "oneOf"):
            if rng.random() < 0.2:
                s[kw] = [schema(depth - 1, defs) for _ in range(rng.randint(1, 3))]
        if rng.random() < 0.15:
            s["not"] = schema(depth - 1, defs)
        if rng.random() < 0.18:
            s["if"] = schema(depth - 1, defs)
            if rng.random() < 0.8:
                s["then"] = schema(depth - 1, defs)
            if rng.random() < 0.5:
                s["else"] = schema(depth - 1, defs)
        if defs and rng.random() < 0.15:
            s["$ref"] = "#/$defs/" + rng.choice(defs)
        return s

    cases: list[dict[str, Any]] = []
    for i in range(count):
        defs = ["d0"] if rng.random() < 0.25 else []
        body = schema(rng.randint(1, 4), defs) if rng.random() < 0.9 else {}
        root: dict[str, Any] = {"type": "object", **(body if isinstance(body, dict) else {})}
        if defs:
            root["$defs"] = {"d0": schema(2, [])}
        if rng.random() < 0.3:
            root["type"] = "object"
        slot = "args_schema" if i % 2 == 0 else "args_schema_not"
        for _ in range(3):
            args = {k: value(2) for k in pick_keys(rng.randint(0, 4))}
            cases.append({"slot": slot, "schema": root, "args": args})
    return cases


def _python_verdicts(cases: list[dict[str, Any]]) -> list[str]:
    out: list[str] = []
    for c in cases:
        rule: dict[str, Any] = {"id": "r", "match": "t.x", "verdict": "allow", "labels": ["B"]}
        if c["slot"] == "args_schema":
            rule["args_schema"] = c["schema"]
        else:
            rule["deny_if"] = {"args_schema_not": c["schema"]}
        policy = {"schema": "inguard.tool_policy/1", "on_policy_missing": "deny", "tools": [rule]}
        try:
            res = check(ToolCall("t.x", c["args"]), policy, SessionLabels(frozenset()))
            out.append(f"{res.verdict}/{res.rule_id}")
        except Exception as exc:  # noqa: BLE001
            out.append(f"THROW {type(exc).__name__}")
    return out


def test_differential_fuzz_schema_verdicts_match_node_runtime() -> None:
    """R2-B1: seeded generated schemas (2000 x 3 args) give identical verdicts in Python and Node."""
    import shutil
    import subprocess

    node = shutil.which("node")
    dist = REPO_ROOT / "dist" / "esm" / "tool_policy" / "index.js"
    if node is None or not dist.exists():
        reason = "differential fuzz needs `node` on PATH and a built dist/ (run `npm run build`)"
        if os.environ.get("CI"):
            pytest.fail(reason)
        pytest.skip(reason)

    cases = _fuzz_cases(seed=20240607, count=2000)
    assert len(cases) == 6000
    py = _python_verdicts(cases)
    proc = subprocess.run(
        [node, "--input-type=module", "-e", _FUZZ_JS_SCRIPT, str(dist)],
        input=json.dumps(cases),
        capture_output=True,
        text=True,
        cwd=REPO_ROOT,
        timeout=300,
        check=True,
    )
    js = json.loads(proc.stdout)
    assert len(js) == len(py)
    diffs = [(i, py[i], js[i], cases[i]) for i in range(len(py)) if py[i] != js[i]]
    assert not diffs, f"{len(diffs)} divergent verdicts; first: {diffs[:3]}"

    counts: dict[str, int] = {}
    for v in py:
        counts[v] = counts.get(v, 0) + 1
    assert not any(k.startswith("THROW") for k in counts), counts
    # Non-vacuity: the generator must exercise real allow/deny decisions, not just policy_invalid.
    assert counts.get("allow/r", 0) > 500, counts
    assert counts.get("deny/r", 0) > 500, counts


# --------------------------------------------------------------------------------------
# Task 002-31 (rule C-14, AD-8): digest-keyed compiled-policy cache. Counted work only: the
# compile counter, never wall-clock.
# --------------------------------------------------------------------------------------


@pytest.fixture
def fresh_cache() -> Iterator[None]:
    _clear_tool_policy_cache()
    _reset_tool_policy_stats()
    yield
    _clear_tool_policy_cache()


def _compiles() -> int:
    return _tool_policy_stats()["compile_count"]


def _cache_policy(rule_id: str, verdict: str = "allow") -> dict[str, Any]:
    return {
        "schema": "inguard.tool_policy/1",
        "on_policy_missing": "deny",
        "tools": [{"id": rule_id, "match": "x", "verdict": verdict, "labels": ["B"]}],
    }


CALL_X = ToolCall("x", {})


def test_002_31_unit_01_hundred_calls_compile_once(fresh_cache: None) -> None:
    policy = _cache_policy("r")
    for _ in range(100):
        assert check(CALL_X, policy, CLEAN).verdict == "allow"
    assert _compiles() == 1
    assert len(_tool_policy_cache_entries()) == 1


def test_002_31_unit_02_mutation_recompiles_equal_content_hits(fresh_cache: None) -> None:
    policy = _cache_policy("r", "allow")
    assert check(CALL_X, policy, CLEAN).verdict == "allow"
    assert _compiles() == 1
    policy["tools"][0]["verdict"] = "deny"
    assert check(CALL_X, policy, CLEAN).verdict == "deny"
    assert _compiles() == 2
    # A fresh object equal to the old content: a hit on the old entry, verdict of the old content.
    assert check(CALL_X, _cache_policy("r", "allow"), CLEAN).verdict == "allow"
    assert _compiles() == 2
    # Mutating after a call never changes the verdict of an earlier-cached content.
    again = _cache_policy("r", "allow")
    check(CALL_X, again, CLEAN)
    again["tools"][0]["id"] = "changed"
    assert check(CALL_X, _cache_policy("r", "allow"), CLEAN).rule_id == "r"
    # The same object with alternating content is never served a stale entry.
    for v in ("deny", "allow", "deny"):
        policy["tools"][0]["verdict"] = v
        assert check(CALL_X, policy, CLEAN).verdict == v
    assert _compiles() == 2


def test_002_31_unit_03_sixty_five_policies_evict_first_lru_order(fresh_cache: None) -> None:
    assert TOOL_POLICY_CACHE_MAX_ENTRIES == 64
    for i in range(65):
        check(CALL_X, _cache_policy(f"r{i}"), CLEAN)
    assert _compiles() == 65
    assert len(_tool_policy_cache_entries()) == 64
    check(CALL_X, _cache_policy("r0"), CLEAN)
    assert _compiles() == 66  # the first was evicted; re-inserting it evicts r1
    check(CALL_X, _cache_policy("r2"), CLEAN)
    assert _compiles() == 66  # hit: r2 becomes the most recently used
    check(CALL_X, _cache_policy("r-new"), CLEAN)  # evicts r3, the oldest now, not r2
    assert _compiles() == 67
    check(CALL_X, _cache_policy("r2"), CLEAN)
    assert _compiles() == 67  # LRU, not FIFO (FIFO would have evicted r2 here)
    check(CALL_X, _cache_policy("r3"), CLEAN)
    assert _compiles() == 68  # r3 was evicted
    check(CALL_X, _cache_policy("r1"), CLEAN)
    assert _compiles() == 69  # r1 was evicted by the r0 re-insert
    for i in range(300):
        check(CALL_X, _cache_policy(f"bulk{i}"), CLEAN)
    assert len(_tool_policy_cache_entries()) == 64


class _FailingMapping(Mapping[str, Any]):
    def __init__(self, inner: dict[str, Any], fail: str) -> None:
        self._inner = inner
        self._fail = fail

    def __getitem__(self, key: str) -> Any:
        if self._fail == "getitem":
            raise RuntimeError("boom")
        return self._inner[key]

    def __iter__(self) -> Iterator[str]:
        if self._fail == "iter":
            raise RuntimeError("boom")
        return iter(self._inner)

    def __len__(self) -> int:
        return len(self._inner)


def test_002_31_unit_04_failing_mapping_denies_nothing_cached(fresh_cache: None) -> None:
    nested = _cache_policy("r")
    nested["tools"][0] = _FailingMapping(nested["tools"][0], "iter")
    nan_policy = _cache_policy("r")
    nan_policy["tools"][0]["labels"] = [math.nan]
    cyclic = _cache_policy("r")
    cyclic["self"] = cyclic
    non_str_key = _cache_policy("r")
    non_str_key[1] = "x"  # type: ignore[index]
    for name, bad in (
        ("iter", _FailingMapping(_cache_policy("r"), "iter")),
        ("getitem", _FailingMapping(_cache_policy("r"), "getitem")),
        ("nested", nested),
        ("nan", nan_policy),
        ("cycle", cyclic),
        ("key", non_str_key),
    ):
        verdict = check(CALL_X, bad, CLEAN)  # never raises
        assert (verdict.verdict, verdict.rule_id) == ("deny", "policy_invalid"), name
        assert _compiles() == 0, name
        assert _tool_policy_cache_entries() == [], name


def test_002_31_failed_compile_is_not_cached(fresh_cache: None) -> None:
    bad = _cache_policy("r")
    bad["tools"][0]["deny_if"] = {"path": "$.a", "op": "matches", "value": "(a+)+$"}
    for i in range(1, 4):
        assert check(CALL_X, bad, CLEAN).rule_id == "policy_invalid"
        assert _compiles() == i
        assert _tool_policy_cache_entries() == []


class _ChangingMapping(Mapping[str, Any]):
    """Returns a different `id` on every read of the key `id`."""

    def __init__(self) -> None:
        self.reads = 0

    def __getitem__(self, key: str) -> Any:
        if key == "id":
            self.reads += 1
            return f"r{self.reads}"
        return {"match": "x", "verdict": "allow", "labels": ["B"]}[key]

    def __iter__(self) -> Iterator[str]:
        return iter(("id", "match", "verdict", "labels"))

    def __len__(self) -> int:
        return 4


def test_002_31_changing_value_is_read_once_per_call(fresh_cache: None) -> None:
    rule = _ChangingMapping()
    policy = _cache_policy("ignored")
    policy["tools"] = [rule]
    assert check(CALL_X, policy, CLEAN).rule_id == "r1"
    assert rule.reads == 1
    assert check(CALL_X, policy, CLEAN).rule_id == "r2"
    assert rule.reads == 2
    assert _compiles() == 2
    assert check(CALL_X, _cache_policy("r1"), CLEAN).rule_id == "r1"
    assert _compiles() == 2


def _reachable(root: Any) -> list[Any]:
    """Objects reachable from `root` through `gc.get_referents`, without code, types or modules."""
    skip = (type, types.ModuleType, types.FunctionType, types.BuiltinFunctionType, types.CodeType, types.FrameType)
    seen: dict[int, Any] = {}
    stack = [root]
    while stack:
        node = stack.pop()
        if id(node) in seen or isinstance(node, skip):
            continue
        seen[id(node)] = node
        stack.extend(gc.get_referents(node))
    return list(seen.values())


def test_002_31_entry_retains_no_args_and_no_caller_object(fresh_cache: None) -> None:
    policy = _cache_policy("r")
    policy["tools"][0]["args_schema"] = {"type": "object", "properties": {"q": {"type": "string"}}}
    policy["tools"][0]["deny_if"] = [{"path": "$.q", "op": "equals", "value": "POLICY-MARKER-31"}]
    caller_ids = {id(o) for o in _reachable(policy) if isinstance(o, (dict, list))}
    args = {"q": "ARGS-MARKER-31 document text", "nested": {"deep": ["ARGS-MARKER-31"]}}
    arg_ids = {id(o) for o in _reachable(args) if isinstance(o, (dict, list))}
    assert check(ToolCall("x", args), policy, CLEAN).verdict == "allow"
    ((_, entry),) = _tool_policy_cache_entries()
    assert set(vars(entry)) == {"rule_of_two", "rules"}
    graph = _reachable(entry)
    assert not [o for o in graph if id(o) in caller_ids], "entry references the caller's policy"
    assert not [o for o in graph if id(o) in arg_ids], "entry references the caller's args"
    strings = [o for o in graph if isinstance(o, str)]
    assert any("POLICY-MARKER-31" in s for s in strings), "walk is not vacuous"
    assert not any("ARGS-MARKER-31" in s for s in strings), "entry holds args text"
    policy["tools"][0]["deny_if"][0]["value"] = "changed"
    fresh = _cache_policy("r")
    fresh["tools"][0]["args_schema"] = {"type": "object", "properties": {"q": {"type": "string"}}}
    fresh["tools"][0]["deny_if"] = [{"path": "$.q", "op": "equals", "value": "POLICY-MARKER-31"}]
    assert check(ToolCall("x", {"q": "POLICY-MARKER-31"}), fresh, CLEAN).verdict == "deny"


def test_002_31_warm_and_cold_verdicts_equal_over_the_corpus(fresh_cache: None) -> None:
    vectors = [v for v in CORPUS["check_vectors"] if "python" in v.get("runtimes", ["python"])]

    def run(vec: dict[str, Any]) -> ToolVerdict:
        labels = vec["session_labels"]
        call = ToolCall(vec["call"]["tool"], _decode_nonfinite(vec["call"]["args"]))
        sl = None if labels is None else SessionLabels(frozenset(labels))
        return check(call, _resolve_policy(vec["policy_ref"]), sl)

    cold = []
    for vec in vectors:
        _clear_tool_policy_cache()
        cold.append(run(vec))
    _clear_tool_policy_cache()
    assert [run(v) for v in vectors] == cold
    assert [run(v) for v in vectors] == cold


class _AssertHeldLock:
    """Lock wrapper that records whether it is held, and counts acquisitions."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.held = False
        self.acquisitions = 0

    def __enter__(self) -> None:
        self._lock.acquire()
        self.held = True
        self.acquisitions += 1

    def __exit__(self, *exc: object) -> None:
        self.held = False
        self._lock.release()


class _GuardedDict(OrderedDict[str, Any]):
    """OrderedDict that fails any access made while the cache lock is not held."""

    guard: _AssertHeldLock

    def _check(self) -> None:
        assert self.guard.held, "cache touched without the lock"

    def get(self, key: str, default: Any = None) -> Any:
        self._check()
        return super().get(key, default)

    def __setitem__(self, key: str, value: Any) -> None:
        self._check()
        super().__setitem__(key, value)

    def move_to_end(self, key: str, last: bool = True) -> None:
        self._check()
        super().move_to_end(key, last)

    def popitem(self, last: bool = True) -> tuple[str, Any]:
        self._check()
        return super().popitem(last)

    def __len__(self) -> int:
        if self.guard is not None:
            self._check()
        return super().__len__()

    def items(self) -> Any:  # type: ignore[override]
        self._check()
        return super().items()

    def clear(self) -> None:
        self._check()
        super().clear()


def test_002_31_every_cache_access_holds_the_lock(fresh_cache: None, monkeypatch: pytest.MonkeyPatch) -> None:
    lock = _AssertHeldLock()
    guarded = _GuardedDict()
    guarded.guard = lock
    monkeypatch.setattr(_tp, "_POLICY_CACHE_LOCK", lock)
    monkeypatch.setattr(_tp, "_POLICY_CACHE", guarded)
    n = TOOL_POLICY_CACHE_MAX_ENTRIES + 5
    # `check` swallows a failure inside the cache (fail closed), so the verdict is asserted too.
    for i in range(n):  # misses: one get and one put each, plus evictions
        assert check(CALL_X, _cache_policy(f"g{i}"), CLEAN).rule_id == f"g{i}"
    assert lock.acquisitions == 2 * n
    for i in range(n):  # cycling over n > bound entries: every call misses again, with a get and a put
        assert check(CALL_X, _cache_policy(f"g{i}"), CLEAN).rule_id == f"g{i}"
    assert lock.acquisitions == 4 * n
    _tool_policy_cache_entries()
    assert not lock.held


def test_002_31_concurrent_checks_bounded_consistent_duplicates_harmless(fresh_cache: None) -> None:
    """Threads hammer a few shared policy contents plus unique ones.

    A duplicate compile (two threads missing on one digest at once) is allowed and harmless: it is
    bounded by the thread count per digest, the first stored entry wins, and every verdict equals
    the single-threaded one. No corruption, size never above the bound.
    """
    n_threads = 8
    shared = [_cache_policy(f"s{i}", "deny" if i % 2 else "allow") for i in range(6)]
    expected = {f"s{i}": ("deny" if i % 2 else "allow") for i in range(6)}
    errors: list[BaseException] = []
    barrier = threading.Barrier(n_threads)
    old_interval = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)

    def worker(n: int) -> None:
        try:
            barrier.wait()
            for rnd in range(60):
                for i, pol in enumerate(shared):
                    v = check(CALL_X, {**pol, "tools": [dict(t) for t in pol["tools"]]}, CLEAN)
                    assert (v.rule_id, v.verdict) == (f"s{i}", expected[f"s{i}"])
                v = check(CALL_X, _cache_policy(f"u{n}-{rnd}"), CLEAN)
                assert v.rule_id == f"u{n}-{rnd}"
                assert len(_tool_policy_cache_entries()) <= TOOL_POLICY_CACHE_MAX_ENTRIES
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(n_threads)]
    try:
        for t in threads:
            t.start()
        for t in threads:
            t.join()
    finally:
        sys.setswitchinterval(old_interval)
    assert errors == []
    entries = _tool_policy_cache_entries()
    assert len(entries) <= TOOL_POLICY_CACHE_MAX_ENTRIES
    assert len({d for d, _ in entries}) == len(entries)
    unique_calls = n_threads * 60
    assert _compiles() <= unique_calls + len(shared) * n_threads  # duplicates bounded per digest
    # Single-threaded results after the storm still equal the expected ones.
    for i, pol in enumerate(shared):
        assert check(CALL_X, pol, CLEAN).verdict == expected[f"s{i}"]


def test_002_31_lone_surrogates_keep_head_verdicts_and_compile_uncached(fresh_cache: None) -> None:
    """The schema accepts lone surrogates in `deny_fields` items and `deny_if` values; JCS rejects them."""
    shapes: list[dict[str, Any]] = [
        {"deny_fields": ["\ud800"]},
        {"deny_if": {"path": "$.a", "op": "equals", "value": "\udc00", "when_missing": "ignore"}},
        {"deny_if": {"path": "$.a", "op": "missing_item", "value": "\ud83d", "when_missing": "ignore"}},
    ]
    for extra in shapes:
        _clear_tool_policy_cache()
        _reset_tool_policy_stats()
        policy = _cache_policy("r")
        policy["tools"][0].update(extra)
        for i in range(1, 4):
            v = check(CALL_X, policy, CLEAN)
            assert (v.verdict, v.rule_id) == ("allow", "r"), extra
            assert _compiles() == i, extra  # compiled on every call
            assert _tool_policy_cache_entries() == [], extra  # and never cached


def test_002_31_key_covers_rule_of_two_and_schema(fresh_cache: None) -> None:
    """A key over `tools` only would serve one policy's verdict to the other (fail-open)."""
    tools = [{"id": "c", "match": "x", "verdict": "approve", "labels": ["C"]}]
    off = {"schema": "inguard.tool_policy/1", "on_policy_missing": "deny", "tools": tools,
           "rule_of_two": {"enabled": False, "downgrade_action": "approve"}}
    on = {"schema": "inguard.tool_policy/1", "on_policy_missing": "deny", "tools": tools,
          "rule_of_two": {"enabled": True, "downgrade_action": "deny"}}
    tainted = SessionLabels(frozenset({"A"}))
    for order in ((off, on), (on, off)):
        _clear_tool_policy_cache()
        _reset_tool_policy_stats()
        got = [check(CALL_X, p, tainted).verdict for p in order]
        assert got == ["approve" if p is off else "deny" for p in order]
        assert _compiles() == 2
    good = _cache_policy("r")
    bogus = {**_cache_policy("r"), "schema": "bogus/9"}
    for order in ((good, bogus), (bogus, good)):
        _clear_tool_policy_cache()
        _reset_tool_policy_stats()
        got = [check(CALL_X, p, CLEAN).rule_id for p in order]
        assert got == ["r" if p is good else "policy_invalid" for p in order]
        assert _compiles() == 2  # the valid policy compiles once; the invalid one compiles and is never stored


def test_002_31_key_is_canonical_key_order_does_not_matter(fresh_cache: None) -> None:
    a = {"schema": "inguard.tool_policy/1", "on_policy_missing": "deny",
         "tools": [{"id": "r", "match": "x", "verdict": "allow", "labels": ["B"]}]}
    b = {"tools": [{"labels": ["B"], "verdict": "allow", "match": "x", "id": "r"}],
         "on_policy_missing": "deny", "schema": "inguard.tool_policy/1"}
    assert check(CALL_X, a, CLEAN).verdict == "allow"
    assert check(CALL_X, b, CLEAN).verdict == "allow"
    assert _compiles() == 1
    assert len(_tool_policy_cache_entries()) == 1


class _Str(str):
    """`str` subclass whose hash and equality differ from its content."""

    def __hash__(self) -> int:
        return hash("ls")

    def __eq__(self, other: object) -> bool:
        return str.__eq__(self, other) or other == "ls"


class _Int(int):
    pass


class _Float(float):
    pass


def test_002_31_snapshot_copies_scalars_and_keys_to_exact_types(fresh_cache: None) -> None:
    policy = {
        _Str("schema"): _Str("inguard.tool_policy/1"),
        "on_policy_missing": "deny",
        "tools": [{"id": _Str("rm"), "match": _Str("x"), "verdict": "allow", "labels": ["B"],
                   "args_schema": {"type": "object", "maxProperties": _Int(5), "minProperties": _Float(0.0)}}],
    }
    v = check(CALL_X, policy, CLEAN)
    assert v.verdict == "allow" and type(v.rule_id) is str and v.rule_id == "rm"  # not caller A's object
    ((_, entry),) = _tool_policy_cache_entries()
    bad = (_Str, _Int, _Float)
    assert not [o for o in _reachable(entry) if type(o) in bad], "cache entry holds a caller scalar"
    # No cross-caller poisoning: a plain equal policy is a hit and yields exact types and its own verdict.
    plain = {"schema": "inguard.tool_policy/1", "on_policy_missing": "deny",
             "tools": [{"id": "rm", "match": "x", "verdict": "allow", "labels": ["B"],
                        "args_schema": {"type": "object", "maxProperties": 5, "minProperties": 0.0}}]}
    v2 = check(CALL_X, plain, CLEAN)
    assert (v2.rule_id, type(v2.rule_id)) == ("rm", str)
    assert _compiles() == 1
    # The liar hashes as "ls" but is "rm": its snapshot content decides, not its hash.
    other = _cache_policy("ls")
    assert check(CALL_X, other, CLEAN).rule_id == "ls"


def test_002_31_caller_str_subclass_never_enters_the_cache(fresh_cache: None) -> None:
    """The exact-type copy releases a caller `str` subclass at once; its finalizer may call `check`."""
    finalized: list[str] = []
    errors: list[BaseException] = []

    class Finalized(str):
        def __del__(self) -> None:
            finalized.append("x")
            try:
                check(CALL_X, _cache_policy("from-del"), CLEAN)
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

    def run() -> None:
        try:
            pol = _cache_policy("victim")
            pol["tools"][0]["id"] = Finalized("victim")
            assert check(CALL_X, pol, CLEAN).rule_id == "victim"
            del pol
            assert finalized == ["x"], "a caller str subclass reached the cache"
            for i in range(TOOL_POLICY_CACHE_MAX_ENTRIES + 2):
                check(CALL_X, _cache_policy(f"e{i}"), CLEAN)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(timeout=20)
    if t.is_alive():  # free the main thread (fixture teardown) from the lock the stuck thread holds
        _tp._POLICY_CACHE_LOCK = threading.Lock()  # only reached when the test already fails
    assert not t.is_alive(), "deadlock: a finalizer ran under the cache lock"
    assert errors == []
    assert len(_tool_policy_cache_entries()) <= TOOL_POLICY_CACHE_MAX_ENTRIES


def test_002_31_evicted_and_cleared_entries_are_dropped_outside_the_lock(
    fresh_cache: None,
) -> None:
    """A finalizer that runs when an entry is released may call `check` (it takes the lock)."""
    released: list[int] = []
    errors: list[BaseException] = []

    class Fake:
        def __del__(self) -> None:
            released.append(1)
            try:
                check(CALL_X, _cache_policy("from-del"), CLEAN)
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)

    def run() -> None:
        try:
            for i in range(TOOL_POLICY_CACHE_MAX_ENTRIES + 3):  # three real evictions
                _tp._cache_put(f"fake{i}", Fake())  # type: ignore[arg-type]
            _clear_tool_policy_cache()  # the rest are dropped by the clear
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(timeout=20)
    if t.is_alive():
        _tp._POLICY_CACHE_LOCK = threading.Lock()  # only reached when the test already fails
    assert not t.is_alive(), "deadlock: an entry was released while the cache lock was held"
    assert errors == []
    assert len(released) >= TOOL_POLICY_CACHE_MAX_ENTRIES + 3


def test_002_31_every_single_field_change_is_a_new_key(fresh_cache: None) -> None:
    """Any key over part of the policy fails: each one-field change must miss, compile, and equal a cold run."""
    base: dict[str, Any] = {
        "schema": "inguard.tool_policy/1",
        "on_policy_missing": "deny",
        "rule_of_two": {"enabled": True, "downgrade_action": "approve"},
        "tools": [{
            "id": "r", "match": "x", "verdict": "allow", "labels": ["B"], "deny_fields": ["f"],
            "args_schema": {"type": "object"},
            "deny_if": [{"path": "$.a", "op": "equals", "value": 1, "when_missing": "ignore"},
                        {"args_schema_not": {"type": "object"}}],
        }],
    }
    variants: list[tuple[str, Any]] = [
        ("schema", "bogus/9"), ("on_policy_missing", "allow"), ("extra_top", 1),
        ("rule_of_two.enabled", False), ("rule_of_two.downgrade_action", "deny"),
        ("tools.0.id", "r2"), ("tools.0.match", "y"), ("tools.0.verdict", "deny"),
        ("tools.0.labels", ["C"]), ("tools.0.deny_fields", ["g"]),
        ("tools.0.args_schema", {"type": "object", "required": ["a"]}),
        ("tools.0.deny_if.0.path", "$.b"), ("tools.0.deny_if.0.op", "missing_item"),
        ("tools.0.deny_if.0.value", 2), ("tools.0.deny_if.0.when_missing", "deny"),
        ("tools.0.deny_if.1.args_schema_not", {"type": "object", "required": ["a"]}),
        ("tools.0.extra_rule", 1),
    ]
    _clear_tool_policy_cache()
    _reset_tool_policy_stats()
    assert check(CALL_X, base, CLEAN).rule_id == "r"  # the base policy is valid and gets cached
    assert len(_tool_policy_cache_entries()) == 1
    for path, value in variants:
        variant = copy.deepcopy(base)
        *parents, leaf = path.split(".")
        node: Any = variant
        for p in parents:
            node = node[int(p)] if p.isdigit() else node[p]
        node[int(leaf) if leaf.isdigit() else leaf] = value
        check(CALL_X, base, CLEAN)  # base cached
        before = _compiles()
        warm = check(CALL_X, variant, CLEAN)
        assert _compiles() == before + 1, f"{path}: served from the base entry"
        _clear_tool_policy_cache()
        assert check(CALL_X, variant, CLEAN) == warm, path


class _IdKey(str):
    def __hash__(self) -> int:
        return id(self)

    def __eq__(self, other: object) -> bool:
        return self is other


def test_002_31_content_equal_keys_are_rejected_not_merged(fresh_cache: None) -> None:
    rule = {_IdKey("id"): "r1", _IdKey("id"): "r2", "match": "x", "verdict": "allow", "labels": ["B"]}
    v = check(CALL_X, {**_cache_policy("r"), "tools": [rule]}, CLEAN)
    assert (v.verdict, v.rule_id) == ("deny", "policy_invalid")
    assert check(ToolCall("x", {_IdKey("a"): 1, _IdKey("a"): 2}), _cache_policy("r"), CLEAN).rule_id == "invalid_args"
