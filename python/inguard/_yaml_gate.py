"""Raw YAML directive gate shared by `load_policy` and `load_rule_pack` (rule C-13, AD-3).

Internal leaf module: imports nothing from the package. STUB (Task 002-06): `has_yaml_directive`
returns `False`. Task 002-18 implements rule C-13 and calls it from both loaders, before
the YAML library, in both runtimes.

The scan, its inputs and its outcomes are specified once in rule C-13 (see
`docs/architectures/interfaces-and-contract-rules.md`); this stub does not restate them, so the
wording cannot go stale. The rule has been amended since this stub was written.
"""

from __future__ import annotations


def has_yaml_directive(text: str) -> bool:
    """Report whether the raw text opens with a YAML `%` directive (rule C-13).

    Args:
        text: Untrusted policy or rule-pack text.

    Returns:
        `True` when the loader must reject the text. STUB: always `False`.
    """
    return False
