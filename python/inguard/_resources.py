"""Resource directory resolution for bundled `schemas/` and `assets/`.

Resolves resources from `inguard/_bundled/` inside built wheels (via
`importlib.resources`) and falls back to a verified repository checkout root
in editable installs.
"""

from __future__ import annotations

import os
from importlib import resources
from pathlib import Path
from typing import Literal

ResourceDirName = Literal["schemas", "assets"]
_ALLOWED_DIRS: frozenset[str] = frozenset({"schemas", "assets"})


def get_resource_dir(name: ResourceDirName) -> Path:
    """Return the existing directory Path for `schemas` or `assets`.

    Checks `inguard/_bundled/<name>` first (wheel install), then falls back
    to `<repo_root>/<name>` only when running inside a verified editable
    checkout (`python/inguard/` under a root containing `pyproject.toml`).

    Args:
        name: Bundled resource directory name (`"schemas"` or `"assets"`).

    Returns:
        Absolute `Path` to the existing resource directory.

    Raises:
        ValueError: If `name` is not `"schemas"` or `"assets"`.
        FileNotFoundError: If the resource directory does not exist in either location.
    """
    if name not in _ALLOWED_DIRS:
        raise ValueError(f"Unsupported resource directory: {name!r}")

    bundled = resources.files("inguard").joinpath("_bundled", name)
    if isinstance(bundled, os.PathLike):
        bundled_path = Path(os.fspath(bundled))
        if bundled_path.is_dir():
            return bundled_path.resolve()

    resolved_file = Path(__file__).resolve()
    parents = resolved_file.parents
    if (
        len(parents) > 2
        and parents[1].name == "python"
        and (parents[2] / "pyproject.toml").is_file()
    ):
        repo_fallback = (parents[2] / name).resolve()
        if repo_fallback.is_dir():
            return repo_fallback

    raise FileNotFoundError(
        f"Resource directory {name!r} not found in _bundled or verified repository root"
    )


def resolve_resource_path(name: ResourceDirName, *parts: str) -> Path:
    """Resolve a path inside a bundled resource directory with containment check.

    Args:
        name: Bundled resource directory name (`"schemas"` or `"assets"`).
        *parts: Relative path components under `name`.

    Returns:
        Absolute `Path` guaranteed to reside within the target resource directory.

    Raises:
        ValueError: If `name` is unsupported, contains null bytes, or escapes the directory.
        FileNotFoundError: If the base resource directory does not exist.
    """
    base = get_resource_dir(name)
    target = (base.joinpath(*parts)).resolve()
    if not target.is_relative_to(base):
        raise ValueError(f"Resolved path escapes resource directory {name!r}: {target}")
    return target
