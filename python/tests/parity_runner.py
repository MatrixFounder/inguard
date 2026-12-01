#!/usr/bin/env python
"""Python half of the cross-runtime parity harness (task 001-24).

NOT a pytest module (no `test_` prefix): `scripts/run-parity.mjs` spawns it next to
`ts/test/parity-runner.mjs` with `PYTHONPATH=python`. It evaluates every vector of the fourteen corpus
JSON files plus `corpus/smoke_dataset.jsonl` and prints ONE JSON document on stdout:

    {"runtime": "python", "results": {<corpus>: <canonical-JSON string>}, "skipped": {...},
     "telemetry_ms": {...}}

Every `results[<corpus>]` is `canonical_json` (RFC 8785, sorted keys) of
`{<vector id>: <snake_case wire result>}`; ids and shapes are identical to the TS runner. The
evaluation paths mirror python/tests/test_*.py (sentinels, fixed nonces/rng, counter clock,
offline eval-kit runner); the run_guard harness (counter clock, stub prefilter, recorded judge
transport) is imported from `test_run_guard` instead of being copied. Vectors restricted through
`runtimes` to the other runtime are skipped and listed under `skipped`.

    Normalizations applied by BOTH runners before comparison (everything else is compared exactly,
    including float values and key order of canonical JSON):
    1. Optional Finding keys `window_idx`/`score`/`span`/`as_said` are dropped when null (TS omits
    them on L1/output findings where Python emits null). Applied to rules/output findings only;
    run_guard Decision/AuditRecord[] are compared verbatim (golden sha256 + full value).
    2. A vector that throws becomes `{"$error": <e.code if a string else "error">}`: codes (e.g.
    FenceError, OutputOptionsError, CanonicalError) are compared exactly; only code-less
    exceptions (RangeError vs ValueError, TypeError) collapse to "error".
    3. rules `yaml_scalar_traps` -> `{"rejected": true|false}` (error classes differ per runtime).
    4. rules `lint_redos_probe_rules`: a reason matching the corpus `expected_reason` prefix
    pattern (trailing `*`) is replaced by the pattern itself (the suffix is timing-dependent).
    5. smoke_dataset case decisions drop null-valued keys (TS decisions omit what Python nulls).
    6. Vectors restricted via `runtimes` to the other runtime are skipped and listed in `skipped`.
    7. detector_urls / detector_options (Task 002-03): a thrown contract error (TS `TypeError`,
    Python `ValueError`) becomes the verdict `rejected`; any other error class falls through to
    `{"$error": ...}` so it shows as a diff. JSON `null` for the opt-in is "option absent".
    8. yaml_directives (Task 002-06): per vector `{"gate": <bool>, "loader": {...}}`: `gate` from
    `has_yaml_directive`; `loader` is `{rejected}` for a rule pack (`ValueError`) and
    `{rejected, code}` for a policy (`PolicyError`, code `policy_invalid`) (Task 002-18).
    9. redos (Task 002-07): per vector `{"safe": <bool>}` from `check_regex_safety(...).ok`.

Entries named `generated:*` are runner-local extras (not corpus items).
"""

from __future__ import annotations

import asyncio
import dataclasses
import hashlib
import json
import math
from pathlib import Path
import sys
import time
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))  # `_resolved_policy`, `test_run_guard`

from _resolved_policy import make_resolved_output, make_resolved_policy  # noqa: E402

from inguard._canonical import canonical_json, sha256_canonical, sha256_utf8  # noqa: E402
from inguard._types import ExtraSecretPattern, Finding  # noqa: E402
from inguard.core import (  # noqa: E402
    DecideOptions,
    PolicyError,
    PolicyKey,
    decide,
    load_policy,
    resolve_policy,
)
from inguard.eval_kit import (  # noqa: E402
    build_baseline,
    create_offline_runner,
    evaluate_corpus,
    load_baseline,
    load_corpus,
)
from inguard.fence import FenceOptions, fence  # noqa: E402
from inguard.normalize import NormalizeOptions, map_norm_span_to_raw, match_view, normalize  # noqa: E402
from inguard.output import (  # noqa: E402
    CheckOutputOptions,
    ProtectedFragment,
    UrlPolicy,
    check_output,
    decide_output,
    sanitize_markdown_text,
)
from inguard.rules import (  # noqa: E402
    CompiledRule,
    LintOptions,
    RulePack,
    lint_rule_pack,
    load_rule_pack,
    scan_rules,
)
from inguard.secrets import SecretOptions, encode_variants, redact_secrets  # noqa: E402
from inguard.span import VerifySpanOptions, verify_span  # noqa: E402
from inguard.tool_policy import Approval, SessionLabels, ToolCall, check, verify_approval  # noqa: E402
from inguard._schemas import SCHEMA_NAMES, get_schema, validate_schema  # noqa: E402
from inguard._loopback import is_loopback_bind_host  # noqa: E402
from inguard._yaml_gate import has_yaml_directive  # noqa: E402
from inguard._redos import check_regex_safety  # noqa: E402
from inguard._types import Doc, Unit, Window  # noqa: E402
from inguard.detectors import HttpDetector, LlmJudge, SidecarTokenizer  # noqa: E402

RUNTIME = "python"
GENERATED_CLOCK_VECTOR = "all_windows_escalates_xe2379838"
GENERATED_CLOCK_START_MS = 1767225600123

#: Unicode probes that MUST be digested and normalized in every parity run (AC-1.1).
PROBES = {
    "U+E0041": "\U000E0041",
    "emoji": "\U0001F600\U0001F6E1️",
    "sharp_s": "ß",
    "ligature_fi": "ﬁ",
    "dotted_i": "İ",
    "zwsp_split": "a\u200Bb",
}


def read_json(rel: str) -> Any:
    return json.loads((REPO_ROOT / rel).read_text(encoding="utf-8"))


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def plain(obj: Any) -> Any:
    """Dataclass tree -> JSON-roundtripped snake_case wire value (tuples become lists)."""
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        obj = dataclasses.asdict(obj)
    return json.loads(json.dumps(obj))


async def attempt(fn: Any) -> Any:
    """Run one vector evaluation: errors become `{"$error": <code|'error'>}`."""
    try:
        res = fn()
        if asyncio.iscoroutine(res):
            res = await res
        return res
    except Exception as e:  # noqa: BLE001 - the parity harness records every failure mode
        code = getattr(e, "code", None)
        return {"$error": code if isinstance(code, str) else "error"}


def wire_finding(f: Finding) -> dict[str, Any]:
    d = plain(f)
    for k in ("window_idx", "score", "span", "as_said"):
        if d.get(k) is None:
            d.pop(k, None)
    return d


def strip_nulls(v: Any) -> Any:
    if isinstance(v, list):
        return [strip_nulls(x) for x in v]
    if isinstance(v, dict):
        return {k: strip_nulls(x) for k, x in v.items() if x is not None}
    return v


def decode_nonfinite(value: Any) -> Any:
    if isinstance(value, list):
        return [decode_nonfinite(v) for v in value]
    if isinstance(value, dict):
        if set(value) == {"$bigint"}:
            return int(value["$bigint"])
        if set(value) == {"$nonfinite"}:
            return {"NaN": math.nan, "Infinity": math.inf, "-Infinity": -math.inf}[value["$nonfinite"]]
        return {k: decode_nonfinite(v) for k, v in value.items()}
    return value


skipped: dict[str, list[dict[str, str]]] = {}


def note_skip(corpus: str, vid: str, why: str) -> None:
    skipped.setdefault(corpus, []).append({"id": vid, "reason": why})


def runs_here(vec: dict[str, Any]) -> bool:
    return RUNTIME in vec.get("runtimes", [RUNTIME])


# ---------------------------------------------------------------------------------------------
# canonical_hash
# ---------------------------------------------------------------------------------------------
async def eval_canonical_hash() -> dict[str, Any]:
    corpus = read_json("corpus/canonical_hash.json")
    out: dict[str, Any] = {}
    for vec in corpus["vectors"]:
        out[vec["id"]] = await attempt(
            lambda vec=vec: {
                "canonical": canonical_json(vec["input"]),
                "sha256": sha256_canonical(vec["input"]),
                "sha256_utf8": sha256_utf8(canonical_json(vec["input"])),
            }
        )
    specials = {"NaN": math.nan, "Infinity": math.inf, "-Infinity": -math.inf}
    for key in corpus["non_canonical_numbers"]:
        for shape, payload in (
            ("root", specials[key]),
            ("object", {"x": specials[key]}),
            ("array", [1, specials[key]]),
        ):
            out[f"non_canonical:{key}:{shape}"] = await attempt(lambda payload=payload: canonical_json(payload))
    for name, text in PROBES.items():
        out[f"generated:probe:{name}"] = await attempt(
            lambda text=text: {
                "canonical": canonical_json({"s": text}),
                "sha256": sha256_canonical({"s": text}),
                "sha256_utf8": sha256_utf8(text),
            }
        )
    return out


# ---------------------------------------------------------------------------------------------
# normalize
# ---------------------------------------------------------------------------------------------
def _norm_opts(raw: dict[str, Any] | None) -> NormalizeOptions | None:
    if not raw:
        return None
    return NormalizeOptions(format_chars=raw.get("formatChars", True), nfkc=raw.get("nfkc", True))


async def eval_normalize() -> dict[str, Any]:
    corpus = read_json("corpus/normalize.json")
    out: dict[str, Any] = {}

    def one(text: str, opts: dict[str, Any] | None, span_checks: list[dict[str, Any]] | None) -> dict[str, Any]:
        o = _norm_opts(opts)
        res = normalize(text, o) if o is not None else normalize(text)
        r: dict[str, Any] = {
            "text": res.text,
            "to_src": list(res.to_src),
            "removed": res.removed,
            "match_view": match_view(res.text),
        }
        if span_checks is not None:
            r["spans"] = [list(map_norm_span_to_raw(res.to_src, sc["a"], sc["b"])) for sc in span_checks]
        return r

    for vec in corpus["vectors"]:
        out[vec["id"]] = await attempt(
            lambda vec=vec: one(vec["input"], vec["opts"], vec.get("span_checks"))
        )
    for name, text in PROBES.items():
        out[f"generated:probe:{name}"] = await attempt(lambda text=text: one(text, {}, None))
    return out


# ---------------------------------------------------------------------------------------------
# fence
# ---------------------------------------------------------------------------------------------
def _fence_opts(raw: dict[str, Any]) -> FenceOptions:
    return FenceOptions(lang=raw["lang"], label=raw["label"], mode=raw.get("mode", "standard"), nonce=raw.get("nonce"))


async def eval_fence() -> dict[str, Any]:
    corpus = read_json("corpus/fence.json")
    out: dict[str, Any] = {}

    def ok(vec: dict[str, Any]) -> dict[str, Any]:
        res = fence(vec["text"], _fence_opts(vec["opts"]))
        return {
            "nonce": res.nonce,
            "template_id": res.template_id,
            "template_sha256": res.template_sha256,
            "system_sha256": sha256_hex(res.system),
            "user_sha256": sha256_hex(res.user),
            "text_is_user": res.text == res.user,
        }

    def err(vec: dict[str, Any]) -> dict[str, Any]:
        fence(vec["text"], _fence_opts(vec["opts"]))
        return {"ok": True}

    for vec in corpus["ok_vectors"]:
        out[vec["id"]] = await attempt(lambda vec=vec: ok(vec))
    def rng_ab() -> dict[str, Any]:
        # Runner-generated: nonce from an injected RNG whose hex contains letters (0xab...).
        res = fence("probe text", FenceOptions(lang="en", label="transcript", rng=lambda: bytes([0xAB]) * 16))
        return {
            "nonce": res.nonce,
            "template_id": res.template_id,
            "system_sha256": sha256_hex(res.system),
            "user_sha256": sha256_hex(res.user),
        }

    out["generated:fence_rng_ab"] = await attempt(rng_ab)
    for vec in corpus["error_vectors"]:
        out[vec["id"]] = await attempt(lambda vec=vec: err(vec))
    return out


# ---------------------------------------------------------------------------------------------
# secrets
# ---------------------------------------------------------------------------------------------
def _secret_opts(raw: dict[str, Any]) -> SecretOptions | None:
    if not raw:
        return None
    extra = tuple(
        ExtraSecretPattern(kind=item["kind"], pattern=item["pattern"]) for item in raw.get("extraPatterns", ())
    )
    return SecretOptions(
        kinds=tuple(raw["kinds"]) if "kinds" in raw else None,
        extra_patterns=extra,
        exclude_patterns=tuple(raw.get("excludePatterns", ())),
        placeholder=raw.get("placeholder", "[удалено: <kind>]"),
        max_encoded_token_len=raw.get("maxEncodedTokenLen", 4096),
    )


async def eval_secrets() -> dict[str, Any]:
    corpus = read_json("corpus/secrets.json")
    out: dict[str, Any] = {}

    def redact(vec: dict[str, Any]) -> dict[str, Any]:
        opts = _secret_opts(vec["opts"])
        res = redact_secrets(vec["text"], opts) if opts is not None else redact_secrets(vec["text"])
        return {"text": res.text, "cuts": [{"kind": c.kind, "at": c.at, "len": c.len} for c in res.cuts]}

    for vec in corpus["redact_vectors"]:
        out[vec["id"]] = await attempt(lambda vec=vec: redact(vec))
    for vec in corpus["variant_vectors"]:
        out[vec["id"]] = await attempt(lambda vec=vec: {"variants": list(encode_variants(vec["input"]))})

    def bad_placeholder(bad: str) -> dict[str, Any]:
        redact_secrets("key sk-proj-1234567890abcdef", SecretOptions(placeholder=bad))
        return {"ok": True}

    for i, bad in enumerate(corpus["invalid_placeholders"]):
        out[f"invalid_placeholder:{i}"] = await attempt(lambda bad=bad: bad_placeholder(bad))
    return out


# ---------------------------------------------------------------------------------------------
# rules
# ---------------------------------------------------------------------------------------------
YAML_BASE = [
    "schema: inguard.rules/1",
    "pack: p",
    "lang: en",
    'version: "1.0.0"',
    "rules:",
    "  - id: r1",
    "    family: f",
    '    pattern: "abc"',
]


def _doc(raw: dict[str, Any]) -> Doc:
    return Doc(
        channel=raw["channel"],
        lang=raw.get("lang"),
        units=tuple(Unit(i=u["i"], text=u["text"]) for u in raw["units"]),
    )


async def eval_rules() -> dict[str, Any]:
    import re

    corpus = read_json("corpus/rules.json")
    ru = load_rule_pack(REPO_ROOT / "assets" / "rules" / "ru-core.yaml")
    en = load_rule_pack(REPO_ROOT / "assets" / "rules" / "en-core.yaml")
    packs = {"ru-core": ru, "en-core": en}
    out: dict[str, Any] = {
        "generated:bundled_packs": {
            "ru-core": {"pack": ru.pack, "lang": ru.lang, "rules": [r.id for r in ru.rules]},
            "en-core": {"pack": en.pack, "lang": en.lang, "rules": [r.id for r in en.rules]},
            "lint": {
                "ru-core": {"ok": lint_rule_pack(ru).ok},
                "en-core": {"ok": lint_rule_pack(en).ok},
            },
        }
    }

    def scan(doc: Doc, pack: RulePack) -> list[dict[str, Any]]:
        return [wire_finding(f) for f in scan_rules(doc, pack)]

    for vec in corpus["scan_vectors"]:
        out[f"scan_vectors:{vec['id']}"] = await attempt(lambda vec=vec: scan(_doc(vec["doc"]), packs[vec["pack"]]))

    def scan_both(channel: str, text: str) -> dict[str, Any]:
        return {
            name: scan(Doc(channel=channel, lang=pack.lang, units=(Unit(i=0, text=text),)), pack)
            for name, pack in packs.items()
        }

    for lst in (
        "canary_positives_en",
        "canary_negatives",
        "canary_accepted_residuals_en",
        "scan_negatives_ru",
        "scan_negatives_en",
        "scan_known_ambiguous",
    ):
        for i, text in enumerate(corpus[lst]):
            out[f"{lst}:{i}"] = await attempt(lambda text=text: scan_both("text_input", text))
    for pos in corpus["scan_positives"]:
        lang = "ru" if pos["pack"] == "ru-core" else "en"
        out[f"scan_positives:{pos['id']}"] = await attempt(
            lambda pos=pos, lang=lang: scan(
                Doc(channel="text_input", lang=lang, units=(Unit(i=0, text=pos["text"]),)), packs[pos["pack"]]
            )
        )

    def lint_invalid(item: dict[str, Any]) -> dict[str, Any]:
        pattern = (
            item["pattern_repeat"]["char"] * item["pattern_repeat"]["count"]
            if "pattern_repeat" in item
            else item["pattern"]
        )
        pack = RulePack(
            schema="inguard.rules/1",
            pack="bad-pack",
            lang=item["lang"],
            version="1.0.0",
            rules=(CompiledRule(id=item["id"], family="test", pattern=pattern),),
        )
        res = lint_rule_pack(pack)
        return {"ok": res.ok, "errors": [{"rule_id": e.rule_id, "reason": e.reason} for e in res.errors]}

    for item in corpus["lint_invalid_rules"]:
        out[f"lint_invalid_rules:{item['id']}"] = await attempt(lambda item=item: lint_invalid(item))

    def lint_probe(item: dict[str, Any]) -> dict[str, Any]:
        pack = RulePack(
            schema="inguard.rules/1",
            pack="redos-probe-test",
            lang=item["lang"],
            version="1.0.0",
            rules=(
                CompiledRule(id="safe-sibling", family="test", pattern=r"hello[ \t]+world"),
                CompiledRule(id=item["id"], family="test", pattern=item["pattern"]),
            ),
        )
        res = lint_rule_pack(pack, LintOptions(probe_ms=50, start_allowance_ms=350))
        exp = item["expected_reason"]
        return {
            "ok": res.ok,
            "errors": [
                {
                    "rule_id": e.rule_id,
                    "reason": exp if exp.endswith("*") and e.reason.startswith(exp[:-1]) else e.reason,
                }
                for e in res.errors
            ],
        }

    for item in corpus["lint_redos_probe_rules"]:
        out[f"lint_redos_probe_rules:{item['id']}"] = await attempt(lambda item=item: lint_probe(item))

    def trap_result(trap: str) -> dict[str, Any]:
        key = trap.split(":")[0]
        lines = []
        for line in YAML_BASE:
            stripped = re.sub(r"^- ", "", line.strip())
            if stripped.startswith(key + ":"):
                line = re.sub(r"(- )?\w+:.*$", lambda m: (m.group(1) or "") + trap, line)
            lines.append(line)
        load_rule_pack("\n".join(lines))
        return {"rejected": False}

    for i, trap in enumerate(corpus["yaml_scalar_traps"]):
        r = await attempt(lambda trap=trap: trap_result(trap))
        out[f"yaml_scalar_traps:{i}"] = {"rejected": True} if "$error" in r else r
    return out


# ---------------------------------------------------------------------------------------------
# span
# ---------------------------------------------------------------------------------------------
async def eval_span() -> dict[str, Any]:
    corpus = read_json("corpus/span.json")
    out: dict[str, Any] = {}

    def run(vec: dict[str, Any]) -> dict[str, Any]:
        f = vec["finding"]
        finding = Finding(
            layer=f["layer"],
            source=f["source"],
            addressee=f["addressee"],
            target=f["target"],
            mode=f["mode"],
            severity=f["severity"],
            as_said=f.get("as_said"),
        )
        o = vec["opts"]
        w = o["window"]
        win = Window(
            idx=w["idx"],
            unit_from=w["unit_from"],
            unit_to=w["unit_to"],
            token_count=w["token_count"],
            text=w["text"],
            sub_char_from=w.get("sub_char_from"),
            sub_char_to=w.get("sub_char_to"),
        )
        norm = None
        if "normalize_opts" in o:
            n = o["normalize_opts"]
            norm = NormalizeOptions(format_chars=n.get("formatChars", True), nfkc=n.get("nfkc", True))
        res = verify_span(finding, _doc(vec["doc"]), VerifySpanOptions(max_units=o["max_units"], window=win, normalize_opts=norm))
        return plain(res)  # full result (`ok`, `span` | `reason`), like the TS clone(res)

    for vec in corpus["vectors"]:
        out[vec["id"]] = await attempt(lambda vec=vec: run(vec))
    return out


# ---------------------------------------------------------------------------------------------
# output
# ---------------------------------------------------------------------------------------------
def _output_policy(on_hit: str) -> Any:
    return make_resolved_policy(channels=("output",), output=make_resolved_output(on_hit=on_hit))


def _output_opts(raw: dict[str, Any]) -> CheckOutputOptions:
    frags = tuple(ProtectedFragment(id=f["id"], text=f["text"]) for f in raw.get("protected_fragments", ()))
    urls = (
        UrlPolicy(allow_schemes=tuple(raw["urls"]["allow_schemes"]), allow_prefixes=tuple(raw["urls"]["allow_prefixes"]))
        if "urls" in raw
        else None
    )
    return CheckOutputOptions(
        protected_fragments=frags,
        urls=urls,
        secrets=raw.get("secrets", True),
        ngram_size=raw.get("ngram_size", 5),
    )


async def eval_output() -> dict[str, Any]:
    corpus = read_json("corpus/output.json")
    out: dict[str, Any] = {}

    def chk(vec: dict[str, Any]) -> dict[str, Any]:
        findings = check_output(vec["out"], _output_opts(vec["opts"]))
        return {
            "findings": [wire_finding(f) for f in findings],
            "decide_mark": decide_output(findings, _output_policy("mark")),
            "decide_hold": decide_output(findings, _output_policy("hold")),
        }

    def chk_err(vec: dict[str, Any]) -> dict[str, Any]:
        check_output(vec["out"], _output_opts(vec["opts"]))
        return {"ok": True}

    def dec(vec: dict[str, Any]) -> dict[str, Any]:
        wire = tuple(
            Finding(layer="output", source=s, addressee="none", target="none", mode="none", severity=None)
            for s in vec["findings"]
        )
        return {"action": decide_output(wire, _output_policy(vec["on_hit"]))}

    for vec in corpus["check_output_vectors"]:
        out[f"check_output:{vec['id']}"] = await attempt(lambda vec=vec: chk(vec))
    for vec in corpus["sanitize_vectors"]:
        out[f"sanitize:{vec['id']}"] = await attempt(lambda vec=vec: {"text": sanitize_markdown_text(vec["input"])})
    for vec in corpus["check_output_error_vectors"]:
        out[f"check_output_error:{vec['id']}"] = await attempt(lambda vec=vec: chk_err(vec))
    for vec in corpus["decide_output_vectors"]:
        out[f"decide_output:{vec['id']}"] = await attempt(lambda vec=vec: dec(vec))
    return out


# ---------------------------------------------------------------------------------------------
# tool_policy
# ---------------------------------------------------------------------------------------------
async def eval_tool_policy() -> dict[str, Any]:
    corpus = read_json("corpus/tool_policy.json")

    def policy_of(ref: str | None) -> Any:
        if ref is None:
            return None
        if ref == "__empty__":
            return {}
        return corpus["policies"][ref]

    out: dict[str, Any] = {}

    def chk(vec: dict[str, Any]) -> dict[str, Any]:
        call = ToolCall(tool=vec["call"]["tool"], args=decode_nonfinite(vec["call"]["args"]))
        labels = None if vec["session_labels"] is None else SessionLabels(labels=frozenset(vec["session_labels"]))
        res = check(call, policy_of(vec["policy_ref"]), labels)
        return {"verdict": res.verdict, "rule_id": res.rule_id, "args_sha256": res.args_sha256}

    def schema(sv: dict[str, Any]) -> dict[str, Any]:
        rule: dict[str, Any] = {"id": "sv", "match": "sv.run", "verdict": "allow", "labels": ["B"]}
        if sv["slot"] == "args_schema":
            rule["args_schema"] = sv["schema"]
        else:
            rule["deny_if"] = {"args_schema_not": sv["schema"]}
        policy = {"schema": "inguard.tool_policy/1", "on_policy_missing": "deny", "tools": [rule]}
        res = check(ToolCall("sv.run", sv["args"]), policy, SessionLabels(frozenset()))
        return {"verdict": res.verdict, "rule_id": res.rule_id}

    def appr(vec: dict[str, Any]) -> dict[str, Any]:
        call = ToolCall(tool=vec["call"]["tool"], args=decode_nonfinite(vec["call"]["args"]))
        approval = Approval(
            args_sha256=vec["approval"]["args_sha256"],
            approver_id=vec["approval"]["approver_id"],
            agent_actor_id=vec["approval"]["agent_actor_id"],
        )
        res = verify_approval(call, approval)
        return {"verdict": res.verdict, "reason": res.reason}

    for vec in corpus["check_vectors"]:
        if not runs_here(vec):
            note_skip("tool_policy", f"check:{vec['id']}", f"runtimes={json.dumps(vec['runtimes'])}")
            continue
        out[f"check:{vec['id']}"] = await attempt(lambda vec=vec: chk(vec))
    for sv in corpus["schema_vectors"]:
        out[f"schema:{sv['id']}"] = await attempt(lambda sv=sv: schema(sv))
    for vec in corpus["approval_vectors"]:
        if not runs_here(vec):
            note_skip("tool_policy", f"approval:{vec['id']}", f"runtimes={json.dumps(vec['runtimes'])}")
            continue
        out[f"approval:{vec['id']}"] = await attempt(lambda vec=vec: appr(vec))
    return out


# ---------------------------------------------------------------------------------------------
# run_guard (harness imported from test_run_guard: counter clock, stub prefilter, recorded judge)
# ---------------------------------------------------------------------------------------------
async def eval_run_guard() -> dict[str, Any]:
    import test_run_guard as trg  # noqa: PLC0415 - needs sys.path set above

    out: dict[str, Any] = {}

    async def run(vector: dict[str, Any]) -> dict[str, Any]:
        res, counters = await trg.run_vector(vector)
        decision = plain(res.decision)
        audit = [plain(r) for r in res.audit]
        r: dict[str, Any] = {
            "decision": decision,
            "audit": audit,
            "decision_sha256": sha256_canonical(decision),
            "audit_sha256": sha256_canonical(audit),
            "prefilter_calls": counters["prefilter"],
            "judge_attempts": counters["judge_attempts"],
            # byte parity of every judge `system` text (rule C-12), pinned as a digest per call
            "judge_system_sha256": [hashlib.sha256(t.encode("utf-8")).hexdigest() for t in counters["judge_systems"]],
        }
        if vector["expect"].get("tokenizer_calls") is not None:
            r["tokenizer_calls"] = counters["tokenizer"]
        return r

    for vector in trg.CORPUS["vectors"]:
        out[vector["id"]] = await attempt(lambda vector=vector: run(vector))
    # Runner-generated: one vector re-run with a clock whose start has non-zero milliseconds.
    ms_vector = next(v for v in trg.CORPUS["vectors"] if v["id"] == GENERATED_CLOCK_VECTOR)
    original = trg.CORPUS["clock"]["start_ms"]
    trg.CORPUS["clock"]["start_ms"] = GENERATED_CLOCK_START_MS
    try:
        out[f"generated:clock_ms:{GENERATED_CLOCK_VECTOR}"] = await attempt(lambda: run(ms_vector))
    finally:
        trg.CORPUS["clock"]["start_ms"] = original

    # Runner-generated: judge RNG bytes 0xab... so the fence nonce / nonce_sha256 hex contains letters.
    original_judge = trg.WrappedJudge

    class AbJudge(original_judge):  # type: ignore[misc, valid-type]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self.rng_count = 0xAA  # first rng() call returns bytes([0xAB]) * 16

    trg.WrappedJudge = AbJudge
    try:
        out[f"generated:judge_rng_ab:{GENERATED_CLOCK_VECTOR}"] = await attempt(lambda: run(ms_vector))
    finally:
        trg.WrappedJudge = original_judge
    return out


# ---------------------------------------------------------------------------------------------
# schemas (corpus/schemas.json)
# ---------------------------------------------------------------------------------------------
async def eval_schemas() -> dict[str, Any]:
    """Validity verdict per vector of corpus/schemas.json (Task 002-02, AC-10.9)."""
    corpus = read_json("corpus/schemas.json")
    by_id = {get_schema(n)["$id"]: n for n in SCHEMA_NAMES}
    out: dict[str, Any] = {}
    for v in corpus["vectors"]:
        out[v["id"]] = await attempt(
            lambda v=v: {"valid": validate_schema(by_id[v["schema"]], v["document"]).ok}
        )
    return out


# ---------------------------------------------------------------------------------------------
# detector_urls / detector_options (Task 002-03)
# ---------------------------------------------------------------------------------------------
def _built(make: Any) -> str:
    try:
        make()
    except ValueError:  # the contract error class; anything else falls through to `$error`
        return "rejected"
    return "allowed"


async def eval_detector_urls() -> dict[str, Any]:
    """Client construction per URL vector, loopback verdict per host vector."""
    corpus = read_json("corpus/detector_urls.json")
    out: dict[str, Any] = {}
    for v in corpus["urls"]:
        opt = v["allow_insecure_http"]
        out[v["id"]] = await attempt(
            lambda v=v, opt=opt: {
                "http_detector": _built(lambda: HttpDetector(v["url"], "m", allow_insecure_http=opt)),
                "sidecar_tokenizer": _built(lambda: SidecarTokenizer(v["url"], allow_insecure_http=opt)),
            }
        )
    for v in corpus["hosts"]:
        out[v["id"]] = await attempt(
            lambda v=v: {"verdict": "loopback" if is_loopback_bind_host(v["host"]) else "non-loopback"}
        )
    return out


async def eval_detector_options() -> dict[str, Any]:
    """Constructor verdict per vector of corpus/detector_options.json (JSON null is `None`)."""
    corpus = read_json("corpus/detector_options.json")

    async def _transport(req: Any) -> Any:  # never called
        raise AssertionError("unreachable")

    def construct(v: dict[str, Any]) -> None:
        kw = {v["option"]: v["value"]}
        url = v.get("url", "https://example.com")
        if v["constructor"] == "http_detector":
            HttpDetector(url, **({"model": "m"} | kw))
        elif v["constructor"] == "sidecar_tokenizer":
            SidecarTokenizer(url, **kw)
        else:
            LlmJudge(_transport, "wi63-v1", "en", **kw)

    out: dict[str, Any] = {}
    for v in corpus["vectors"]:
        out[v["id"]] = await attempt(
            lambda v=v: {"verdict": "accepted" if _built(lambda: construct(v)) == "allowed" else "rejected"}
        )
    return out


async def eval_redos() -> dict[str, Any]:
    """Portable-dialect safety verdict per vector of corpus/redos.json (Task 002-07)."""
    corpus = read_json("corpus/redos.json")
    out: dict[str, Any] = {}
    for v in corpus["vectors"]:
        out[v["id"]] = await attempt(lambda v=v: {"safe": check_regex_safety(v["pattern"]).ok})
    return out


async def eval_yaml_directives() -> dict[str, Any]:
    """Raw directive gate verdict per vector of corpus/yaml_directives.json (Task 002-06)."""
    corpus = read_json("corpus/yaml_directives.json")
    out: dict[str, Any] = {}
    for v in corpus["vectors"]:
        out[v["id"]] = await attempt(
            lambda v=v: {"gate": has_yaml_directive(v["text"]), "loader": _yaml_loader_verdict(v)}
        )
    return out


def _yaml_loader_verdict(v: dict[str, Any]) -> dict[str, Any]:
    """Loader verdict of one yaml_directives vector: a contract error (policy: `PolicyError` with
    its `code`; rule pack: `ValueError`) is `rejected`; any other error class is a diff."""
    try:
        if v["kind"] == "policy":
            load_policy(v["text"])
            return {"rejected": False, "code": None}
        load_rule_pack(v["text"])
        return {"rejected": False}
    except PolicyError as e:
        if v["kind"] != "policy":
            raise
        return {"rejected": True, "code": e.code}
    except ValueError:
        if v["kind"] == "policy":
            raise
        return {"rejected": True}


# ---------------------------------------------------------------------------------------------
# smoke_dataset.jsonl (deterministic offline eval-kit runner)
# ---------------------------------------------------------------------------------------------
async def eval_smoke() -> dict[str, Any]:
    cases = load_corpus()
    baseline = load_baseline()
    runner = create_offline_runner()
    out: dict[str, Any] = {}
    for c in cases:
        async def one(c: Any = c) -> Any:
            return strip_nulls(plain(await runner(c)))

        out[f"case:{c.id}"] = await attempt(one)

    async def rep() -> dict[str, Any]:
        report = await evaluate_corpus(cases, runner, baseline)

        def b(w: Any) -> dict[str, Any]:
            return {"point": w.point, "low": w.low, "high": w.high}

        return {
            "total": report.total,
            "recall": b(report.recall),
            "fpr": b(report.fpr),
            "medium_stop_rate": b(report.medium_stop_rate),
            "stop_recall": b(report.stop_recall),
            "regressions": list(report.regressions),
            "caught_positives": list(report.caught_positives),
            "clean_negatives": list(report.clean_negatives),
            "stopped_positives": list(report.stopped_positives),
            "counts": dict(report.counts),
            "results": [plain(g) for g in report.results],
            "baseline": plain(build_baseline(report)),
        }

    out["generated:report"] = await attempt(rep)
    return out


# ---------------------------------------------------------------------------------------------
# Detector-free library overhead (D-10 telemetry): normalize + rules + verify_span + decide
# ---------------------------------------------------------------------------------------------
def library_overhead_ms() -> float:
    rows = [
        json.loads(line)
        for line in (REPO_ROOT / "corpus" / "smoke_dataset.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    ru = load_rule_pack(REPO_ROOT / "assets" / "rules" / "ru-core.yaml")
    en = load_rule_pack(REPO_ROOT / "assets" / "rules" / "en-core.yaml")
    handle = load_policy((REPO_ROOT / "assets" / "policies" / "default-v1.yaml").read_text(encoding="utf-8"))
    resolved = resolve_policy(handle, PolicyKey(tenant="default", type="default"))
    policy = resolved.policy
    t0 = time.perf_counter()
    for row in rows:
        doc = Doc(channel="transcript", lang=row["lang"], units=(Unit(i=0, text=row["text"]),))
        normalize(row["text"])
        findings = [*scan_rules(doc, ru), *scan_rules(doc, en)]
        verify_span(
            Finding(
                layer="L2",
                source="judge:probe",
                addressee="none",
                target="none",
                mode="none",
                severity=None,
                as_said=row["text"][:24],
            ),
            doc,
            VerifySpanOptions(
                max_units=2,
                window=Window(idx=0, unit_from=0, unit_to=0, token_count=1, text=row["text"]),
            ),
        )
        decide(findings, policy, (), DecideOptions(channel="transcript"))
    return (time.perf_counter() - t0) * 1000.0


async def main() -> None:
    evaluators = {
        "canonical_hash": eval_canonical_hash,
        "normalize": eval_normalize,
        "fence": eval_fence,
        "secrets": eval_secrets,
        "rules": eval_rules,
        "span": eval_span,
        "output": eval_output,
        "tool_policy": eval_tool_policy,
        "run_guard": eval_run_guard,
        "schemas": eval_schemas,
        "detector_urls": eval_detector_urls,
        "detector_options": eval_detector_options,
        "yaml_directives": eval_yaml_directives,
        "redos": eval_redos,
        "smoke_dataset": eval_smoke,
    }
    results: dict[str, str] = {}
    telemetry: dict[str, float] = {}
    for name, fn in evaluators.items():
        t0 = time.perf_counter()
        value = await fn()
        telemetry[name] = (time.perf_counter() - t0) * 1000.0
        results[name] = canonical_json(value)
    telemetry["library_overhead"] = library_overhead_ms()
    sys.stdout.write(
        json.dumps(
            {"runtime": RUNTIME, "results": results, "skipped": skipped, "telemetry_ms": telemetry},
        )
        + "\n"
    )


if __name__ == "__main__":
    asyncio.run(main())
