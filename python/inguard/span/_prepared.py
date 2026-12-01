"""Prepared-document seam of the span verifier (rule C-14, Task 002-07). Internal module.

STUB: `PreparedDoc` holds the raw document and `verify_span_prepared` calls `verify_span`, so the
count of unit preparations is unchanged. Task 002-32 prepares each unit once per document.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from inguard._types import Doc, Finding
from inguard.normalize import NormalizeOptions
from inguard.span import VerifySpanOptions, VerifySpanResult, verify_span


@dataclass(frozen=True)
class PreparedDoc:
    """A document prepared once per `run_guard` call. STUB: holds the raw document."""

    doc: Doc
    normalize_opts: NormalizeOptions | None = None


def prepare_document(doc: Doc, normalize_opts: NormalizeOptions | None = None) -> PreparedDoc:
    """Prepare a document for repeated span verification. STUB: wraps `doc` unchanged."""
    return PreparedDoc(doc=doc, normalize_opts=normalize_opts)


def verify_span_prepared(
    finding: Finding, prepared: PreparedDoc, opts: VerifySpanOptions
) -> VerifySpanResult:
    """Verify a finding quote against a prepared document. STUB: delegates to `verify_span`.

    The normalization options come from `prepared.normalize_opts` only, for both the units and the
    quote (one source of truth); an explicit `opts.normalize_opts` raises `ValueError`.
    """
    if opts.normalize_opts is not None:
        raise ValueError("normalize_opts belongs to the prepared document, not to the options")
    return verify_span(finding, prepared.doc, replace(opts, normalize_opts=prepared.normalize_opts))
