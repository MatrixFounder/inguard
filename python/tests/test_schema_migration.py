"""Task 002-01: detector_error code set, archived /1 schemas, stored-document migration, decide A1.

Mirrors `ts/test/schema-migration.test.mjs`; the stored documents carry identical content.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from pathlib import Path
from types import MappingProxyType
from typing import Any, get_args

from jsonschema import Draft202012Validator

from inguard._schemas import validate_schema
from inguard._types import ERROR_CODES, ErrorCode
from inguard.core import (
    DecideOptions,
    DetectorError,
    PolicyKey,
    PolicyResolutionOk,
    decide,
    load_policy,
    resolve_policy,
)

ROOT = Path(__file__).resolve().parents[2]

# sha256 of `git show a2ba8a7:schemas/<name>` (the shipped inguard.*/1 schemas).
ARCHIVE_SHA256 = {
    "decision.schema.json": "fb93e56186a9b8bd1004b433b936e9947bde09bd397b8dc5323f4770f187e01a",
    "audit.schema.json": "082e9cdc74ff72e3409b47b5b917a92782e65daffba52021e09f801a258f9547",
}

STORED_DECISION_V1: dict[str, Any] = {
    "action": "hold",
    "severity": None,
    "findings": [],
    "dropped": [],
    "errors": [{"source": "sidecar:horizon", "code": "sidecar_timeout"}],
}
STORED_AUDIT_V1: dict[str, Any] = {
    "schema": "inguard.audit/1",
    "record_kind": "error",
    "ts": "2026-11-28T22:00:00Z",
    "stage": "guard_input",
    "channel": "transcript",
    "action": "hold",
    "error": {"source": "sidecar:horizon", "code": "sidecar_timeout"},
}


def _read_json(rel: str) -> Any:
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def test_error_code_set_equals_both_schema_enums() -> None:
    """TC-UNIT-01 (AC-5.2): ERROR_CODES (Python) equals both enums; 17 members."""
    decision = _read_json("schemas/decision.schema.json")["$defs"]["error_code"]["enum"]
    audit = _read_json("schemas/audit.schema.json")["$defs"]["error_code"]["enum"]
    assert len(decision) == 17
    assert "detector_error" in decision
    assert list(ERROR_CODES) == decision
    assert audit == decision
    assert set(get_args(ErrorCode)) == set(ERROR_CODES)


def test_archive_bytes_pinned() -> None:
    """TC-UNIT-02 (AC-14.3): archived /1 schemas are byte-identical to a2ba8a7."""
    directory = ROOT / "schemas" / "archive"
    assert sorted(p.name for p in directory.iterdir()) == sorted(ARCHIVE_SHA256)
    for name, digest in ARCHIVE_SHA256.items():
        assert hashlib.sha256((directory / name).read_bytes()).hexdigest() == digest, name
    assert _read_json("schemas/archive/decision.schema.json")["$id"] == "inguard.decision/1"
    assert _read_json("schemas/archive/audit.schema.json")["$id"] == "inguard.audit/1"


def test_stored_v1_documents_keep_a_validator() -> None:
    """TC-UNIT-03 (AC-14.3): /1 decision validates against decision/2; /1 audit against archive."""
    assert validate_schema("decision", STORED_DECISION_V1).ok is True
    # The runtime audit validator is /2: a stored /1 row must not pass it.
    assert validate_schema("audit", STORED_AUDIT_V1).ok is False
    validator = Draft202012Validator(_read_json("schemas/archive/audit.schema.json"))
    assert list(validator.iter_errors(STORED_AUDIT_V1)) == []


def test_decide_detector_error_is_overridable_a1() -> None:
    """TC-UNIT-04 (AC-5.5): hold by default, audit under a channel override."""
    text = (ROOT / "assets" / "policies" / "default-v1.yaml").read_text(encoding="utf-8")
    res = resolve_policy(load_policy(text), PolicyKey(tenant="default", type="default"))
    assert isinstance(res, PolicyResolutionOk)
    errors = [DetectorError(source="acme:rules", code="detector_error")]
    base = replace(res.policy, on_detector_error="hold", channel_error_overrides=MappingProxyType({}))
    assert decide([], base, errors).action == "hold"
    # No channel override: on_detector_error decides (separates A1 from always-hold).
    assert decide([], replace(base, on_detector_error="pass"), errors).action == "pass"
    assert decide([], replace(base, on_detector_error="mark"), errors).action == "mark"
    over = replace(base, channel_error_overrides=MappingProxyType({"transcript": "audit"}))
    assert decide([], over, errors, DecideOptions(channel="transcript")).action == "audit"
