"""Unit tests of scripts/check_wheel_metadata.py (Task 002-25, TC-UNIT-02, AC-1.7).

`compare` runs on fixed texts. The METADATA text is written the way hatchling writes it
(sorted specifiers, single-quoted `extra == 'x'` markers, `Provides-Extra` lines).
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("check_wheel_metadata", ROOT / "scripts" / "check_wheel_metadata.py")
assert _spec is not None and _spec.loader is not None
cwm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cwm)

PYPROJECT = """\
[project]
name = "demo"
dependencies = [
    "jsonschema>=4.26.0,<4.27",
    "PyYAML>=6.0.4,<6.1",
    "certifi>=2026.10.18",
]

[project.optional-dependencies]
sidecar = ["onnxruntime>=1.32.0,<1.33", "tokenizers==0.23.3"]
dev = ["pytest>=9.2.0,<9.3"]
"""

METADATA = """\
Metadata-Version: 2.4
Name: demo
Version: 0.1.0
Requires-Python: >=3.12
Provides-Extra: dev
Provides-Extra: sidecar
Requires-Dist: certifi>=2026.10.18
Requires-Dist: jsonschema<4.27,>=4.26.0
Requires-Dist: pyyaml<6.1,>=6.0.4
Provides-Extra: dev
Requires-Dist: pytest<9.3,>=9.2.0; extra == 'dev'
Requires-Dist: onnxruntime<1.33,>=1.32.0; extra == 'sidecar'
Requires-Dist: tokenizers==0.23.3; extra == 'sidecar'

Long description.
"""


def test_matching_texts_have_no_difference() -> None:
    assert cwm.compare(METADATA, PYPROJECT) == []


def test_missing_certifi_floor_is_one_difference() -> None:
    meta = METADATA.replace("Requires-Dist: certifi>=2026.10.18\n", "")
    diffs = cwm.compare(meta, PYPROJECT)
    assert len(diffs) == 1
    assert "certifi>=2026.10.18" in diffs[0]


def test_lowered_certifi_floor_is_two_differences() -> None:
    meta = METADATA.replace("certifi>=2026.10.18", "certifi>=2026.1.1")
    diffs = cwm.compare(meta, PYPROJECT)
    assert len(diffs) == 2
    assert any("missing from the wheel" in d and "certifi>=2026.10.18" in d for d in diffs)
    assert any("not declared" in d and "certifi>=2026.1.1" in d for d in diffs)


def test_extra_requirement_moved_to_base_is_detected() -> None:
    meta = METADATA.replace("Requires-Dist: tokenizers==0.23.3; extra == 'sidecar'", "Requires-Dist: tokenizers==0.23.3")
    assert len(cwm.compare(meta, PYPROJECT)) == 2


def test_undeclared_extra_and_missing_extra() -> None:
    meta = METADATA.replace("Requires-Dist: pytest<9.3,>=9.2.0; extra == 'dev'\n", "").replace("Provides-Extra: dev\n", "")
    diffs = cwm.compare(meta, PYPROJECT)
    assert any("pytest" in d for d in diffs)
    assert any("Provides-Extra" in d and "dev" in d for d in diffs)


def test_name_case_specifier_order_and_quote_style_do_not_matter() -> None:
    meta = METADATA.replace("pyyaml<6.1,>=6.0.4", "PyYAML >=6.0.4, <6.1").replace("'sidecar'", '"sidecar"')
    assert cwm.compare(meta, PYPROJECT) == []


def test_real_pyproject_keeps_the_certifi_floor_and_agrees_with_itself() -> None:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert "certifi>=2026.10.18" in text
    entries, extras = cwm._from_pyproject(text)
    lines = ["Metadata-Version: 2.4", "Name: inguard", "Version: 0"]
    lines += [f"Provides-Extra: {e}" for e in sorted(extras)]
    for name, req_extras, specs, marker, extra in sorted(entries):
        req = name + ",".join(reversed(specs))
        lines.append(f"Requires-Dist: {req}" + (f"; extra == '{extra}'" if extra else ""))
    assert cwm.compare("\n".join(lines) + "\n\n", text) == []


def _wheel(tmp_path: Path, metadata: str) -> Path:
    wheel = tmp_path / "demo-0.1.0-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as zf:
        zf.writestr("demo-0.1.0.dist-info/METADATA", metadata)
    return wheel


def test_cli_exit_codes(tmp_path: Path) -> None:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(PYPROJECT, encoding="utf-8")
    script = str(ROOT / "scripts" / "check_wheel_metadata.py")

    def run(wheel: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, "-I", script, str(wheel), str(pyproject)], capture_output=True, text=True, check=False, timeout=60)

    ok = run(_wheel(tmp_path, METADATA))
    assert ok.returncode == 0, ok.stderr
    bad_dir = tmp_path / "bad"
    bad_dir.mkdir()
    bad = run(_wheel(bad_dir, METADATA.replace("Requires-Dist: certifi>=2026.10.18\n", "")))
    assert bad.returncode == 1
    assert "certifi>=2026.10.18" in bad.stderr
    assert run(tmp_path / "missing.whl").returncode == 2


# METADATA exactly as hatchling 1.33.0 writes it (including the parenthesised marker of an extra with a
# platform marker) and the pyproject.toml it was built from.
HATCH_PYPROJECT = """\
[project]
name = "mk"
dependencies = ["jsonschema>=4.26.0,<4.27", "PyYAML>=6.0.4,<6.1", "certifi>=2026.10.18", "colorama>=0.4; sys_platform == 'win32'"]

[project.optional-dependencies]
sidecar = ["onnxruntime>=1.32.0,<1.33", "uvloop>=0.21; sys_platform != 'win32'", "tokenizers==0.23.3"]
dev = ["pytest>=9.2.0,<9.3"]
"""
HATCH_METADATA = """\
Metadata-Version: 2.5
Name: mk
Version: 0.1.0
Requires-Python: >=3.12
Requires-Dist: certifi>=2026.10.18
Requires-Dist: colorama>=0.4; sys_platform == 'win32'
Requires-Dist: jsonschema<4.27,>=4.26.0
Requires-Dist: pyyaml<6.1,>=6.0.4
Provides-Extra: dev
Requires-Dist: pytest<9.3,>=9.2.0; extra == 'dev'
Provides-Extra: sidecar
Requires-Dist: onnxruntime<1.33,>=1.32.0; extra == 'sidecar'
Requires-Dist: tokenizers==0.23.3; extra == 'sidecar'
Requires-Dist: uvloop>=0.21; (sys_platform != 'win32') and extra == 'sidecar'
"""


def test_real_hatchling_metadata_matches_and_detects_a_change() -> None:
    assert cwm.compare(HATCH_METADATA, HATCH_PYPROJECT) == []
    # a changed platform marker or a dropped floor must still be a difference (the parser must not cut both ways)
    changed = HATCH_METADATA.replace("(sys_platform != 'win32')", "(sys_platform == 'win32')")
    assert len(cwm.compare(changed, HATCH_PYPROJECT)) == 2
    no_floor = HATCH_METADATA.replace("Requires-Dist: certifi>=2026.10.18\n", "")
    assert len(cwm.compare(no_floor, HATCH_PYPROJECT)) == 1


def test_parenthesised_markers_are_normalised() -> None:
    assert cwm._parse("x>=1; (a == '1') and extra == 'e'") == cwm._parse("x>=1; a == '1' and extra == 'e'")
    assert cwm._parse("x>=1; (a == '1') and (b == '2') and extra == 'e'")[3] == "(a == \"1\") and (b == \"2\")"
    assert cwm._parse("x>=1; (a == '1' or b == '2') and extra == 'e'")[3] == "a == \"1\" or b == \"2\""


def test_duplicate_requires_dist_is_a_difference() -> None:
    meta = METADATA.replace("Requires-Dist: certifi>=2026.10.18\n", "Requires-Dist: certifi>=2026.10.18\nRequires-Dist: certifi>=2026.10.18\n")
    diffs = cwm.compare(meta, PYPROJECT)
    assert len(diffs) == 1
    assert "duplicate" in diffs[0]
