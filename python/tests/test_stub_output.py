"""E2E contract tests for `inguard.output`."""

from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from _resolved_policy import make_resolved_policy

from inguard.output import (
    CheckOutputOptions,
    ProtectedFragment,
    UrlPolicy,
    check_output,
    decide_output,
    sanitize_markdown_text,
)


def test_e2e_output_shapes_and_kwargs() -> None:
    """TC-E2E-01: check_output, decide_output, sanitize_markdown_text satisfy contracts."""
    opts = CheckOutputOptions(
        protected_fragments=(ProtectedFragment(id="sys-1", text="secret prompt"),),
        urls=UrlPolicy(allow_schemes=("https",), allow_prefixes=()),
        secrets=True,
        ngram_size=5,
    )
    assert check_output("Model output text") == ()
    assert check_output("Model output text", opts) == ()

    hits = check_output(out="Model output contains secret prompt here", opts=opts)
    assert len(hits) == 1
    assert hits[0].source == "output:fragment:sys-1"

    policy = make_resolved_policy(policy_sha256="0" * 64, channels=("output",))
    assert decide_output((), policy) == "pass"
    assert decide_output(findings=hits, policy=policy) == "mark"

    assert sanitize_markdown_text("<b>hello</b>") == "&lt;b&gt;hello&lt;/b&gt;"
    assert sanitize_markdown_text(text="<b>hello</b>") == "&lt;b&gt;hello&lt;/b&gt;"

    with pytest.raises(FrozenInstanceError):
        opts.ngram_size = 3  # type: ignore[misc]
