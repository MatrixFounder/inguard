"""Generate `assets/html/entities.json` from the stdlib HTML5 named-character-reference table.

Usage: `.venv/bin/python python/tests/gen_html_entities.py` (rewrites the asset in place).
`test_output.py` re-generates the table in memory and asserts the checked-in asset is identical,
so the bundled table never drifts from `html.entities.html5`.
"""

from __future__ import annotations

import json
from html.entities import html5
from pathlib import Path


def build_entities_json() -> str:
    """Return the canonical JSON text (sorted keys, ASCII-only, trailing newline)."""
    return json.dumps(dict(sorted(html5.items())), ensure_ascii=True, indent=0, separators=(",", ":")) + "\n"


def main() -> None:
    target = Path(__file__).resolve().parents[2] / "assets" / "html" / "entities.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(build_entities_json(), encoding="utf-8")


if __name__ == "__main__":
    main()
