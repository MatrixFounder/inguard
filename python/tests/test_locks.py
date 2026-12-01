"""Offline lock test (Task 002-24, WI-7; AC-1.1, AC-1.4, AC-1.5, AC-1.8).

Scope. The test reads the committed lock files and `pyproject.toml` only. It needs no network
and adds no runtime dependency (`packaging` is installed with pytest). It checks:

* the lock set is exactly the nine expected files;
* every entry of every lock has at least one `--hash=sha256:` line, read the way pip reads the
  file (`join_lines`, then `ignore_comments`): a commented-out hash is not a hash;
* every `pyproject.toml` dependency of a closure lock's requirement set is present in the lock;
* in the locks of inguard closures, every pin of a package named in `pyproject.toml` satisfies its
  specifier (the tool locks `checkov.lock` and `pip-audit.lock` get the hash check only, AC-1.5
  amended 2026-12-01: their closures can pin a shared package outside inguard's bounds);
* the audit manifest of each generated lock agrees with its hash lines, and the aarch64 wheels of
  `onnxruntime` and `tokenizers` are present where AC-1.1 requires them;
* the certifi floor (AC-1.8) in the lock pins and the `pyproject.toml` declaration.

Closure and platform correctness are NOT checked here (AC-1.6): they are enforced at install time
in CI by `pip install --require-hashes --only-binary=:all:`, which refuses a missing dependency, an
unlisted file and a wheel for another platform.

Rule tests: every rule has a mutant test that feeds a broken lock text to the same checker and
expects a violation, so removing a rule makes its mutant test fail.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import re
import tomllib

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from packaging.version import Version
import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]

# Locks of inguard closures: pins of packages named in pyproject.toml must satisfy its specifiers.
INGUARD_LOCKS = [
    "docker/requirements-sidecar.lock",
    "docker/requirements-build.lock",
    "ci/locks/dev-cp312.lock",
    "ci/locks/dev-cp314.lock",
    "ci/locks/core-cp312.lock",
    "ci/locks/core-cp314.lock",
]
TOOL_LOCKS = ["ci/locks/pip-audit.lock", "ci/locks/checkov.lock"]
HAND_LOCKS = ["scripts/requirements-pip.lock"]
EXPECTED_LOCKS = [*INGUARD_LOCKS, *TOOL_LOCKS, *HAND_LOCKS]
# Generated locks carry the `# <sha256> <filename>` manifest after each entry.
GENERATED_LOCKS = [*INGUARD_LOCKS, *TOOL_LOCKS]
CERTIFI_FLOOR = Version("2026.10.18")

ENTRY_RE = re.compile(r"^(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)==(?P<version>\S+)(?P<rest>.*)$")
HASH_RE = re.compile(r"--hash=sha256:([0-9a-f]{64})")
MANIFEST_RE = re.compile(r"^#\s+([0-9a-f]{64})\s+(\S+\.whl)\s*$")


@dataclass
class Entry:
    name: str
    version: str
    hashes: list[str]
    manifest: dict[str, str] = field(default_factory=dict)  # sha256 -> wheel filename


COMMENT_RE = re.compile(r"(^|\s+)#.*$")


def parse_lock(text: str) -> list[Entry]:
    """Parse a hash-pinned requirements file the way pip reads it (`join_lines`, then
    `ignore_comments`): a line ending in a backslash continues; a full-line comment ends a
    pending entry without adding text; the comment pattern is stripped from each joined entry, so a
    commented-out hash line is not a hash. Full-line `# <sha256> <filename>` comments after an
    entry are kept as its audit manifest."""
    entries: list[Entry] = []
    pending: list[str] = []

    def finish() -> None:
        joined = COMMENT_RE.sub("", " ".join(pending)).strip()
        pending.clear()
        if joined:
            entries.append(_entry(joined))

    for raw in text.splitlines():
        stripped = raw.strip()
        if stripped.startswith("#"):
            if pending:
                finish()
            found = MANIFEST_RE.match(stripped)
            if found and entries:
                entries[-1].manifest[found.group(1)] = found.group(2)
        elif stripped.endswith("\\"):
            pending.append(stripped[:-1])
        else:
            pending.append(stripped)
            finish()
    assert not pending, "lock ends inside a continuation line"
    return entries


def _entry(joined: str) -> Entry:
    found = ENTRY_RE.match(joined.strip())
    assert found, f"unparseable lock line: {joined!r}"
    return Entry(found["name"], found["version"], HASH_RE.findall(found["rest"]))


def hash_violations(entries: list[Entry]) -> list[str]:
    return [f"{e.name}=={e.version}: no --hash=sha256 line" for e in entries if not e.hashes]


def manifest_violations(entries: list[Entry]) -> list[str]:
    bad = []
    for e in entries:
        if set(e.manifest) != set(e.hashes):
            bad.append(f"{e.name}=={e.version}: hash lines and manifest disagree")
    return bad


def pyproject_specifiers() -> dict[str, Requirement]:
    """Every package named in pyproject.toml (dependencies, extras, build-system) by name."""
    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    specs = [
        *data["project"]["dependencies"],
        *(s for extra in data["project"]["optional-dependencies"].values() for s in extra),
        *data["build-system"]["requires"],
    ]
    return {canonicalize_name(Requirement(s).name): Requirement(s) for s in specs}


def bound_violations(entries: list[Entry], specs: dict[str, Requirement]) -> list[str]:
    bad = []
    for e in entries:
        req = specs.get(canonicalize_name(e.name))
        if req is not None and not req.specifier.contains(e.version, prereleases=True):
            bad.append(f"{e.name}=={e.version} outside pyproject bound {req.specifier}")
    return bad


def certifi_violations(entries: list[Entry]) -> list[str]:
    return [
        f"certifi=={e.version} below the floor {CERTIFI_FLOOR}"
        for e in entries
        if canonicalize_name(e.name) == "certifi" and Version(e.version) < CERTIFI_FLOOR
    ]


def aarch64_violations(entries: list[Entry], names: tuple[str, ...]) -> list[str]:
    bad = []
    for name in names:
        found = [e for e in entries if canonicalize_name(e.name) == name]
        if not found:
            bad.append(f"{name}: not locked")
            continue
        has = any(
            "aarch64" in filename and digest in e.hashes
            for e in found
            for digest, filename in e.manifest.items()
        )
        if not has:
            bad.append(f"{name}: no aarch64 wheel hash")
    return bad


def load(rel: str) -> list[Entry]:
    return parse_lock((REPO_ROOT / rel).read_text(encoding="utf-8"))


# --- the committed locks -----------------------------------------------------------------------


def test_every_expected_lock_exists_and_no_lock_is_unlisted() -> None:
    found = sorted(
        [
            *(p.relative_to(REPO_ROOT).as_posix() for p in (REPO_ROOT / "docker").glob("requirements-*.lock")),
            *(p.relative_to(REPO_ROOT).as_posix() for p in (REPO_ROOT / "ci/locks").glob("*.lock")),
            *HAND_LOCKS,
        ]
    )
    assert found == sorted(EXPECTED_LOCKS)


@pytest.mark.parametrize("rel", EXPECTED_LOCKS)
def test_every_entry_has_a_hash(rel: str) -> None:
    """TC-UNIT-01 (AC-1.5): every entry of every lock carries at least one sha256 hash."""
    entries = load(rel)
    assert entries, rel
    assert hash_violations(entries) == []


@pytest.mark.parametrize("rel", INGUARD_LOCKS)
def test_pins_satisfy_pyproject_specifiers(rel: str) -> None:
    """TC-UNIT-01 (AC-1.5): pins of packages named in pyproject.toml stay within their bounds."""
    assert bound_violations(load(rel), pyproject_specifiers()) == []


def required_names(rel: str) -> set[str]:
    """Packages a closure lock must hold: the pyproject requirements it was generated for."""
    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    extras = data["optional-dependencies"]
    if rel == "docker/requirements-build.lock":
        return {"build", "hatchling"}
    specs = list(data["dependencies"])
    if rel == "docker/requirements-sidecar.lock":
        specs += extras["sidecar"]
    elif rel.startswith("ci/locks/dev-"):
        specs += extras["sidecar"] + extras["dev"]
    return {canonicalize_name(Requirement(s).name) for s in specs}


def missing_packages(rel: str, entries: list[Entry]) -> list[str]:
    locked = {canonicalize_name(e.name) for e in entries}
    return sorted(required_names(rel) - locked)


@pytest.mark.parametrize("rel", INGUARD_LOCKS)
def test_every_pyproject_package_is_locked(rel: str) -> None:
    """Each pyproject.toml dependency of the lock's requirement set is present (certifi too)."""
    assert "certifi" in required_names(rel) or rel.endswith("build.lock")
    assert missing_packages(rel, load(rel)) == []


@pytest.mark.parametrize("rel", GENERATED_LOCKS)
def test_manifest_agrees_with_hash_lines(rel: str) -> None:
    assert manifest_violations(load(rel)) == []


@pytest.mark.parametrize("rel", ["ci/locks/dev-cp312.lock", "docker/requirements-sidecar.lock"])
def test_aarch64_wheels_for_onnxruntime_and_tokenizers(rel: str) -> None:
    """TC-UNIT-03 (AC-1.1)."""
    assert aarch64_violations(load(rel), ("onnxruntime", "tokenizers")) == []


@pytest.mark.parametrize("rel", GENERATED_LOCKS)
def test_certifi_at_or_above_floor(rel: str) -> None:
    """AC-1.8: every lock that holds certifi pins a release at or above 2026.10.18."""
    assert certifi_violations(load(rel)) == []


def test_pip_bootstrap_lock_pins_pip_with_one_hash() -> None:
    entries = load("scripts/requirements-pip.lock")
    assert [(e.name, e.version) for e in entries] == [("pip", "26.3")]
    assert len(entries[0].hashes) == 1


def test_pyproject_declares_certifi_floor() -> None:
    """TC-UNIT-02 (AC-1.8): the floor is declared and carries no upper bound."""
    req = pyproject_specifiers()["certifi"]
    assert str(req.specifier) == ">=2026.10.18"


# --- mutants: each rule fails when its input is broken ------------------------------------------

SAMPLE = (
    "# header\n"
    "httpx==0.29.0 \\\n"
    f"    --hash=sha256:{'a' * 64} \\\n"
    f"    --hash=sha256:{'b' * 64}\n"
    f"# {'a' * 64} httpx-0.29.0-py3-none-any.whl\n"
    f"# {'b' * 64} httpx-0.29.0-py3-none-manylinux_2_28_aarch64.whl\n"
    "certifi==2026.11.20 \\\n"
    f"    --hash=sha256:{'c' * 64}\n"
    f"# {'c' * 64} certifi-2026.11.20-py3-none-any.whl\n"
)


def test_sample_is_clean() -> None:
    entries = parse_lock(SAMPLE)
    assert [e.name for e in entries] == ["httpx", "certifi"]
    assert hash_violations(entries) == []
    assert manifest_violations(entries) == []
    assert bound_violations(entries, pyproject_specifiers()) == []
    assert certifi_violations(entries) == []


def test_mutant_hash_line_removed_is_caught() -> None:
    mutated = SAMPLE.replace(f"    --hash=sha256:{'c' * 64}\n", "")
    assert hash_violations(parse_lock(mutated)) == ["certifi==2026.11.20: no --hash=sha256 line"]


def test_mutant_one_of_two_hashes_removed_is_caught_by_manifest() -> None:
    mutated = SAMPLE.replace(f" \\\n    --hash=sha256:{'b' * 64}", "")
    assert manifest_violations(parse_lock(mutated)) != []


def test_mutant_pin_moved_outside_bound_is_caught() -> None:
    mutated = SAMPLE.replace("httpx==0.29.0", "httpx==0.30.0")
    assert bound_violations(parse_lock(mutated), pyproject_specifiers()) != []
    mutated = SAMPLE.replace("httpx==0.29.0", "httpx==0.28.1")
    assert bound_violations(parse_lock(mutated), pyproject_specifiers()) != []


def test_mutant_certifi_below_floor_is_caught() -> None:
    mutated = SAMPLE.replace("certifi==2026.11.20", "certifi==2026.9.1")
    assert certifi_violations(parse_lock(mutated)) != []
    assert bound_violations(parse_lock(mutated), pyproject_specifiers()) != []


def test_mutant_missing_aarch64_wheel_is_caught() -> None:
    entries = parse_lock(SAMPLE.replace("httpx", "tokenizers"))
    assert aarch64_violations(entries, ("tokenizers",)) == []
    stripped = parse_lock(
        SAMPLE.replace("httpx", "tokenizers").replace("manylinux_2_28_aarch64", "manylinux_2_28_x86_64")
    )
    assert aarch64_violations(stripped, ("tokenizers",)) != []


def lock_violations(rel: str, entries: list[Entry]) -> list[str]:
    """Checks one lock gets: hashes always; bounds only for inguard closures (AC-1.5)."""
    found = hash_violations(entries)
    if rel in INGUARD_LOCKS:
        found += bound_violations(entries, pyproject_specifiers())
    return found


def test_tool_locks_are_exempt_from_the_bound_check_only() -> None:
    out_of_bound = parse_lock(SAMPLE.replace("httpx==0.29.0", "httpx==0.30.0"))
    assert lock_violations("ci/locks/checkov.lock", out_of_bound) == []
    assert lock_violations("ci/locks/pip-audit.lock", out_of_bound) == []
    assert lock_violations("ci/locks/dev-cp312.lock", out_of_bound) != []
    no_hash = parse_lock(SAMPLE.replace(f"    --hash=sha256:{'c' * 64}\n", ""))
    assert lock_violations("ci/locks/checkov.lock", no_hash) != []


def test_mutant_package_removed_is_caught() -> None:
    entries = [e for e in load("ci/locks/dev-cp314.lock") if e.name != "onnxruntime"]
    assert missing_packages("ci/locks/dev-cp314.lock", entries) == ["onnxruntime"]


# Comment handling follows pip: a commented-out hash is not a hash (mutants M23, M24, M25).
def test_mutant_m23_hash_commented_out_on_continuation_line() -> None:
    mutated = f"anyio==4.16.0 \\\n#   --hash=sha256:{'a' * 64}\n"
    assert hash_violations(parse_lock(mutated)) == ["anyio==4.16.0: no --hash=sha256 line"]


def test_mutant_m24_hash_after_trailing_comment() -> None:
    mutated = f"anyio==4.16.0  # --hash=sha256:{'a' * 64}\n"
    assert hash_violations(parse_lock(mutated)) == ["anyio==4.16.0: no --hash=sha256 line"]
    joined = f"anyio==4.16.0 # note \\\n    --hash=sha256:{'a' * 64}\n"
    assert hash_violations(parse_lock(joined)) != []


def test_mutant_m25_hand_lock_hash_in_comment() -> None:
    mutated = f"pip==26.3 # --hash=sha256:{'a' * 64}\n"
    assert hash_violations(parse_lock(mutated)) == ["pip==26.3: no --hash=sha256 line"]
    clean = f"pip==26.3 --hash=sha256:{'a' * 64}\n"
    assert hash_violations(parse_lock(clean)) == []
