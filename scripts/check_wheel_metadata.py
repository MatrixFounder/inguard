#!/usr/bin/env python3
"""Compare a built wheel's ``Requires-Dist`` with ``pyproject.toml`` (Task 002-25, AC-1.7).

The install smoke installs the wheel with ``--no-deps`` from hash locks, so it no longer
exercises dependency resolution. This check replaces that coverage: the dependency lists
(base and every extra) that the wheel advertises must equal the lists in ``pyproject.toml``,
including floors such as ``certifi>=2026.10.18``.

Standard library only (``tomllib``, ``email``, ``zipfile``), so any interpreter >= 3.12 runs it.

CLI: ``check_wheel_metadata.py <wheel> [pyproject.toml]`` (default: ``pyproject.toml`` next to
``scripts/``). Exit 0 equal, 1 difference, 2 unusable input.
"""

from __future__ import annotations

import re
import sys
import tomllib
import zipfile
from email.parser import Parser
from pathlib import Path

_REQ = re.compile(
    r"^\s*(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[(?P<extras>[^\]]*)\])?\s*"
    r"(?P<spec>[^;]*?)\s*(?:;\s*(?P<marker>.*?))?\s*$"
)
_EXTRA = re.compile(r"""extra\s*==\s*(["'])(?P<extra>[^"']+)\1""")

# (name, extras-of-the-requirement, specifiers, other-marker, extra-group or "")
Entry = tuple[str, tuple[str, ...], tuple[str, ...], str, str]


def _canon_name(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _strip_parens(marker: str) -> str:
    """Drop parentheses that enclose the whole marker (hatchling writes `(m) and extra == 'x'`)."""
    marker = marker.strip()
    while marker.startswith("(") and marker.endswith(")"):
        depth = 0
        for i, ch in enumerate(marker):
            depth += (ch == "(") - (ch == ")")
            if depth == 0 and i < len(marker) - 1:
                return marker  # the first group closes early: `(a) and (b)`
        marker = marker[1:-1].strip()
    return marker


def _parse(requirement: str) -> Entry:
    m = _REQ.match(requirement)
    if m is None:
        raise ValueError(f"unparsable requirement: {requirement!r}")
    marker = m.group("marker") or ""
    extra = ""
    em = _EXTRA.search(marker)
    if em is not None:
        extra = _canon_name(em.group("extra"))
        marker = (marker[: em.start()] + marker[em.end() :]).strip()
        marker = re.sub(r"^(and|or)\s+|\s+(and|or)$", "", marker).strip()
        marker = re.sub(r"^\(\s*\)$", "", marker)
    marker = _strip_parens(marker)
    marker = re.sub(r"\s+", " ", marker.replace("'", '"')).strip()
    specs = tuple(sorted(s.strip().replace(" ", "") for s in m.group("spec").split(",") if s.strip()))
    req_extras = tuple(sorted(_canon_name(e) for e in (m.group("extras") or "").split(",") if e.strip()))
    return (_canon_name(m.group("name")), req_extras, specs, marker, extra)


def _fmt(entry: Entry) -> str:
    name, req_extras, specs, marker, extra = entry
    text = name + (f"[{','.join(req_extras)}]" if req_extras else "") + ",".join(specs)
    where = f"extra {extra}" if extra else "base"
    return f"{text} ({where}{'; ' + marker if marker else ''})"


def _from_metadata(metadata_text: str) -> tuple[list[Entry], set[str]]:
    msg = Parser().parsestr(metadata_text)
    parsed = [_parse(v) for v in msg.get_all("Requires-Dist") or []]
    provided = {_canon_name(v) for v in msg.get_all("Provides-Extra") or []}
    return parsed, provided


def _from_pyproject(pyproject_text: str) -> tuple[list[Entry], set[str]]:
    project = tomllib.loads(pyproject_text).get("project", {})
    entries = [_parse(r) for r in project.get("dependencies", [])]
    extras = project.get("optional-dependencies", {})
    for group, reqs in extras.items():
        for r in reqs:
            name, req_extras, specs, marker, _ = _parse(r)
            entries.append((name, req_extras, specs, marker, _canon_name(group)))
    return entries, {_canon_name(g) for g in extras}


def compare(metadata_text: str, pyproject_text: str) -> list[str]:
    """Differences between wheel ``METADATA`` and ``pyproject.toml`` dependency lists."""
    wheel_list, wheel_extras = _from_metadata(metadata_text)
    declared_list, declared_extras = _from_pyproject(pyproject_text)
    wheel, declared = set(wheel_list), set(declared_list)
    diffs = [f"duplicate Requires-Dist in the wheel METADATA: {_fmt(e)}" for e in sorted(e for e in wheel if wheel_list.count(e) > 1)]
    diffs += [f"duplicate dependency in pyproject.toml: {_fmt(e)}" for e in sorted(e for e in declared if declared_list.count(e) > 1)]
    diffs += [f"missing from the wheel METADATA: {_fmt(e)}" for e in sorted(declared - wheel)]
    diffs += [f"not declared in pyproject.toml: {_fmt(e)}" for e in sorted(wheel - declared)]
    diffs += [f"extra {e!r} missing from Provides-Extra" for e in sorted(declared_extras - wheel_extras)]
    diffs += [f"Provides-Extra {e!r} not declared in pyproject.toml" for e in sorted(wheel_extras - declared_extras)]
    return diffs


def _wheel_metadata(wheel: Path) -> str:
    with zipfile.ZipFile(wheel) as zf:
        names = [n for n in zf.namelist() if re.fullmatch(r"[^/]+\.dist-info/METADATA", n)]
        if len(names) != 1:
            raise ValueError(f"expected exactly one .dist-info/METADATA in {wheel}, got {names}")
        return zf.read(names[0]).decode("utf-8")


def main(argv: list[str]) -> int:
    if len(argv) not in (2, 3):
        print("usage: check_wheel_metadata.py <wheel> [pyproject.toml]", file=sys.stderr)
        return 2
    pyproject = Path(argv[2]) if len(argv) == 3 else Path(__file__).resolve().parent.parent / "pyproject.toml"
    try:
        metadata = _wheel_metadata(Path(argv[1]))
        diffs = compare(metadata, pyproject.read_text(encoding="utf-8"))
    except (OSError, ValueError, zipfile.BadZipFile, tomllib.TOMLDecodeError) as exc:
        print(f"check_wheel_metadata: {exc}", file=sys.stderr)
        return 2
    for d in diffs:
        print(f"check_wheel_metadata: {d}", file=sys.stderr)
    if diffs:
        return 1
    print("check_wheel_metadata: wheel Requires-Dist equals pyproject.toml")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
