"""Root Python package entrypoint for `inguard` v1.

Exposes package metadata, bundled resource resolvers, and all ten public
submodules (`core`, `normalize`, `rules`, `secrets`, `fence`, `detectors`,
`span`, `output`, `tool_policy`, `eval_kit`).
"""

from __future__ import annotations

from inguard import (
    core,
    detectors,
    eval_kit,
    fence,
    normalize,
    output,
    rules,
    secrets,
    span,
    tool_policy,
)
from inguard._resources import get_resource_dir, resolve_resource_path

PACKAGE_NAME = "inguard"
PACKAGE_VERSION = "0.2.0"

__all__ = [
    "PACKAGE_NAME",
    "PACKAGE_VERSION",
    "core",
    "detectors",
    "eval_kit",
    "fence",
    "get_resource_dir",
    "normalize",
    "output",
    "resolve_resource_path",
    "rules",
    "secrets",
    "span",
    "tool_policy",
]
