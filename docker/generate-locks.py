#!/usr/bin/env python3
"""Generate every hash-locked requirements file of the project (Tasks 001-25, 002-24).

Run with the project venv (never a global interpreter):  .venv/bin/python docker/generate-locks.py
Needs network access to PyPI. Writes the eight locks of TARGETS (ARCHITECTURE section 10.2):

  docker/requirements-sidecar.lock  cp312, linux x86_64 + aarch64  inguard[sidecar] runtime closure
                                    (consumers: sidecar image runtime; gate 6 `.[sidecar]` env)
  docker/requirements-build.lock    pure Python (any)              build + hatchling closure
                                    (consumers: image builder; sdist smoke; --no-build-isolation)
  ci/locks/dev-cp312.lock           cp312, linux x86_64 + aarch64  `.[sidecar,dev]`
                                    (consumers: gates 2, 3, 5, 8; arm64 job)
  ci/locks/dev-cp314.lock           cp314, linux x86_64            `.[sidecar,dev]`
                                    (consumers: Python 3.14 entries of gates 3 and 5)
  ci/locks/core-cp312.lock          cp312, linux x86_64            core `.` closure
  ci/locks/core-cp314.lock          cp314, linux x86_64            core `.` closure
                                    (consumers: gate 4; base sdist smoke)
  ci/locks/pip-audit.lock           cp312, linux x86_64            pip-audit and its closure (gate 6)
  ci/locks/checkov.lock             cp312, linux x86_64            checkov and its closure (gate 9)

`scripts/requirements-pip.lock` (the pip bootstrap) stays hand-pinned and is not written here.

How a lock is made. For each architecture of a target, `pip install --dry-run --report` resolves
the closure with the target interpreter version, ABI and platform tags (no wheel is installed or
kept). pip evaluates environment markers on the HOST by default, so the pip call runs through a shim
that replaces the marker environment with the target one (Linux, the target CPython, the target
machine). The report gives name and version per package; versions must agree across the
architectures of one target (the script fails otherwise). The PyPI JSON API then supplies every
wheel file of that exact release whose tags are compatible with the target (all manylinux tags up to
glibc 2.39 of one architecture, abi3 and pure-Python wheels), so the lock holds every file hash an
installer on that platform can choose, not just the file pip picked here. Each entry is followed by
comment lines `# <sha256> <filename>` (an audit manifest; pip ignores comments).

Minimum release age (ARCHITECTURE section 10.2): the script fails when the newest selected file of
any pinned release was uploaded less than MIN_AGE_DAYS days ago. The fix is to pin the previous
release: add `name==version` to CONSTRAINTS (all locks) or, for a tool, to its requirement. Inguard
closures resolve inside the pyproject.toml bounds because the bounds are part of the requirement
list; when a bound admits only a young release, AGE_EXCEPTIONS names it with the reason and the
expected newest upload time of its files. The run fails when a file of that pin is newer than that
time, once the pin is itself MIN_AGE_DAYS old (remove the exception then), and when an exception
is not resolved in any lock (stale after a bound change). No file is written unless all eight
locks pass.

Pins in BUILD_TOOLS, TOOL_REQUIREMENTS and CONSTRAINTS are the single place to bump toolchains.
Sdist exception: a package with no wheel for a target cannot be locked under `--only-binary=:all:`;
none exists today (pip fails resolution), so no exception code is carried.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.error
import urllib.request

from packaging import tags as pkg_tags
from packaging.utils import canonicalize_name, parse_wheel_filename

REPO = Path(__file__).resolve().parent.parent
MIN_AGE_DAYS = 7
BUILD_TOOLS = ("build==1.6.1", "hatchling==1.33.0")
TOOL_REQUIREMENTS = {"pip-audit": ("pip-audit==2.10.1",), "checkov": ("checkov==3.4.7",)}
# `name==version` pins (all locks) that hold a package back from a release younger than
# MIN_AGE_DAYS. Dated 2026-12-01; drop an entry once its newer release has aged.
CONSTRAINTS = (
    "filelock==4.3.1",  # 4.3.2 uploaded 2026-11-27
    "httpcore2==2.16.2",  # 2.17.0 uploaded 2026-11-30
    "httpx2==2.16.2",  # 2.17.0 uploaded 2026-11-30
    "huggingface-hub==2.4.0",  # 2.5.0 uploaded 2026-11-26
    "cyclonedx-python-lib==11.12.0",  # 11.13.0 (2026-11-26) and 11.14.0 (2026-11-30)
    "platformdirs==4.14.8",  # 4.14.9 uploaded 2026-11-27
    "markdown==3.11.3",  # 3.11.4 uploaded 2026-11-25
    "regex==2026.11.23",  # 2026.11.24 .. 2026.11.30 uploaded 2026-11-25..30
)
# Named exceptions to the age rule: the pyproject.toml bound admits no older release, so the
# previous release cannot be pinned (the bound is the tested range, AC-1.4). Each key is an exact
# pin and records the expected newest upload time of its selected files: a newer file fails the
# run, and once the pin is MIN_AGE_DAYS old the run fails until the exception is removed here.
AGE_EXCEPTIONS = {
    "httpx==0.29.0": ("2026-11-26T15:58:35.703131+00:00",
                      "pyproject bound >=0.29.0,<0.30 admits only 0.29.0"),
    "uvicorn==0.55.0": ("2026-11-28T13:03:49.635032+00:00",
                        "pyproject bound >=0.55.0,<0.56 admits only 0.55.0"),
}
GLIBC_MINORS = range(5, 40)  # manylinux_2_5 .. manylinux_2_39 (ubuntu-24.04 runners: glibc 2.39)

# Marker environment replacement for the pip shim (pip evaluates markers on the host otherwise).
SHIM = (
    "import json,sys;from pip._vendor.packaging import markers as m\n"
    "e=json.loads(sys.argv[1]);m.default_environment=lambda:dict(e)\n"
    "t='sys_platform == \"linux\" and platform_system == \"Linux\" and python_version == \"%s\"'\n"
    "if not m.Marker(t % e['python_version']).evaluate():\n"
    "    sys.exit('marker shim has no effect: pip changed how it reads the environment')\n"
    "from pip._internal.cli.main import main;sys.exit(main(sys.argv[2:]))\n"
)


@dataclass(frozen=True)
class Target:
    path: str
    requirements: tuple[str, ...]
    python: str  # "3.12" or "3.14"
    arches: tuple[str, ...]  # () means platform independent (pure Python only)
    description: str


def project_requirements(*extras: str) -> tuple[str, ...]:
    data = tomllib.loads((REPO / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    out = list(data["dependencies"])
    for extra in extras:
        out += data["optional-dependencies"][extra]
    return tuple(out)


def targets() -> list[Target]:
    both = ("x86_64", "aarch64")
    return [
        Target("docker/requirements-sidecar.lock", project_requirements("sidecar"), "3.12", both,
               "runtime closure of inguard[sidecar] (inguard itself excluded)"),
        Target("docker/requirements-build.lock", BUILD_TOOLS, "3.12", (),
               "build toolchain (pure Python): build + hatchling closure"),
        Target("ci/locks/dev-cp312.lock", project_requirements("sidecar", "dev"), "3.12", both,
               "closure of inguard[sidecar,dev] (inguard itself excluded)"),
        Target("ci/locks/dev-cp314.lock", project_requirements("sidecar", "dev"), "3.14",
               ("x86_64",), "closure of inguard[sidecar,dev] (inguard itself excluded)"),
        Target("ci/locks/core-cp312.lock", project_requirements(), "3.12", ("x86_64",),
               "core closure of inguard (inguard itself excluded)"),
        Target("ci/locks/core-cp314.lock", project_requirements(), "3.14", ("x86_64",),
               "core closure of inguard (inguard itself excluded)"),
        Target("ci/locks/pip-audit.lock", TOOL_REQUIREMENTS["pip-audit"], "3.12", ("x86_64",),
               "pip-audit tool closure (gate 6; not an inguard closure)"),
        Target("ci/locks/checkov.lock", TOOL_REQUIREMENTS["checkov"], "3.12", ("x86_64",),
               "checkov tool closure (gate 9; not an inguard closure)"),
    ]


def platform_tags(arch: str) -> list[str]:
    tags = [f"manylinux_2_{m}_{arch}" for m in GLIBC_MINORS]
    tags += [f"manylinux2014_{arch}", f"manylinux2010_{arch}", f"manylinux1_{arch}",
             f"linux_{arch}"]
    return tags


def compatible(python: str, arches: tuple[str, ...]) -> set[pkg_tags.Tag]:
    major, minor = (int(p) for p in python.split("."))
    plats = [p for arch in arches for p in platform_tags(arch)]
    abi = f"cp{major}{minor}"
    found = set(pkg_tags.cpython_tags((major, minor), [abi], plats))
    found |= set(pkg_tags.compatible_tags((major, minor), f"cp{major}{minor}", plats))
    return found


def marker_env(python: str, arch: str) -> dict[str, str]:
    full = f"{python}.0"
    return {
        "implementation_name": "cpython", "implementation_version": full, "os_name": "posix",
        "platform_machine": arch, "platform_python_implementation": "CPython",
        "platform_release": "", "platform_system": "Linux", "platform_version": "",
        "python_full_version": full, "python_version": python, "sys_platform": "linux",
    }


def resolve(target: Target, arch: str) -> dict[str, str]:
    """Names -> versions pip resolves for one architecture of the target (wheels only)."""
    major, minor = target.python.split(".")
    plats = platform_tags(arch) if target.arches else ["any"]
    with tempfile.TemporaryDirectory() as tmp:
        report = Path(tmp) / "report.json"
        cmd = [sys.executable, "-c", SHIM, json.dumps(marker_env(target.python, arch or "x86_64")),
               "install", "--dry-run", "--ignore-installed", "--no-cache-dir",
               "--disable-pip-version-check", "--quiet", "--only-binary=:all:",
               "--target", str(Path(tmp) / "t"), "--report", str(report),
               "--python-version", target.python, "--implementation", "cp",
               "--abi", f"cp{major}{minor}"]
        for plat in plats:
            cmd += ["--platform", plat]
        cons = Path(tmp) / "constraints.txt"
        cons.write_text("\n".join(CONSTRAINTS) + "\n",
                        encoding="utf-8")
        cmd += ["-c", str(cons), *target.requirements]
        subprocess.run(cmd, check=True)
        data = json.loads(report.read_text(encoding="utf-8"))
    return {canonicalize_name(i["metadata"]["name"]): i["metadata"]["version"]
            for i in data["install"]}


_USED_EXCEPTIONS: set[str] = set()
_RELEASES: dict[tuple[str, str], list[dict]] = {}


def release_files(name: str, version: str) -> list[dict]:
    key = (name, version)
    if key not in _RELEASES:
        url = f"https://pypi.org/pypi/{name}/{version}/json"
        for attempt in range(4):  # PyPI occasionally times out; fail only after 4 tries
            try:
                with urllib.request.urlopen(url, timeout=60) as resp:  # noqa: S310 (fixed host)
                    _RELEASES[key] = json.load(resp)["urls"]
                break
            except urllib.error.HTTPError as err:
                if 400 <= err.code < 500 and err.code != 429:
                    raise  # permanent (404 and the like): retrying cannot help
                if attempt == 3:
                    raise
                time.sleep(2 ** attempt)
            except OSError:
                if attempt == 3:
                    raise
                time.sleep(2 ** attempt)
    return _RELEASES[key]


def render(target: Target, packages: dict[str, tuple[str, dict[str, str]]]) -> str:
    where = ("CPython " + target.python + ", "
             + (" + ".join(f"linux {a}" for a in target.arches) if target.arches else "any platform"))
    lines = [
        "# Generated by docker/generate-locks.py - do not edit by hand.",
        "# Install with: pip install --require-hashes --only-binary=:all: -r <file>",
        f"# Target: {where}; {target.description}.",
        "",
    ]
    for name in sorted(packages):
        version, files = packages[name]
        lines.append(f"{name}=={version} \\")
        hashes = sorted(files)
        for i, digest in enumerate(hashes):
            lines.append(f"    --hash=sha256:{digest}" + (" \\" if i < len(hashes) - 1 else ""))
        lines += [f"# {digest} {files[digest]}" for digest in hashes]
    return "\n".join(lines) + "\n"


def build_lock(target: Target) -> tuple[str, list[tuple[str, str, str]]]:
    resolved = [resolve(target, arch) for arch in (target.arches or ("x86_64",))]
    first = resolved[0]
    for other in resolved[1:]:
        # A package present on one architecture only is fine; a differing version is not.
        for name in first.keys() & other.keys():
            if first[name] != other[name]:
                raise SystemExit(f"{target.path}: {name} differs across platforms: "
                                 f"{first[name]} vs {other[name]}")
    merged = {name: ver for res in resolved for name, ver in res.items()}
    wanted = compatible(target.python, target.arches)
    now = datetime.now(timezone.utc)
    packages: dict[str, tuple[str, dict[str, str]]] = {}
    dates: list[tuple[str, str, str]] = []
    young: list[str] = []
    for name, version in sorted(merged.items()):
        files: dict[str, str] = {}
        newest = datetime.min.replace(tzinfo=timezone.utc)
        for item in release_files(name, version):
            if item["packagetype"] != "bdist_wheel" or item.get("yanked"):
                continue
            _, _, _, wheel_tags = parse_wheel_filename(item["filename"])
            if wheel_tags & wanted:
                files[item["digests"]["sha256"]] = item["filename"]
                newest = max(newest, datetime.fromisoformat(item["upload_time_iso_8601"]))
        if not files:
            raise SystemExit(f"{target.path}: no compatible wheel for {name}=={version}")
        pin = f"{name}=={version}"
        is_young = now - newest < timedelta(days=MIN_AGE_DAYS)
        if pin in AGE_EXCEPTIONS:
            expected = datetime.fromisoformat(AGE_EXCEPTIONS[pin][0])
            if newest > expected:
                raise SystemExit(f"{target.path}: {pin} has a file uploaded {newest.isoformat()}, "
                                 f"newer than the age exception ({expected.isoformat()}); "
                                 "review the release and update AGE_EXCEPTIONS")
            if not is_young:
                raise SystemExit(f"{target.path}: the age exception for {pin} is no longer "
                                 f"needed (uploaded {newest:%Y-%m-%d}, over {MIN_AGE_DAYS} days "
                                 "old): remove it from AGE_EXCEPTIONS in docker/generate-locks.py")
            _USED_EXCEPTIONS.add(pin)
            print(f"age exception applied: {pin}")
        elif is_young:
            young.append(f"{pin} (uploaded {newest:%Y-%m-%d})")
        packages[name] = (version, files)
        dates.append((name, version, f"{newest:%Y-%m-%d}"))
    if young:
        raise SystemExit(f"{target.path}: younger than {MIN_AGE_DAYS} days, pin the previous "
                         f"release in CONSTRAINTS: {', '.join(young)}")
    return render(target, packages), dates


def main() -> None:
    built = [(target, *build_lock(target)) for target in targets()]  # all or nothing
    unused = sorted(set(AGE_EXCEPTIONS) - _USED_EXCEPTIONS)
    if unused:
        raise SystemExit(f"AGE_EXCEPTIONS entries not resolved in any lock: {', '.join(unused)}; "
                         "remove them from docker/generate-locks.py (a bound change made them stale)")
    for target, text, dates in built:
        out = REPO / target.path
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"{target.path}: {len(dates)} packages")
        for name, version, day in dates:
            print(f"  {name}=={version} newest file uploaded {day}")


if __name__ == "__main__":
    main()
