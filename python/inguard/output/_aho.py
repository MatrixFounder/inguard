"""Multi-pattern scan seam of `check_output` (rule C-14, Task 002-07). Internal module.

`linear_scan` is the retained reference implementation (the encode-variant scan of `check_output`,
moved here unchanged). `build_matcher` builds an Aho-Corasick automaton over all patterns (build
cost linear in the total pattern length) whose `scan` reads the text once and returns exactly what
`linear_scan` returns: the same patterns, the same first-occurrence code-point indexes, the same
(pattern) order, duplicates included (Task 002-33).

`build_scanner` is what `check_output` calls: it dedupes the patterns and, per scanned text, picks
the automaton only where it pays off and fits under a hard size cap (`AHO_K`, `AHO_CAP`); otherwise
it runs `linear_scan`. Both paths return identical results. Sizes are code points here and UTF-16
units in the TS twin, so the choice may differ between runtimes for astral text, the results never do.
"""

from __future__ import annotations

from array import array
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Match:
    """One pattern occurrence: the pattern and the index of its first occurrence in the text.

    In Python the index is a code-point offset; the TS twin reports a UTF-16 code-unit offset.
    """

    pattern: str
    index: int


def linear_scan(text: str, patterns: Sequence[str]) -> list[Match]:
    """Reference scan: every pattern that occurs in `text`, in pattern order (first occurrence)."""
    out: list[Match] = []
    for pattern in patterns:
        index = text.find(pattern)
        if index >= 0:
            out.append(Match(pattern=pattern, index=index))
    return out


_STATS = {"scans": 0, "steps": 0, "builds": 0, "linear_scans": 0}
_PEAK_LIVE = [0]


def _aho_stats() -> dict[str, int]:
    """Test-only work counters: automaton scans, text positions consumed (steps), builds, linear scans."""
    return dict(_STATS)


def _reset_aho_stats() -> None:
    for key in _STATS:
        _STATS[key] = 0
    _PEAK_LIVE[0] = 0


def _note_live(units: int) -> None:
    """Test-only: record how many pattern units `check_output` holds alive at once."""
    if units > _PEAK_LIVE[0]:
        _PEAK_LIVE[0] = units


def _peak_live_units() -> int:
    return _PEAK_LIVE[0]


# Dispatch constant: the automaton is used for a text only when
# `unique_patterns * text_len > AHO_K * (total_pattern_units + text_len)` (see `use_automaton`).
#
# Python is calibrated on its own measurements, not on the TS value (300): `str.find` is C code and
# the pure-Python automaton is slow. Median of one run each, forced paths, Cyrillic variants:
#   30 fragments of 60 chars (P=2566, T=483K): n=100K rho=440 linear 24 ms vs automaton 261 ms;
#     n=400K rho=1162 linear 97 vs 323 ms; n=1M rho=1730 linear 240 vs 444 ms.
#   500 fragments of 12 chars (P=3763, T=260K): n=100K rho=1044 linear 49 vs 96 ms;
#     n=200K rho=1635 linear 96 vs 107 ms; n=400K rho=2280 linear 182 vs 143 ms;
#     n=1M rho=2986 linear 461 vs 255 ms.
# Build costs about 0.3 to 0.5 us per unit, the automaton scan about 0.18 us per char. The crossover lies at
# rho of about 1,800 to 2,300; 2,500 keeps the linear path where it is not clearly slower. The
# long-fragment shapes (30 x 60 chars at 1 MB, rho 1,730) stay linear in Python.
AHO_K = 2500

# Hard cap on the total pattern length (code points) the automaton may be built for. Measured
# (tracemalloc): about 55 bytes per unit for typical variant sets (32 MB at T=489K, 83 MB at T=1.6M),
# but the worst case, random patterns with one node per unit, costs about 160 bytes per unit
# (99 MB retained, 121 MB peak at 750K units). 400,000 units bound the worst case near 65 MB.
AHO_CAP = 400_000

# Shortest pattern `check_output` can produce (`encode_variants` minimum, in code points).
AHO_MIN_PATTERN = 8


def linear_certain(text_len: int) -> bool:
    """True when the linear scan is certain: every pattern has >= 8 units, so P <= T / 8 and
    `P*n > K*(T+n)` needs `n > 8*K`."""
    return text_len <= AHO_MIN_PATTERN * AHO_K


def linear_matches(text: str, patterns: Sequence[str]) -> list[Match]:
    """Counted `linear_scan`: decides the collected fragments from the owner map past the cap."""
    _STATS["linear_scans"] += 1
    return linear_scan(text, patterns)


def linear_any(text: str, patterns: Sequence[str]) -> bool:
    """Linear reference check: does any pattern occur in `text`? Early exit."""
    _STATS["linear_scans"] += 1
    return any(pattern in text for pattern in patterns)


def use_automaton(pattern_count: int, total_units: int, text_len: int) -> bool:
    """True when the automaton should be built and used for a text of `text_len` code points."""
    return total_units <= AHO_CAP and pattern_count * text_len > AHO_K * (total_units + text_len)


class _Scanner:
    """Hybrid scanner of `check_output`: dedupes, then per text uses the automaton or `linear_scan`."""

    def __init__(self, patterns: Sequence[str]) -> None:
        self._unique = list(dict.fromkeys(patterns))
        self._units = sum(len(p) for p in self._unique)
        self._matcher: _Matcher | None = None

    def scan(self, text: str) -> list[Match]:
        if not use_automaton(len(self._unique), self._units, len(text)):
            _STATS["linear_scans"] += 1
            return linear_scan(text, self._unique)
        if self._matcher is None:
            self._matcher = _Matcher(self._unique)
        return self._matcher.scan(text)


def build_scanner(patterns: Sequence[str]) -> _Scanner:
    """Build the hybrid scanner; `scan(text)` equals `linear_scan(text, unique patterns)`."""
    return _Scanner(patterns)


class _Matcher:
    """Aho-Corasick automaton over code points with flat storage; `scan` reads the text once.

    One dict holds every edge (key `(node << 21) | code_point`); the per-node tables are `array('i')`.
    """

    def __init__(self, patterns: Sequence[str]) -> None:
        _STATS["builds"] += 1
        self._patterns = tuple(patterns)
        # Distinct non-empty patterns get one terminal id; `_slots[id]` are their list positions.
        ids: dict[str, int] = {}
        self._unique: list[str] = []
        self._slots: list[list[int]] = []
        self._empty: list[int] = []
        for pos, pattern in enumerate(self._patterns):
            if not pattern:
                self._empty.append(pos)
                continue
            pid = ids.get(pattern)
            if pid is None:
                pid = len(self._unique)
                ids[pattern] = pid
                self._unique.append(pattern)
                self._slots.append([])
            self._slots[pid].append(pos)

        edges: dict[int, int] = {}
        first_child = array("i", [-1])
        next_sibling = array("i", [-1])
        unit_of = array("i", [0])
        terminal = array("i", [-1])
        for pid, pattern in enumerate(self._unique):
            node = 0
            for ch in pattern:
                cp = ord(ch)
                key = (node << 21) | cp
                child = edges.get(key)
                if child is None:
                    child = len(terminal)
                    edges[key] = child
                    first_child.append(-1)
                    next_sibling.append(first_child[node])
                    first_child[node] = child
                    unit_of.append(cp)
                    terminal.append(-1)
                node = child
            terminal[node] = pid

        n_nodes = len(terminal)
        fail = array("i", bytes(4 * n_nodes))
        dict_link = array("i", [-1]) * n_nodes
        queue = array("i")
        c = first_child[0]
        while c != -1:
            queue.append(c)
            c = next_sibling[c]
        head = 0
        while head < len(queue):
            node = queue[head]
            head += 1
            child = first_child[node]
            while child != -1:
                cp = unit_of[child]
                f = fail[node]
                hops = 0
                while f != 0 and ((f << 21) | cp) not in edges:
                    hops += 1
                    if hops > n_nodes:
                        raise RuntimeError("aho: corrupted failure links")
                    f = fail[f]
                target = edges.get((f << 21) | cp)
                link = target if target is not None and target != child else 0
                fail[child] = link
                dict_link[child] = link if terminal[link] >= 0 else dict_link[link]
                queue.append(child)
                child = next_sibling[child]
        self._edges = edges
        self._terminal = terminal
        self._fail = fail
        self._dict = dict_link

    def scan(self, text: str) -> list[Match]:
        _STATS["scans"] += 1
        edges, terminal, fail, dict_link = self._edges, self._terminal, self._fail, self._dict
        unique = self._unique
        n_nodes = len(terminal)
        first = [-1] * len(unique)
        remaining = len(unique)
        state = 0
        steps = 0
        get = edges.get
        for i, ch in enumerate(text):
            if remaining == 0:
                break
            steps += 1
            cp = ord(ch)
            nxt = get((state << 21) | cp)
            hops = 0
            while nxt is None and state != 0:
                hops += 1
                if hops > n_nodes:
                    raise RuntimeError("aho: corrupted failure links")
                state = fail[state]
                nxt = get((state << 21) | cp)
            state = 0 if nxt is None else nxt
            n = state if terminal[state] >= 0 else dict_link[state]
            hops = 0
            while n > 0:
                hops += 1
                if hops > n_nodes:
                    raise RuntimeError("aho: corrupted dictionary links")
                pid = terminal[n]
                if first[pid] < 0:
                    first[pid] = i - len(unique[pid]) + 1
                    remaining -= 1
                n = dict_link[n]
        _STATS["steps"] += steps
        index = [-1] * len(self._patterns)
        for pos in self._empty:
            index[pos] = 0
        for pid in range(len(unique)):
            if first[pid] >= 0:
                for pos in self._slots[pid]:
                    index[pos] = first[pid]
        return [Match(pattern=p, index=index[pos]) for pos, p in enumerate(self._patterns) if index[pos] >= 0]


def build_matcher(patterns: Sequence[str]) -> _Matcher:
    """Build a matcher whose `scan(text)` equals `linear_scan(text, patterns)`."""
    return _Matcher(patterns)
