"""Unit and golden corpus tests for `inguard.tool_policy`."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
import json
import math
import os
from pathlib import Path
import threading
from typing import Any

import pytest

from inguard._canonical import sha256_canonical
from inguard.tool_policy import (
    Approval,
    ApprovalResult,
    SessionLabels,
    ToolCall,
    ToolVerdict,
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
