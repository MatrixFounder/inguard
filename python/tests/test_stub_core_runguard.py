"""Async E2E stub tests for `inguard.core.run_guard` and all 10 Python package surfaces."""

from __future__ import annotations

from dataclasses import asdict
import json

import inguard
from inguard._schemas import validate_schema
from inguard.core import (
    Adapters,
    DetectorError,
    Doc,
    PolicyResolutionError,
    Unit,
    run_guard,
)


async def test_e2e_stub_run_guard_and_all_ten_submodules() -> None:
    """TC-E2E-01 & TC-UNIT-01 (stub): run_guard fails closed and all 10 packages expose §5.1 API."""
    doc = Doc(
        channel="transcript",
        units=(Unit(i=0, text="hello"), Unit(i=1, text="world")),
        lang="en",
    )
    policy_in = PolicyResolutionError(code="policy_missing")

    res_pos = await run_guard(doc, policy_in, Adapters())
    res_kw = await run_guard(doc=doc, policy_input=policy_in, adapters=Adapters())
    res_default = await run_guard(doc, policy_in)
    assert res_pos.decision == res_kw.decision == res_default.decision
    assert [(r.record_kind, r.error) for r in res_pos.audit] == [(r.record_kind, r.error) for r in res_default.audit]
    assert res_pos.decision.action == "hold"
    assert res_pos.decision.severity is None
    assert res_pos.decision.errors == (DetectorError(source="core:policy", code="policy_missing"),)
    assert [r.record_kind for r in res_pos.audit] == ["decision", "error"]
    assert validate_schema("decision", json.loads(json.dumps(asdict(res_pos.decision)))).ok is True
    for row in res_pos.audit:
        assert validate_schema("audit", json.loads(json.dumps(asdict(row)))).ok is True

    expected_by_module = {
        "core": (
            "load_policy",
            "resolve_policy",
            "severity_of",
            "decide",
            "run_guard",
            "build_audit_record",
        ),
        "normalize": ("normalize", "map_norm_span_to_raw", "match_view"),
        "rules": ("load_rule_pack", "scan_rules", "lint_rule_pack"),
        "secrets": ("redact_secrets", "encode_variants"),
        "fence": ("fence", "verify_asset_pins"),
        "detectors": (
            "windows",
            "SidecarTokenizer",
            "OfflineTokenizer",
            "HttpDetector",
            "LlmJudge",
            "detect",
        ),
        "span": ("verify_span",),
        "output": ("check_output", "decide_output", "sanitize_markdown_text"),
        "tool_policy": ("check", "verify_approval"),
        "eval_kit": ("wilson_interval", "grade_case", "evaluate_corpus"),
    }
    for mod_name, symbols in expected_by_module.items():
        mod = getattr(inguard, mod_name)
        for sym in symbols:
            assert hasattr(mod, sym), f"inguard.{mod_name} missing {sym}"
