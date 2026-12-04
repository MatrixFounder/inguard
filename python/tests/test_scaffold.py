"""Scaffold tests for Python package import and `_resources` resolution."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from importlib import resources as importlib_resources
from pathlib import Path

import pytest

import inguard
from inguard._resources import ResourceDirName, get_resource_dir, resolve_resource_path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_package_metadata_and_root_exports() -> None:
    """TC-E2E-01 (Python): root package exports metadata and resource resolvers."""
    assert inguard.PACKAGE_NAME == "inguard"
    assert inguard.PACKAGE_VERSION == "0.3.0"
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


# The one dependency without an upper bound (AC-1.8): an upper bound would block CA bundle
# updates, which are the purpose of the floor (orchestrator decision M-5, 2026-12-01).
LOWER_BOUND_ONLY = {
    "certifi": "an upper bound would block CA bundle updates, the purpose of the 2026.10.18 floor",
}


def test_pyproject_dependencies_are_bounded_to_tested_versions() -> None:
    """Finding 10: runtime deps are bounded; tokenizers is pinned exactly; certifi is floor-only."""
    import tomllib

    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    deps = data["project"]["dependencies"]
    extra = data["project"]["optional-dependencies"]["sidecar"]
    expected = {
        "jsonschema": "jsonschema>=4.26.0,<4.27",
        "PyYAML": "PyYAML>=6.0.4,<6.1",
        "httpx": "httpx>=0.29.0,<0.30",
        "certifi": "certifi>=2026.10.18",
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
    dev = data["project"]["optional-dependencies"]["dev"]
    assert sorted(dev) == sorted(
        ["pytest>=9.2.0,<9.3", "pytest-asyncio>=0.24.0,<1.6", "build>=1.2.0,<1.7"]
    )
    for spec in [*deps, *extra, *dev]:
        name = re.split(r"[<>=!~\[ ]", spec, maxsplit=1)[0]
        if name in LOWER_BOUND_ONLY:
            continue
        assert "==" in spec or "<" in spec, spec  # no open-ended upper bound
    certifi = [spec for spec in deps if spec.startswith("certifi")]
    assert certifi == ["certifi>=2026.10.18"]
    assert ">=" in certifi[0] and "<" not in certifi[0] and "==" not in certifi[0]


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


_OLD_NAME = "fix" + "tures"  # built in pieces so this file never matches its own scan
_STALE_NEEDLES = (
    "tests/" + _OLD_NAME,
    "from " + _OLD_NAME + ".",
    "from " + _OLD_NAME + " import",
    "import " + _OLD_NAME,
    "'tests', '" + _OLD_NAME + "'",
    '"tests", "' + _OLD_NAME + '"',
)
_CACHE_HINT = "it also holds `__pycache__`: delete that cache directory once the source is moved"


def _is_cache_only(directory: Path) -> bool:
    """True when `directory` holds nothing but `__pycache__` directories (ignored bytecode)."""
    for child in directory.iterdir():
        if child.name != "__pycache__" or not child.is_dir() or child.is_symlink():
            return False
    return True


def _old_name_entries(tests_dir: Path) -> list[str]:
    found: list[str] = []
    for p in tests_dir.rglob("*"):
        rel = p.relative_to(tests_dir)
        if "__pycache__" in rel.parts or p.name not in {_OLD_NAME, _OLD_NAME + ".py"}:
            continue
        if p.is_dir() and not p.is_symlink() and _is_cache_only(p):
            continue  # ignored bytecode left behind by a checkout that deleted the tracked files
        found.append(str(rel))
    return found


def _offender_message(tests_dir: Path, offenders: list[str]) -> str:
    parts = []
    for rel in offenders:
        path = tests_dir / rel
        note = ""
        if path.is_dir() and any(c.name == "__pycache__" for c in path.iterdir()):
            note = " (" + _CACHE_HINT + ")"
        parts.append(f"`python/tests/{rel}`{note}")
    return (
        "the old test package name is back at " + ", ".join(parts)
        + ": rename it to `synthetic`; delete it only if it holds no source (PyPI collision, WI-5)"
    )


def test_no_fixtures_package_under_python_tests() -> None:
    """Task 002-19 TC-UNIT-01 (AC-14.6): the test package is `synthetic`; no `fixtures` package or module remains."""
    tests_dir = REPO_ROOT / "python" / "tests"
    assert (tests_dir / "synthetic" / "make_synthetic_onnx.py").is_file()
    offenders = _old_name_entries(tests_dir)
    assert offenders == [], _offender_message(tests_dir, offenders)


def test_old_package_name_check_ignores_only_leftover_bytecode(tmp_path: Path) -> None:
    """Task 002-19 TC-UNIT-01: a `fixtures/` directory holding only `__pycache__` passes; real files fail."""
    (tmp_path / _OLD_NAME / "__pycache__").mkdir(parents=True)
    (tmp_path / _OLD_NAME / "__pycache__" / "x.pyc").write_bytes(b"")
    assert _old_name_entries(tmp_path) == []
    (tmp_path / _OLD_NAME / "__init__.py").write_text("", encoding="utf-8")
    assert _old_name_entries(tmp_path) == [_OLD_NAME]
    shutil.rmtree(tmp_path / _OLD_NAME)
    (tmp_path / (_OLD_NAME + ".py")).write_text("", encoding="utf-8")
    assert _old_name_entries(tmp_path) == [_OLD_NAME + ".py"]
    (tmp_path / (_OLD_NAME + ".py")).unlink()
    (tmp_path / "synthetic" / _OLD_NAME).mkdir(parents=True)
    (tmp_path / "synthetic" / _OLD_NAME / "m.py").write_text("", encoding="utf-8")
    assert _old_name_entries(tmp_path) == ["synthetic/" + _OLD_NAME]


def _git_toplevel_is(root: Path) -> bool:
    try:
        top = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"], cwd=root, check=True, capture_output=True, timeout=30
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return os.path.realpath(os.fsdecode(top).strip()) == os.path.realpath(root)


def _scan_files(root: Path, use_git: bool | None = None) -> list[Path]:
    """Files outside `docs/`: tracked plus untracked-not-ignored via git when `root` is a git top level, else a pruned walk."""
    if use_git is None:
        use_git = _git_toplevel_is(root)
    if use_git:
        out = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=root, check=True, capture_output=True, timeout=30,
        ).stdout
        names = sorted({os.fsdecode(n) for n in out.split(b"\0") if n})
    else:
        names = []
        skip = {"node_modules", ".venv", "__pycache__", "dist", ".git"}
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in skip]
            names.extend(str((Path(dirpath) / f).relative_to(root)) for f in filenames)
    return [root / n for n in names if n.split("/")[0] != "docs" and (root / n).is_file()]


def _stale_references(root: Path, use_git: bool | None = None) -> tuple[list[str], list[str]]:
    scanned: list[str] = []
    stale: list[str] = []
    for p in _scan_files(root, use_git):
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        rel = str(p.relative_to(root))
        scanned.append(rel)
        if any(n in text for n in _STALE_NEEDLES):
            stale.append(rel)
    return scanned, stale


def test_no_stale_fixtures_path_reference() -> None:
    """Task 002-19 TC-UNIT-02: no tracked file outside `docs/` names the old package path or imports it."""
    scanned, stale = _stale_references(REPO_ROOT)
    assert ".github/workflows/ci.yml" in scanned and "docker/test-sidecar-container.sh" in scanned
    assert "pyproject.toml" in scanned
    assert stale == []


@pytest.mark.parametrize("use_git", [False, True])
def test_stale_reference_scan_kills_mutants(tmp_path: Path, use_git: bool) -> None:
    """Task 002-19 TC-UNIT-02: the scan reports each shape of old-path reference, anywhere outside `docs/`.

    Both branches: the pruned walk, and `git ls-files` in a throwaway repo (files stay untracked).
    """
    if use_git:
        try:
            subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True, capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            pytest.skip("git unavailable")
        assert _git_toplevel_is(tmp_path)
    mutants = {
        "pyproject.toml": 'pythonpath = ["python/tests/' + _OLD_NAME + '"]\n',
        "ci/.AGENTS.md": "see python/tests/" + _OLD_NAME + "\n",
        "package.json": '{"scripts": {"t": "PYTHONPATH=python/tests/' + _OLD_NAME + ' x"}}\n',
        "a.py": "from " + _OLD_NAME + " import make_synthetic_onnx\n",
        "b.sh": 'PYTHONPATH="tests/' + _OLD_NAME + '" x\n',
        "c.mjs": "path.join(PY_DIR, 'tests', '" + _OLD_NAME + "')\n",
    }
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "note.md").write_text("python/tests/" + _OLD_NAME + "\n", encoding="utf-8")
    for rel, body in mutants.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(body, encoding="utf-8")
    (tmp_path / "ok.md").write_text("valid and invalid " + _OLD_NAME + " in a title\n", encoding="utf-8")
    scanned, stale = _stale_references(tmp_path)
    assert sorted(stale) == sorted(mutants)
    assert "ok.md" in scanned and "docs/note.md" not in scanned
    if use_git:
        raw = os.fsencode(str(tmp_path)) + b"/odd\xffname.txt"
        try:
            with open(raw, "wb") as fh:
                fh.write(b"python/tests/" + _OLD_NAME.encode() + b"\n")
        except OSError:
            return  # filesystem refuses non-UTF-8 names
        _, stale2 = _stale_references(tmp_path, use_git=True)
        assert os.fsdecode(b"odd\xffname.txt") in stale2
