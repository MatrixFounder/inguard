"""Internal single-line identifier rules shared by `detectors` and `core` (not a public export).

`SOURCE_ID_RE` is the `inguard.finding/1` / audit `source` pattern (section 4.1). `safe_source`
maps any detector id that does not match it to the default source `detector`, so an error row
built from a hostile id never makes the audit reject the whole record (rule C-11).
"""

from __future__ import annotations

import re
from typing import Any

SOURCE_ID_RE = re.compile(r"^[a-z0-9:._/@-]{1,128}\Z")

DEFAULT_SOURCE = "detector"


def safe_source(value: Any, fallback: str = DEFAULT_SOURCE) -> str:
    """Return `value` when it is a `str` matching `SOURCE_ID_RE`, else `fallback`."""
    if isinstance(value, str) and SOURCE_ID_RE.match(value) is not None:
        return value
    return fallback
