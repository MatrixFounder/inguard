"""Scaffold tests for Python package import and `_resources` resolution."""

from __future__ import annotations

from importlib import resources as importlib_resources
from pathlib import Path

import pytest

import inguard
from inguard._resources import ResourceDirName, get_resource_dir, resolve_resource_path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_package_metadata_and_root_exports() -> None:
    """TC-E2E-01 (Python): root package exports metadata and resource resolvers."""
    assert inguard.PACKAGE_NAME == "inguard"
    assert inguard.PACKAGE_VERSION == "0.1.0"
    assert inguard.get_resource_dir is get_resource_dir
    assert inguard.resolve_resource_path is resolve_resource_path


@pytest.mark.parametrize("resource_name", ["schemas", "assets"])
def test_get_resource_dir_resolves_repo_directories(resource_name: ResourceDirName) -> None:
    """TC-UNIT-02: get_resource_dir locates schemas and assets in editable installs."""
    resolved = get_resource_dir(resource_name)
    assert resolved == (REPO_ROOT / resource_name).resolve()
    assert resolved.is_dir()
    assert resolve_resource_path(resource_name, ".gitkeep") == resolved / ".gitkeep"


def test_resolve_resource_path_blocks_traversal_absolute_symlink_and_invalid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-UNIT-02 (edge): containment check rejects traversal, absolute, symlink, and bad dir."""
    with pytest.raises(ValueError, match="escapes"):
        resolve_resource_path("schemas", "..", "pyproject.toml")

    with pytest.raises(ValueError, match="escapes"):
        resolve_resource_path("schemas", "/etc/passwd")

    with pytest.raises(ValueError, match="Unsupported"):
        get_resource_dir("invalid")  # type: ignore[arg-type]

    # Operate on a temp copy of the resource tree: never create links inside the shipped dir.
    pkg = tmp_path / "pkg"
    bundled = pkg / "_bundled" / "schemas"
    bundled.mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    (bundled / "link").symlink_to(outside, target_is_directory=True)
    monkeypatch.setattr(importlib_resources, "files", lambda _pkg: pkg)
    with pytest.raises(ValueError, match="escapes"):
        resolve_resource_path("schemas", "link", "secret.json")
    assert not any(p.is_symlink() for p in (REPO_ROOT / "schemas").iterdir())


def test_get_resource_dir_prefers_bundled_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-UNIT-02 (bundled): wheel `_bundled/` directory takes precedence over repo fallback."""
    bundled_schemas = tmp_path / "_bundled" / "schemas"
    bundled_schemas.mkdir(parents=True)
    monkeypatch.setattr(importlib_resources, "files", lambda _pkg: tmp_path)

    resolved = get_resource_dir("schemas")
    assert resolved == bundled_schemas.resolve()


def test_pyproject_dependencies_are_bounded_to_tested_versions() -> None:
    """Finding 10: runtime deps are bounded; tokenizers is pinned exactly."""
    import tomllib

    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    deps = data["project"]["dependencies"]
    extra = data["project"]["optional-dependencies"]["sidecar"]
    expected = {
        "jsonschema": "jsonschema>=4.26.0,<4.27",
        "PyYAML": "PyYAML>=6.0.4,<6.1",
        "httpx": "httpx>=0.29.0,<0.30",
    }
    assert sorted(deps) == sorted(expected.values())
    assert sorted(extra) == sorted(
        [
            "onnxruntime>=1.32.0,<1.33",
            "tokenizers==0.23.3",
            "starlette>=1.10.0,<1.11",
            "uvicorn>=0.55.0,<0.56",
            "anyio>=4.16.0,<4.17",
            "numpy>=2.5.5,<2.6",
        ]
    )
    for spec in [*deps, *extra]:
        assert "==" in spec or "<" in spec, spec  # no open-ended upper bound


def test_resolved_policy_dataclasses_have_no_defaults_and_are_keyword_only() -> None:
    """Finding 8: every Resolved*/ResolvedPolicy field is required and keyword-only."""
    import dataclasses

    from inguard import _types

    names = [
        "SeverityActions",
        "ResolvedL0Config",
        "ResolvedNormalizeConfig",
        "ResolvedSecretsConfig",
        "ResolvedL1Config",
        "ResolvedL2Config",
        "ResolvedSpanConfig",
        "PolicyUrlConfig",
        "ResolvedOutputConfig",
        "ResolvedAuditConfig",
        "ResolvedPolicy",
    ]
    for name in names:
        cls = getattr(_types, name)
        for f in dataclasses.fields(cls):
            assert f.default is dataclasses.MISSING, f"{name}.{f.name}"
            assert f.default_factory is dataclasses.MISSING, f"{name}.{f.name}"
            assert f.kw_only is True, f"{name}.{f.name}"
        with pytest.raises(TypeError):
            cls()
    with pytest.raises(TypeError):
        _types.ResolvedL1Config(packs=())  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        _types.PolicyUrlConfig(("https",), ())  # type: ignore[misc]
