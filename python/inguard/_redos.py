"""Synchronous static regex safety and portable-dialect guard.

Mirrors `ts/src/_redos.ts` rule-for-rule: enforces AC-6.4 portable dialect
constraints across JS `RegExp(..., 'u')` and Python `re`, exact fixed-width
lookbehind verification, static exponential-backtracking rejection (`(a+)+`,
`(a?a)+`, `(a?){24}a{24}`, `(a|aa)+`, nullable-body repeats), and bounded
1024-entry LRU memoization with zero subprocess spawning.

Delimiter-guarded repeats (rule C-2, AD-13): a quantified group whose body starts or ends with a
required, unquantified single-character atom `D` disjoint from every other body element passes
the nested-quantifier check (`(?:[0-9]{1,3}\\.){3}[0-9]{1,3}`, `^[a-z]+(?:-[a-z]+)*$`, `(a?b)+`),
provided one iteration has exactly one parse: the body's variable-length elements (at every depth)
have pairwise disjoint char sets, a fixed-length element between two of them overlaps none, and no
optional quantifier applies to a nullable atom (`(?:a?a?a?-)+`, `(?:a+[ab]b+-)+` and
`(?:(?:a?)?-)+` stay rejected).

Neighbour rule (rule C-2, SEC-19, Tasks 002-40 and 003-03): a repeat is pinned against a later
repeat `B` when it has absorbed a required element that `B` cannot cross, that is, an element that
does not fit the whole set of `B` (rule 1; only elements after the repeat count, and a union of
absorbed characters no longer decides); a required element of any width, variable width included,
is absorbed by every chain entry that crosses it (rule 2; `[a-z]*[a-z]{2}[a-z]*!`); a zero-width assertion after an overlapping
pair counts as a required element (`a+a+$`), except that a top-level `^` branch may hold one open
pair of degree 2 before only assertions (`^.*password.*$`);
a pair before an assertion counts unless the later repeat cannot match a class every iteration of the
earlier one must contain (`req`), and a lookahead body that overlaps the open run before it is
rejected (`.*(?=.*x)`, `.*(?=b.*x)`, `(?:a(?=.*x))*!`); a lookahead that holds wherever the
repeat before it must stop does not count (`.*secret.*(?=\\s|$)`).

Rules 1 to 10 of rule C-2 (Task 003-03, AD-14; every reject is `polynomial_backtracking`): 1 pin by
an absorbed element that the later repeat cannot cross (`blk`); 2 carry through required elements,
also of variable width, with the own-open limit (`oo`) and the group number (`grp`), so
`[ab-]*[-b]{1,3}(?:a-b)+!` and `.*(?:password|secret).*$` reject; 3 and 4 assertions after a pair
and the `^` exception; 5 lookahead paths whose prefix crosses variable-width elements
(`.*(?=c{1,3}.*x)`); 6 rotated copies of group entries and option B (`(?:ab)+a(?:ba)+!` rejects,
`(?:[ab]b)+a*!` passes); 7 `_inline_groups` rewrites unquantified single-branch groups before the
second pass (`.*(secret.*)$` equals `.*secret.*$`); 8 paths of alternation and optional groups
(`a*(?:a*b|c)`); 9 trailing repeats of optional groups (`(?:[ab]b+)?b+$`); 10 four caps and three
tables. Chain of more than 32 entries (`_CHAIN_CAP`) and more than 64 paths after a non-empty chain
(`_PATH_CAP`) reject. An entry stops absorbing after 32 distinct elements (`_ABSORBED_CAP`) and a
path prefix walk stops after 16 elements (`_WALK_CAP`, every group entry then becomes its rotated
copy); both only lose pins. The tables (`fits`, first set, structure id) are per check and change no
verdict.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import math
import re

from inguard._types import Lang
from inguard._unicode_sets import WHITESPACE_EXACT_INTERVALS, class_body

MAX_REGEX_LENGTH: int = 512
REDOS_PROBE_MS: int = 50
START_ALLOWANCE_MS: int = 2000

_MAX_CACHE_ENTRIES = 1024
_MAX_GROUP_DEPTH = 128
_MAX_QUANTIFIER_BOUND = 1000
_MAX_CODE_POINT = 0x10FFFF
# Finite variable upper bounds above this count as unbounded for the polynomial rule.
_OPEN_REPEAT_BOUND = 32
# Reject when the product of overlapping variable-repeat range sizes exceeds this.
_REPEAT_PRODUCT_LIMIT = 10_000

Interval = tuple[int, int]

# Caps of the chain analysis (rule C-2 rule 10). The chain and path caps reject with
# `polynomial_backtracking`; the absorbed and walk caps truncate (fewer pins, so only more rejects).
_CHAIN_CAP = 32
_PATH_CAP = 64
_ABSORBED_CAP = 32
_WALK_CAP = 16


@dataclass(frozen=True)
class RegexSafetyOptions:
    """Configuration options for `check_regex_safety`."""

    lang: Lang | None = None


@dataclass(frozen=True)
class RegexSafetyResult:
    """Outcome of synchronous static regex safety validation."""

    ok: bool
    reason: str | None = None


@dataclass(frozen=True)
class _RepeatEntry:
    """A variable repeat in an overlap chain.

    `o` counts open (unbounded or > K) repeats; `p` is the product of bounded range sizes.
    """

    set: tuple[Interval, ...]
    o: int
    p: int
    # P/F1: every char the repeat can match; P/F6: classes every iteration must contain (None for a
    # single-char repeat).
    all: tuple[Interval, ...]
    req: tuple[tuple[Interval, ...], ...] | None = None
    # Entries of one repeated group's tail share a nonzero id: they recur together.
    grp: int = 0
    # The entry is open on its own, before any degree inherited from an earlier overlapping repeat.
    oo: bool = False
    # Distinct structures of the required elements absorbed since the entry joined the chain (at
    # most `_ABSORBED_CAP`).
    blk: tuple = ()
    # Structure ids of `blk`, for one lookup per absorbed element (rule 10 cost).
    bids: frozenset[int] = frozenset()


@dataclass(frozen=True)
class _VarNode:
    """A variable-length element of a group body (condition 3 of AD-13) and its nested ones."""

    set: tuple[Interval, ...]
    children: tuple[_VarNode, ...]
    # A fixed-length element between two variable-length elements of its branch.
    fixed: bool = False


def _roots_disjoint(roots: list[_VarNode] | tuple[_VarNode, ...]) -> bool:
    """Pairwise disjointness of sibling subtrees: a node's set covers its descendants' sets."""
    for i in range(len(roots)):
        for j in range(i + 1, len(roots)):
            a, b = roots[i], roots[j]
            if not (a.fixed and b.fixed) and _intervals_intersect(a.set, b.set):
                return False
    return True


@dataclass(frozen=True)
class _DelimiterGuard:
    """Delimiter-guarded repeat (rule C-2, AD-13).

    The set of a required, unquantified single-character atom `D` that starts (`lead`) or ends
    (`trail`) a group body and is disjoint from every other body element.
    """

    lead: tuple[Interval, ...] | None
    trail: tuple[Interval, ...] | None


@dataclass(frozen=True)
class _AtomInfo:
    min_width: int
    max_width: float  # int or math.inf
    has_variable_repeat: bool
    has_overlapping_alt: bool
    first_chars: tuple[Interval, ...]
    pure_literal: str | None
    is_assertion: bool
    # Open-repeat char sets reachable at the start / end through nullable elements only.
    head: tuple[_RepeatEntry, ...] = ()
    tail: tuple[_RepeatEntry, ...] = ()
    # Union of every char the atom can match (None -> first_chars).
    all_chars: tuple[Interval, ...] | None = None
    # True for a single-character atom (literal, escape, class, `.`, `\s`, `\S`), never a group.
    char_atom: bool = False
    # True when the atom is, or contains, a lookahead or lookbehind.
    has_lookaround: bool = False
    # Delimiter `D` of a single-branch group body that has one.
    guard: _DelimiterGuard | None = None
    # Variable-length elements of the atom's content (condition 3 of AD-13).
    vnodes: tuple[_VarNode, ...] = ()
    has_assertion: bool = False
    req_sets: tuple[tuple[Interval, ...], ...] = ()
    # Rule 8: paths `(prefix, entry, required-after)` of repeats reachable from the atom's start
    # through required elements. The prefix lists `(structure, variable-width flag)` per element.
    reach: tuple = ()
    # Rule 5: paths `(prefix, entry)` of repeats inside lookarounds, with the same prefix form.
    look_paths: tuple = ()
    # P3/N1: lookahead kind ('=' or '!'), its body's first chars and min width, and, when every
    # branch is one char class or `$`, the union of those classes and whether a `$` branch exists.
    look_kind: str | None = None
    look_first: tuple[Interval, ...] = ()
    look_min: int = 0
    look_classes: tuple[Interval, ...] | None = None
    look_dollar: bool = False
    is_dollar: bool = False
    # An optional quantifier over a nullable atom: two parses of the empty string in Python `re`.
    empty_ambiguous: bool = False
    # Every pair of unrelated nodes in `vnodes` is disjoint (computed bottom-up).
    vnodes_ok: bool = True
    # Part structure for the crossing test: ("c", set) | ("n", first set of a nullable part) |
    # ("seq", (xs...)) | ("alt", (xs...)).
    xs: tuple | None = None


def _advance(r: _RepeatEntry) -> _RepeatEntry:
    """Rotated copy (rule 6): a group entry entered in the middle of an iteration."""
    if r.req is None:
        return r
    return _RepeatEntry(set=r.all, o=r.o, p=r.p, all=r.all, req=r.req, grp=r.grp, oo=r.oo, blk=r.blk,
                         bids=r.bids)


class _Chain:
    """Chain operations of one check (rules 1, 2, 5, 6, 8 and 10 of C-2).

    One instance belongs to one parser, so the three tables (`fits`, the first set of a structure,
    the id of a structure) are filled once per check and never shared between checks or threads.
    `on` is false in the first pass, which keeps only the dialect and nested-quantifier checks: the
    chain then ends at every required element.
    """

    def __init__(self, on: bool) -> None:
        self.on = on
        self._group_no = 0
        # Each table maps id(node) to (node, value); the node keeps its identity alive.
        self._fits: dict[tuple[int, tuple[Interval, ...]], tuple[tuple, bool]] = {}
        self._firsts: dict[int, tuple[tuple, tuple[Interval, ...]]] = {}
        self._sids: dict[int, tuple[tuple, int]] = {}
        self._struct: dict[tuple, int] = {}

    def next_group_no(self) -> int:
        """A fresh nonzero group number (Terms: entries of one guarded group share it)."""
        self._group_no += 1
        return self._group_no

    def fits(self, xs: tuple, s: tuple[Interval, ...]) -> bool:
        """`fits(element, set)`: some match of the element lies wholly inside `s`."""
        key = (id(xs), s)
        hit = self._fits.get(key)
        if hit is not None:
            return hit[1]
        kind = xs[0]
        if kind == "n":
            res = True
        elif kind == "c":
            res = _intervals_intersect(xs[1], s)
        elif kind == "seq":
            res = all(self.fits(x, s) for x in xs[1])
        else:
            res = any(self.fits(x, s) for x in xs[1])
        self._fits[key] = (xs, res)
        return res

    def first(self, xs: tuple) -> tuple[Interval, ...]:
        """First set of a structure."""
        kind = xs[0]
        if kind in ("c", "n"):
            return xs[1]
        hit = self._firsts.get(id(xs))
        if hit is not None:
            return hit[1]
        if kind == "seq":
            out: list[Interval] = []
            for x in xs[1]:
                out.extend(self.first(x))
                if x[0] != "n":
                    break
            res = _merge_intervals(out)
        else:
            res = _merge_intervals([iv for x in xs[1] for iv in self.first(x)])
        self._firsts[id(xs)] = (xs, res)
        return res

    def sid(self, xs: tuple) -> int:
        """Id of a structure: equal structures get equal ids."""
        hit = self._sids.get(id(xs))
        if hit is not None:
            return hit[1]
        k = self._struct.setdefault(xs, len(self._struct))
        self._sids[id(xs)] = (xs, k)
        return k

    def crosses(self, r: _RepeatEntry, xs: tuple) -> bool:
        """`r` crosses the required element `xs`; a group entry must start it at an iteration start."""
        if r.req is None:
            return self.fits(xs, r.set)
        return _intervals_intersect(self.first(xs), r.set) and self.fits(xs, r.all)

    def pinned(self, absorbed: tuple, h_all: tuple[Interval, ...]) -> bool:
        """Rule 1: an absorbed element that the later repeat cannot cross pins it."""
        return any(not self.fits(x, h_all) for x in absorbed)

    def absorb(self, r: _RepeatEntry, xs: tuple | None) -> _RepeatEntry:
        """`xs` joins the absorbed list of `r`; at `_ABSORBED_CAP` elements `r` stops absorbing."""
        if xs is None:
            return r
        if len(r.blk) >= _ABSORBED_CAP:
            return r
        k = self.sid(xs)
        if k in r.bids:
            return r
        return _RepeatEntry(set=r.set, o=r.o, p=r.p, all=r.all, req=r.req, grp=r.grp, oo=r.oo,
                            blk=(*r.blk, xs), bids=r.bids | {k})

    def cross_step(self, members: tuple, xs: tuple | None, var: bool) -> tuple:
        """Rule 2: the chain after the required element `xs` (`var`: its width is variable)."""
        if not self.on:
            return ()
        if xs is None:
            return members
        crossing = [self.crosses(r, xs) for r in members]
        if var:
            crossing = [c and r.oo for c, r in zip(crossing, members)]
        live = {r.grp for c, r in zip(crossing, members) if c and r.grp}
        return tuple(
            self.absorb(_advance(r) if c else r, xs)
            for c, r in zip(crossing, members)
            if c or (r.grp and r.grp in live)
        )

    def walk(self, members: tuple, prefix: tuple) -> tuple:
        """The chain after the required elements of a path prefix, crossed like a flat sequence.

        The walk stops after `_WALK_CAP` elements; every entry then becomes its rotated copy.
        """
        if not self.on:
            return ()
        n = 0
        for xs, var in prefix:
            if not members:
                break
            if n >= _WALK_CAP:
                members = tuple(_advance(r) for r in members)
                break
            n += 1
            members = self.cross_step(members, xs, var)
        return members


class _ParseRejectError(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


_OK_RESULT = RegexSafetyResult(ok=True)

# Union of JS `RegExp(..., 'u')` `\s` and Python `re` `\s` (conservative superset)
_WHITESPACE_INTERVALS: tuple[Interval, ...] = (
    (0x09, 0x0D),
    (0x1C, 0x20),
    (0x85, 0x85),
    (0xA0, 0xA0),
    (0x1680, 0x1680),
    (0x2000, 0x200A),
    (0x2028, 0x2029),
    (0x202F, 0x202F),
    (0x205F, 0x205F),
    (0x3000, 0x3000),
    (0xFEFF, 0xFEFF),
)

# Intersection of JS `RegExp(..., 'u')` `\s` and Python `re` `\s` (complement yields conservative `\S`)
_WHITESPACE_COMMON_INTERVALS: tuple[Interval, ...] = (
    (0x09, 0x0D),
    (0x20, 0x20),
    (0xA0, 0xA0),
    (0x1680, 0x1680),
    (0x2000, 0x200A),
    (0x2028, 0x2029),
    (0x202F, 0x202F),
    (0x205F, 0x205F),
    (0x3000, 0x3000),
)

# Union of JS `RegExp(..., 'u')` `.` and Python `re` `.` (includes `\r` matched by Python `.`)
_DOT_INTERVALS: tuple[Interval, ...] = (
    (0x00, 0x09),
    (0x0B, _MAX_CODE_POINT),
)

# Exact JS `\s` / `.` sets (Python compiles through the portable helper with JS semantics);
# used by the polynomial rule so `\s+\S+` does not self-overlap.
_WHITESPACE_EXACT_INTERVALS: tuple[Interval, ...] = WHITESPACE_EXACT_INTERVALS
_DOT_EXACT_INTERVALS: tuple[Interval, ...] = (
    (0x00, 0x09),
    (0x0B, 0x0C),
    (0x0E, 0x2027),
    (0x202A, _MAX_CODE_POINT),
)

_FLAG_CHARS = frozenset({"i", "m", "s", "x", "a", "u", "L", "-"})
_PORTABLE_SYNTAX_ESCAPES = frozenset(
    {"^", "$", "\\", ".", "*", "+", "?", "(", ")", "[", "]", "{", "}", "|", "/"}
)
_NON_PORTABLE_ESCAPES = frozenset({"c", "A", "Z", "z", "a"})


def _merge_intervals(intervals: list[Interval] | tuple[Interval, ...]) -> tuple[Interval, ...]:
    if len(intervals) <= 1:
        return tuple(intervals)
    ordered = sorted(intervals)
    merged: list[Interval] = [ordered[0]]
    for lo, hi in ordered[1:]:
        prev_lo, prev_hi = merged[-1]
        if lo <= prev_hi + 1:
            merged[-1] = (prev_lo, max(prev_hi, hi))
        else:
            merged.append((lo, hi))
    return tuple(merged)


def _complement_intervals(intervals: tuple[Interval, ...]) -> tuple[Interval, ...]:
    merged = _merge_intervals(intervals)
    out: list[Interval] = []
    cursor = 0
    for lo, hi in merged:
        if cursor < lo:
            out.append((cursor, lo - 1))
        cursor = hi + 1
    if cursor <= _MAX_CODE_POINT:
        out.append((cursor, _MAX_CODE_POINT))
    return tuple(out)


_NON_WHITESPACE_INTERVALS: tuple[Interval, ...] = _complement_intervals(
    _WHITESPACE_COMMON_INTERVALS
)
_NON_WHITESPACE_EXACT_INTERVALS: tuple[Interval, ...] = _complement_intervals(
    _WHITESPACE_EXACT_INTERVALS
)


def _intervals_intersect(a: tuple[Interval, ...], b: tuple[Interval, ...]) -> bool:
    i = 0
    j = 0
    while i < len(a) and j < len(b):
        a_lo, a_hi = a[i]
        b_lo, b_hi = b[j]
        if a_lo <= b_hi and b_lo <= a_hi:
            return True
        if a_hi < b_hi:
            i += 1
        else:
            j += 1
    return False


def _intersect_intervals(a: tuple[Interval, ...], b: tuple[Interval, ...]) -> tuple[Interval, ...]:
    out: list[Interval] = []
    i = j = 0
    while i < len(a) and j < len(b):
        lo = max(a[i][0], b[j][0])
        hi = min(a[i][1], b[j][1])
        if lo <= hi:
            out.append((lo, hi))
        if a[i][1] < b[j][1]:
            i += 1
        else:
            j += 1
    return tuple(out)


def _is_hex_digit(ch: str) -> bool:
    cp = ord(ch)
    return (0x30 <= cp <= 0x39) or (0x41 <= cp <= 0x46) or (0x61 <= cp <= 0x66)


def _is_ascii_digit(ch: str) -> bool:
    cp = ord(ch)
    return 0x30 <= cp <= 0x39


class _PortableRegexParser:
    def __init__(self, pattern: str, lang: Lang | None, exact: bool = False) -> None:
        self._pattern = pattern
        self._lang = lang
        self._exact = exact
        self._chain = _Chain(exact)
        self._pos = 0
        self._length = len(pattern)

    def _ws_set(self) -> tuple[Interval, ...]:
        return _WHITESPACE_EXACT_INTERVALS if self._exact else _WHITESPACE_INTERVALS

    def _non_ws_set(self) -> tuple[Interval, ...]:
        return _NON_WHITESPACE_EXACT_INTERVALS if self._exact else _NON_WHITESPACE_INTERVALS

    def _dot_set(self) -> tuple[Interval, ...]:
        return _DOT_EXACT_INTERVALS if self._exact else _DOT_INTERVALS

    def parse_full(self) -> None:
        self._parse_alternation(0, expect_close_paren=False)
        if self._pos != self._length:
            raise _ParseRejectError("invalid_syntax")

    def _peek(self, offset: int = 0) -> str | None:
        idx = self._pos + offset
        if 0 <= idx < self._length:
            return self._pattern[idx]
        return None

    def _parse_alternation(self, depth: int, *, expect_close_paren: bool) -> _AtomInfo:
        if depth > _MAX_GROUP_DEPTH:
            raise _ParseRejectError("invalid_syntax")
        branches: list[_AtomInfo] = [self._parse_branch(depth)]
        while self._peek() == "|":
            self._pos += 1
            branches.append(self._parse_branch(depth))
        if expect_close_paren:
            if self._peek() != ")":
                raise _ParseRejectError("invalid_syntax")
            self._pos += 1
        elif self._peek() == ")":
            raise _ParseRejectError("invalid_syntax")

        if len(branches) == 1:
            return branches[0]

        min_width = min(b.min_width for b in branches)
        max_width = max(b.max_width for b in branches)
        has_variable_repeat = any(b.has_variable_repeat for b in branches)
        has_overlapping_alt = any(b.has_overlapping_alt for b in branches)
        has_lookaround = any(b.has_lookaround for b in branches)
        has_assertion = any(b.has_assertion for b in branches)
        reach_u = tuple(x for b in branches for x in b.reach)
        look_u = tuple(x for b in branches for x in b.look_paths)
        empty_ambiguous = any(b.empty_ambiguous for b in branches)
        all_first: list[Interval] = []
        all_head: list[_RepeatEntry] = []
        all_tail: list[_RepeatEntry] = []
        all_all: list[Interval] = []
        all_vnodes: list[_VarNode] = []
        for b in branches:
            all_vnodes.extend(b.vnodes)
            all_first.extend(b.first_chars)
            all_head.extend(b.head)
            all_tail.extend(b.tail)
            all_all.extend(b.all_chars if b.all_chars is not None else b.first_chars)

        if not has_overlapping_alt:
            for i in range(len(branches)):
                if has_overlapping_alt:
                    break
                for j in range(i + 1, len(branches)):
                    bi = branches[i]
                    bj = branches[j]
                    if bi.min_width == 0 or bj.min_width == 0:
                        has_overlapping_alt = True
                        break
                    if bi.pure_literal is not None and bj.pure_literal is not None:
                        if bi.pure_literal.startswith(bj.pure_literal) or bj.pure_literal.startswith(
                            bi.pure_literal
                        ):
                            has_overlapping_alt = True
                            break
                    elif _intervals_intersect(bi.first_chars, bj.first_chars):
                        has_overlapping_alt = True
                        break

        return _AtomInfo(
            min_width=min_width,
            max_width=max_width,
            has_variable_repeat=has_variable_repeat,
            has_overlapping_alt=has_overlapping_alt,
            first_chars=_merge_intervals(all_first),
            pure_literal=None,
            is_assertion=False,
            head=tuple(all_head),
            tail=tuple(all_tail),
            all_chars=_merge_intervals(all_all),
            has_lookaround=has_lookaround,
            empty_ambiguous=empty_ambiguous,
            vnodes=tuple(all_vnodes),
            has_assertion=has_assertion,
            req_sets=(_merge_intervals(all_all),) if min_width > 0 else (),
            reach=reach_u,
            look_paths=look_u,
            vnodes_ok=all(b.vnodes_ok for b in branches) and _roots_disjoint(all_vnodes),
            xs=("alt", tuple(b.xs if b.xs is not None else ("seq", ()) for b in branches)),
        )

    def _parse_branch(self, depth: int) -> _AtomInfo:
        min_width = 0
        max_width: float = 0
        has_variable_repeat = False
        has_overlapping_alt = False
        still_can_start = True
        first_acc: list[Interval] = []
        literal_parts: list[str] | None = []
        # Open-repeat sets whose tail can still be followed by the next element via nullables only.
        run: tuple[_RepeatEntry, ...] = ()
        elem_idx = -1
        min_violation_idx = math.inf
        last_required_idx = -1
        # SEC-19 rule 3: index of the last zero-width assertion, and the highest violation degree
        # of the branch (99 for a bounded product above the limit); a top-level branch that starts
        # with `^` and has degree 2 at most is bounded by its single start position.
        anchored_start = depth == 0 and self._peek() == "^"
        max_deg = 0
        last_assert_idx = -1
        n_viol = 0
        min_strict_idx = math.inf
        branch_assertion = False
        # Prefix of the paths of this branch: (structure, variable-width flag) of each required
        # element so far.
        lp_prefix: list[tuple[tuple, bool]] = []
        prev_open_char: tuple[Interval, ...] | None = None
        reach_acc: list = []
        look_acc: list = []
        req_acc: list[tuple[Interval, ...]] = []
        head_open = True
        head_acc: list[_RepeatEntry] = []
        all_acc: list[Interval] = []
        # Per top-level element: whether it is an unquantified single-character atom, and its set.
        elem_is_d: list[bool] = []
        elem_sets: list[tuple[Interval, ...]] = []
        branch_lookaround = False
        empty_ambiguous = False
        inner_ok = True
        body_nodes: list[_VarNode] = []
        branch_xs: list[tuple] = []
        elem_nodes: list[tuple[bool, tuple[Interval, ...], tuple[_VarNode, ...]]] = []

        while self._pos < self._length:
            ch = self._peek()
            if ch is None or ch in ("|", ")"):
                break

            atom = self._parse_atom(depth)
            quant = self._parse_quantifier()
            elem = atom

            if quant is not None:
                if atom.is_assertion:
                    raise _ParseRejectError("invalid_syntax")
                q_min, q_max = quant
                # The nested and overlap checks belong to the first pass: rule 7 flattens inner
                # groups, which can break condition 3 of AD-13 in the flat text.
                if q_max > 1 and not self._exact:
                    if atom.has_variable_repeat and atom.guard is None:
                        raise _ParseRejectError("nested_quantifier")
                    if atom.min_width == 0 and math.isinf(q_max):
                        raise _ParseRejectError("nested_quantifier")
                    if atom.has_overlapping_alt:
                        raise _ParseRejectError("overlapping_alternation")

                next_min = atom.min_width * q_min
                if atom.max_width == 0:
                    next_max: float = 0
                elif math.isinf(q_max) or math.isinf(atom.max_width):
                    next_max = math.inf
                else:
                    next_max = atom.max_width * q_max

                elem_var_repeat = atom.has_variable_repeat or q_min != q_max
                elem_literal = atom.pure_literal if (q_min == 1 and q_max == 1) else None

                elem = _AtomInfo(
                    min_width=next_min,
                    max_width=next_max,
                    has_variable_repeat=elem_var_repeat,
                    has_overlapping_alt=atom.has_overlapping_alt,
                    first_chars=() if q_max == 0 else atom.first_chars,
                    pure_literal=elem_literal,
                    is_assertion=False,
                )

            # Static polynomial rule (exact pass only): overlapping variable repeats with only
            # nullable elements between them (also across group/alternation boundaries) are
            # rejected when the product of their range sizes exceeds _REPEAT_PRODUCT_LIMIT, or
            # when two open repeats overlap.
            elem_idx += 1
            var_width = elem.min_width != elem.max_width or elem.has_variable_repeat
            exs: tuple | None = None
            if elem.min_width > 0 and not atom.is_assertion:
                exs = ("c", atom.first_chars) if atom.char_atom else (
                    atom.xs if atom.xs is not None else ("seq", ()))
                branch_xs.append(exs)
            elif not atom.is_assertion:
                branch_xs.append(("n", elem.first_chars))
            if elem.min_width > 0:
                last_required_idx = elem_idx
            holds = False
            if atom.look_kind is not None and prev_open_char is not None:
                stop = _complement_intervals(prev_open_char)
                if atom.look_kind == "=":
                    holds = (
                        atom.look_classes is not None
                        and atom.look_dollar
                        and not _intervals_intersect(stop, _complement_intervals(atom.look_classes))
                    )
                else:
                    holds = atom.look_min > 0 and not _intervals_intersect(stop, atom.look_first)
            if not holds and (atom.is_assertion or (
                atom.has_assertion and elem.min_width == 0 and (quant is None or quant[0] > 0)
            )):
                last_assert_idx = elem_idx
            if atom.has_assertion:
                branch_assertion = True
            e_head: tuple[_RepeatEntry, ...] = atom.head
            e_tail: tuple[_RepeatEntry, ...] = atom.tail
            e_all: tuple[Interval, ...] = (
                atom.all_chars if atom.all_chars is not None else atom.first_chars
            )
            # A quantified group with a nested variable repeat is only here because its body has
            # a delimiter.
            guarded_group = (
                quant is not None
                and quant[1] > 1
                and atom.has_variable_repeat
                and atom.guard is not None
                and not atom.is_assertion
            )
            built = False
            if quant is not None and not atom.is_assertion:
                qn_min, qn_max = quant
                if qn_max == 0:
                    e_head, e_tail, e_all = (), (), ()
                    built = True
                elif qn_min != qn_max and len(e_head) == 0 and len(atom.first_chars) > 0:
                    is_open = math.isinf(qn_max) or qn_max > _OPEN_REPEAT_BOUND
                    entry = _RepeatEntry(
                        set=tuple(atom.first_chars),
                        o=1 if is_open else 0,
                        p=1 if is_open else int(qn_max) - qn_min + 1,
                        all=_merge_intervals(e_all),
                        req=None if atom.char_atom else (atom.req_sets or (_merge_intervals(e_all),)),
                    )
                    e_head = (entry,)
                    # An optional group keeps the trailing repeats of its body (`(?:[ab]b+)?b+$`).
                    e_tail = (entry, *atom.tail) if qn_max == 1 else (entry,)
                    built = True
            if guarded_group and quant is not None and atom.guard is not None:
                # Neighbour rule on the group as a whole, with the group's own quantifier: the
                # leading set (`D` when `D` starts the body, else the body's first chars) both leads
                # the group and can follow its last iteration; the trailing set is `D` when `D` ends
                # the body, else the body's own trailing repeats, which recur in every iteration
                # and so take the group's quantifier.
                g_min, g_max = quant
                g_open = math.isinf(g_max) or g_max > _OPEN_REPEAT_BOUND
                g_var = g_min != g_max

                def _at(dset: tuple[Interval, ...], gid: int = 0) -> _RepeatEntry:
                    return _RepeatEntry(
                        grp=gid,
                        set=tuple(dset),
                        o=1 if (g_var and g_open) else 0,
                        p=int(g_max) - g_min + 1 if (g_var and not g_open) else 1,
                        all=_merge_intervals(e_all),
                        req=atom.req_sets or (_merge_intervals(e_all),),
                    )

                built = True
                gid = self._chain.next_group_no()
                lead_e = _at(
                    atom.guard.lead if atom.guard.lead is not None else atom.first_chars, gid
                )
                e_head = (lead_e,) if atom.guard.lead is not None else (lead_e, *atom.head)
                e_tail = (
                    (lead_e, _at(atom.guard.trail, gid))
                    if atom.guard.trail is not None
                    else (
                        lead_e,
                        *(
                            _RepeatEntry(set=t.set, o=max(t.o, lead_e.o), p=t.p * lead_e.p,
                                         all=t.all, req=t.req, grp=gid)
                            for t in atom.tail
                        ),
                    )
                )
            in_p = 1
            in_o = 0
            adv_new: list[_RepeatEntry] = []
            violated = False
            strict = False
            open_pair = False
            elem_reach = tuple(((), h, False) for h in e_head) if built else atom.reach
            if built and quant is not None and quant[1] == 1 and atom.reach:
                # An optional group (`(?:x.*)?`) is transparent too: its paths are reachable.
                elem_reach = elem_reach + tuple(x for x in atom.reach if x[0])
            elem_look = () if (quant is not None and quant[1] == 0) else atom.look_paths
            if run and self._exact and len(elem_reach) + len(elem_look) > _PATH_CAP:
                # Rule 10: more than 64 paths after a non-empty chain reject.
                raise _ParseRejectError("polynomial_backtracking")
            # P2/R1: a lookaround inside a repeated group is tried in every iteration and can scan
            # the chars of the later ones.
            if quant is not None and quant[1] > 1 and elem_look and self._exact:
                g_all = _merge_intervals(atom.all_chars or atom.first_chars)
                for pf, h in elem_look:
                    if h.o >= 1 and _intervals_intersect(h.set, g_all):
                        raise _ParseRejectError("polynomial_backtracking")
            # `run` does not change until the end of this element, so the walk of a prefix is
            # computed once. `walk` reads the first `_WALK_CAP` entries and whether a further one
            # exists. The key holds the ids of those structures; the memo keeps the entries
            # themselves, so an id cannot be reused while the memo lives.
            walked: dict[tuple, tuple[tuple, tuple]] = {}

            def _walk_once(pf: tuple, run: tuple = run) -> tuple:
                head = pf[: _WALK_CAP + 1]
                key = tuple((id(x), v) for x, v in head)
                hit = walked.get(key)
                if hit is None:
                    hit = (head, self._chain.walk(run, pf))
                    walked[key] = hit
                return hit[1]

            # P2 rule 4: a lookaround body is a continuation of the open run: its reachable repeats
            # (through fixed-width elements the run can absorb) are tried at every split.
            if elem_look and run:
                for pf, h in elem_look:
                    wm = _walk_once(pf)
                    for r in wm:
                        if not _intervals_intersect(r.set, h.set):
                            continue
                        if self._chain.pinned(r.blk, h.all):
                            continue
                        if (h.o + r.o >= 2 or h.p * r.p > _REPEAT_PRODUCT_LIMIT) and self._exact:
                            raise _ParseRejectError("polynomial_backtracking")
            pre = tuple(lp_prefix)
            reach_acc.extend((pre + pf, h, ra0, elem_idx) for pf, h, ra0 in elem_reach)
            look_acc.extend((pre + pf, h) for pf, h in elem_look)
            if elem.min_width > 0 and exs is not None:
                lp_prefix.append((exs, var_width))
            viol_ra = False
            for pf, h, ra in elem_reach:
                eff_run = _walk_once(pf) if pf else run
                for r in eff_run:
                    if not _intervals_intersect(r.set, h.set):
                        continue
                    if r.req is not None and not pf:
                        adv = _advance(r)
                        if adv != r and adv not in adv_new and adv not in run:
                            adv_new.append(adv)
                    pinned = self._chain.pinned(r.blk, h.all)
                    if pinned:
                        continue
                    if not pf:
                        in_p = max(in_p, r.p)
                        in_o = max(in_o, r.o)
                    if h.o + r.o >= 2 or h.p * r.p > _REPEAT_PRODUCT_LIMIT:
                        if (
                            r.req is not None
                            and r.set == r.all
                            and any(not _intervals_intersect(q, h.all) for q in r.req)
                        ):
                            # Option B (rule 6): a rotated entry does not count when the later
                            # repeat cannot match a class that every iteration must contain.
                            continue
                        violated = True
                        viol_ra = viol_ra or ra
                        if h.o >= 1:
                            open_pair = True
                        if not (r.req is not None and any(
                            not _intervals_intersect(q, h.all) for q in r.req
                        )):
                            strict = True
                        max_deg = max(
                            max_deg,
                            h.o + r.o if h.p * r.p <= _REPEAT_PRODUCT_LIMIT else 99,
                        )
            if violated and self._exact:
                # Top-level overlap followed only by nullable elements cannot backtrack. A
                # delimiter-guarded group is the exception: its overlap with the preceding repeat
                # rejects.
                if depth > 0 or guarded_group:
                    raise _ParseRejectError("polynomial_backtracking")
                min_violation_idx = min(min_violation_idx, elem_idx - (0.5 if viol_ra else 0))
                if open_pair:
                    n_viol += 1
                if strict:
                    min_strict_idx = min(min_strict_idx, elem_idx)
            e_tail_p = tuple(
                _RepeatEntry(set=t.set, o=t.o + in_o, p=t.p * in_p, all=t.all, req=t.req,
                             grp=t.grp, oo=t.o >= 1, blk=t.blk, bids=t.bids)
                for t in e_tail
            )
            if elem.min_width > 0:
                run_set = _merge_intervals([iv for r in run for iv in r.set])
                inter = _intersect_intervals(tuple(e_all), run_set)
                # Rule 2: the chain after a required element; a variable-width one carries only
                # own-open entries, a group number keeps its whole group.
                kept = self._chain.cross_step(run, exs, var_width) if len(inter) > 0 else ()
                run = (*kept, *e_tail_p)
            else:
                run = (*run, *e_tail_p, *adv_new)
            if self._exact and len(run) > _CHAIN_CAP:
                raise _ParseRejectError("polynomial_backtracking")
            if head_open:
                head_acc.extend(e_head)
                if elem.min_width > 0:
                    head_open = False
            if atom.is_assertion:
                pass
            elif quant is not None and atom.char_atom and math.isinf(quant[1]):
                prev_open_char = _merge_intervals(e_all)
            else:
                prev_open_char = None
            all_acc.extend(e_all)
            if elem.min_width > 0:
                if atom.char_atom:
                    req_acc.append(_merge_intervals(e_all))
                elif quant is None or quant[0] >= 1:
                    req_acc.extend(atom.req_sets or (_merge_intervals(e_all),))
            elem_is_d.append(quant is None and atom.char_atom)
            elem_sets.append(e_all)
            if atom.has_lookaround:
                branch_lookaround = True
            if atom.empty_ambiguous or (
                quant is not None and quant[0] == 0 and quant[1] > 0 and atom.min_width == 0
            ):
                empty_ambiguous = True
            if not (quant is not None and quant[1] == 0):
                inner_ok = inner_ok and atom.vnodes_ok
                elem_nodes.append(
                    (elem.min_width != elem.max_width, _merge_intervals(e_all), atom.vnodes)
                )

            min_width += elem.min_width
            if math.isinf(max_width) or math.isinf(elem.max_width):
                max_width = math.inf
            else:
                max_width += elem.max_width
            if elem.has_variable_repeat:
                has_variable_repeat = True
            if elem.has_overlapping_alt:
                has_overlapping_alt = True

            if still_can_start and elem.first_chars:
                first_acc.extend(elem.first_chars)
            if elem.min_width > 0:
                still_can_start = False

            if literal_parts is not None:
                if elem.pure_literal is not None:
                    literal_parts.append(elem.pure_literal)
                else:
                    literal_parts = None

        # SEC-19 rule 3: an assertion after the overlap can fail and force backtracking.
        exempt = anchored_start and max_deg <= 2 and n_viol <= 1
        if min_violation_idx < last_required_idx or (
            not exempt and min_strict_idx < last_assert_idx
        ):
            raise _ParseRejectError("polynomial_backtracking")

        # Rule C-2 (AD-13): `D` starts or ends the body, is an unquantified single-character atom
        # (so it sits outside every optional quantifier and alternation branch), and its set is
        # disjoint from the union of every other element's set. A body with a lookaround gets no
        # `D`.
        def _delimiter_at(idx: int) -> tuple[Interval, ...] | None:
            if branch_lookaround or not elem_is_d[idx]:
                return None
            others = [iv for i, ivs in enumerate(elem_sets) if i != idx for iv in ivs]
            dset = elem_sets[idx]
            return None if _intervals_intersect(dset, _merge_intervals(others)) else dset

        # Condition 3 (unambiguous iteration). `D` is disjoint from every other element, so it fixes
        # each iteration's boundaries; one iteration string must also have exactly one parse:
        # - variable-length elements (at every depth; never an element against its own ancestors
        #   or descendants) have pairwise disjoint char sets;
        # - a fixed-length element between two variable-length elements of its branch overlaps no
        #   variable-length element (`a+[ab]b+` parses `aabb` twice); one before the first or
        #   after the last variable-length element is anchored by `D` and may overlap anything;
        # - no optional quantifier applies to a nullable atom (`(?:a?)?` matches the empty string
        #   twice in Python `re`).
        # A node's set covers its descendants' sets, so comparing the roots of each level and
        # taking each child's flag checks every unrelated pair. When it fails the group gets no
        # guard and keeps the nested-quantifier verdict.
        var_idx = [i for i, e in enumerate(elem_nodes) if e[0]]
        first_var = var_idx[0] if var_idx else -1
        last_var = var_idx[-1] if var_idx else -1
        for i, (variable, eset, content) in enumerate(elem_nodes):
            if variable:
                body_nodes.append(_VarNode(eset, content))
            elif first_var < i < last_var and len(eset) > 0:
                body_nodes.append(_VarNode(eset, content, fixed=True))
            else:
                body_nodes.extend(content)
        vnodes_ok = inner_ok and _roots_disjoint(body_nodes)
        # The second pass keeps the delimiter guard; the first pass already decided condition 3.
        unambiguous = self._exact or (not empty_ambiguous and vnodes_ok)
        lead = _delimiter_at(0) if unambiguous and len(elem_sets) >= 2 else None
        trail = _delimiter_at(len(elem_sets) - 1) if unambiguous and len(elem_sets) >= 2 else None
        guard = _DelimiterGuard(lead, trail) if (lead is not None or trail is not None) else None

        return _AtomInfo(
            min_width=min_width,
            max_width=max_width,
            has_variable_repeat=has_variable_repeat,
            has_overlapping_alt=has_overlapping_alt,
            first_chars=_merge_intervals(first_acc),
            pure_literal="".join(literal_parts) if literal_parts is not None else None,
            is_assertion=False,
            head=tuple(head_acc),
            tail=run,
            all_chars=_merge_intervals(all_acc),
            has_lookaround=branch_lookaround,
            empty_ambiguous=empty_ambiguous,
            vnodes_ok=vnodes_ok,
            has_assertion=branch_assertion,
            req_sets=tuple(req_acc),
            reach=tuple((pf, h, ra0 or last_required_idx > oidx) for pf, h, ra0, oidx in reach_acc),
            look_paths=tuple(look_acc),
            guard=guard,
            vnodes=tuple(body_nodes),
            xs=("seq", tuple(branch_xs)),
        )

    def _parse_atom(self, depth: int) -> _AtomInfo:
        ch = self._peek()
        if ch is None or ch in ("*", "+", "?", "{", "}", "]"):
            raise _ParseRejectError("invalid_syntax")
        if ch in ("^", "$"):
            self._pos += 1
            return _AtomInfo(0, 0, False, False, (), None, True, has_assertion=True,
                             is_dollar=ch == "$")
        if ch == ".":
            self._pos += 1
            return _AtomInfo(1, 1, False, False, self._dot_set(), None, False, char_atom=True)
        if ch == "[":
            intervals = self._parse_char_class()
            return _AtomInfo(1, 1, False, False, intervals, None, False, char_atom=True)
        if ch == "(":
            return self._parse_group(depth)
        if ch == "\\":
            return self._parse_escape_outside_class()

        self._pos += 1
        cp = ord(ch)
        return _AtomInfo(1, 1, False, False, ((cp, cp),), ch, False, char_atom=True)

    def _parse_group(self, depth: int) -> _AtomInfo:
        self._pos += 1  # consume '('
        if self._peek() != "?":
            return self._parse_alternation(depth + 1, expect_close_paren=True)

        self._pos += 1  # consume '?'
        nxt = self._peek()
        if nxt is None:
            raise _ParseRejectError("invalid_syntax")

        if nxt == ":":
            self._pos += 1
            return self._parse_alternation(depth + 1, expect_close_paren=True)

        if nxt in ("=", "!"):
            self._pos += 1
            start = self._pos
            body = self._parse_alternation(depth + 1, expect_close_paren=True)
            classes, dollar = self._simple_look_body(start, self._pos - 1)
            return _AtomInfo(0, 0, False, False, (), None, True, has_lookaround=True,
                             has_assertion=True,
                             look_paths=tuple((pf, h) for pf, h, _ in body.reach) + body.look_paths,
                             look_kind=nxt,
                             look_first=tuple(body.first_chars), look_min=int(body.min_width),
                             look_classes=classes, look_dollar=dollar)

        if nxt == "<":
            after = self._peek(1)
            if after in ("=", "!"):
                self._pos += 2
                body = self._parse_alternation(depth + 1, expect_close_paren=True)
                if body.min_width != body.max_width or not math.isfinite(body.max_width):
                    raise _ParseRejectError("variable_width_lookbehind")
                return _AtomInfo(0, 0, False, False, (), None, True, has_lookaround=True,
                                 has_assertion=True,
                                 look_paths=tuple((pf, h) for pf, h, _ in body.reach) + body.look_paths)
            raise _ParseRejectError("named_capture_group")

        if nxt == "P":
            after = self._peek(1)
            if after == "=":
                raise _ParseRejectError("named_backreference")
            if after == "<":
                raise _ParseRejectError("named_capture_group")
            raise _ParseRejectError("non_portable_group")

        if nxt in _FLAG_CHARS:
            scan = self._pos
            while scan < self._length and self._pattern[scan] in _FLAG_CHARS:
                scan += 1
            if scan < self._length and self._pattern[scan] in (":", ")"):
                raise _ParseRejectError("inline_flags")
            raise _ParseRejectError("invalid_syntax")

        raise _ParseRejectError("non_portable_group")

    def _simple_look_body(self, start: int, end: int) -> tuple[tuple[Interval, ...] | None, bool]:
        """Union of classes when every top-level branch of pattern[start:end] is one char atom
        or `$` (parsed again with a scratch parser), else None."""
        text = self._pattern[start:end]
        classes: list[Interval] = []
        dollar = False
        depth = 0
        parts: list[str] = []
        cur = ''
        i = 0
        in_cls = False
        while i < len(text):
            c = text[i]
            if c == '\\':
                cur += text[i:i + 2]; i += 2; continue
            if in_cls:
                in_cls = c != ']'; cur += c; i += 1; continue
            if c == '[':
                in_cls = True
            elif c == '(':
                depth += 1
            elif c == ')':
                depth -= 1
            elif c == '|' and depth == 0:
                parts.append(cur); cur = ''; i += 1; continue
            cur += c; i += 1
        parts.append(cur)
        for part in parts:
            if part == '$':
                dollar = True
                continue
            sub = _PortableRegexParser(part, self._lang, False)
            try:
                info = sub._parse_atom(0)
            except _ParseRejectError:
                return None, False
            if sub._pos != len(part) or not info.char_atom:
                return None, False
            classes.extend(info.first_chars)
        return _merge_intervals(classes), dollar

    def _parse_escape_outside_class(self) -> _AtomInfo:
        self._pos += 1  # consume '\'
        ch = self._peek()
        if ch is None:
            raise _ParseRejectError("invalid_syntax")

        if ch in ("p", "P") and self._peek(1) == "{":
            raise _ParseRejectError("unicode_property_escape")
        if ch in ("w", "W", "d", "D"):
            raise _ParseRejectError("shorthand_char_class")
        if ch in ("b", "B"):
            if self._lang == "ru":
                raise _ParseRejectError("word_boundary_ru")
            self._pos += 1
            return _AtomInfo(0, 0, False, False, (), None, True, has_assertion=True)
        if "1" <= ch <= "9":
            raise _ParseRejectError("backreference")
        if ch in ("k", "g") and self._peek(1) == "<":
            raise _ParseRejectError("named_backreference")
        if ch == "s":
            self._pos += 1
            return _AtomInfo(1, 1, False, False, self._ws_set(), None, False, char_atom=True)
        if ch == "S":
            self._pos += 1
            return _AtomInfo(
                1, 1, False, False, self._non_ws_set(), None, False, char_atom=True
            )

        cp = self._consume_single_char_escape(in_char_class=False)
        return _AtomInfo(1, 1, False, False, ((cp, cp),), chr(cp), False, char_atom=True)

    def _consume_single_char_escape(self, *, in_char_class: bool) -> int:
        ch = self._peek()
        assert ch is not None
        self._pos += 1
        simple: dict[str, int] = {
            "n": 0x0A,
            "r": 0x0D,
            "t": 0x09,
            "f": 0x0C,
            "v": 0x0B,
        }
        if ch in simple:
            return simple[ch]
        if ch == "b":
            if in_char_class:
                return 0x08
            raise _ParseRejectError("invalid_syntax")
        if ch == "0":
            nxt = self._peek(0)
            if nxt is not None and _is_ascii_digit(nxt):
                raise _ParseRejectError("invalid_syntax")
            return 0x00
        if ch == "x":
            h1 = self._peek(0)
            h2 = self._peek(1)
            if h1 is not None and h2 is not None and _is_hex_digit(h1) and _is_hex_digit(h2):
                self._pos += 2
                return int(h1 + h2, 16)
            raise _ParseRejectError("invalid_syntax")
        if ch == "u":
            hex_chars = [self._peek(i) for i in range(4)]
            if not all(h is not None and _is_hex_digit(h) for h in hex_chars):
                raise _ParseRejectError("invalid_syntax")
            cp = int("".join(h for h in hex_chars if h is not None), 16)
            if 0xD800 <= cp <= 0xDFFF:
                # JS 'u' mode joins surrogate-pair escapes; Python does not.
                raise _ParseRejectError("non_portable_escape")
            self._pos += 4
            return cp
        if ch == "-":
            if in_char_class:
                return 0x2D
            raise _ParseRejectError("invalid_syntax")
        if ch in _PORTABLE_SYNTAX_ESCAPES:
            return ord(ch)
        if ch in _NON_PORTABLE_ESCAPES:
            raise _ParseRejectError("non_portable_escape")
        raise _ParseRejectError("invalid_syntax")

    def _parse_char_class(self) -> tuple[Interval, ...]:
        self._pos += 1  # consume '['
        negated = False
        if self._peek() == "^":
            negated = True
            self._pos += 1

        items: list[tuple[int | None, tuple[Interval, ...]]] = []
        first = True

        while self._pos < self._length:
            ch = self._peek()
            assert ch is not None
            if ch == "]":
                if first:
                    raise _ParseRejectError("invalid_syntax")
                self._pos += 1
                flat: list[Interval] = []
                for _, ivs in items:
                    flat.extend(ivs)
                merged = _merge_intervals(flat)
                return _complement_intervals(merged) if negated else merged
            first = False

            cur_cp, cur_ivs = self._parse_class_atom()

            if self._peek() == "-" and self._peek(1) not in ("]", None):
                if cur_cp is None:
                    raise _ParseRejectError("invalid_syntax")
                self._pos += 1  # consume '-'
                end_cp, _ = self._parse_class_atom()
                if end_cp is None or cur_cp > end_cp:
                    raise _ParseRejectError("invalid_syntax")
                items.append((None, ((cur_cp, end_cp),)))
                continue

            items.append((cur_cp, cur_ivs))

        raise _ParseRejectError("invalid_syntax")

    def _parse_class_atom(self) -> tuple[int | None, tuple[Interval, ...]]:
        ch = self._peek()
        if ch is None:
            raise _ParseRejectError("invalid_syntax")
        if ch == "\\":
            self._pos += 1
            esc = self._peek()
            if esc is None:
                raise _ParseRejectError("invalid_syntax")
            if esc in ("p", "P") and self._peek(1) == "{":
                raise _ParseRejectError("unicode_property_escape")
            if esc in ("w", "W", "d", "D"):
                raise _ParseRejectError("shorthand_char_class")
            if esc == "s":
                self._pos += 1
                return (None, self._ws_set())
            if esc == "S":
                self._pos += 1
                return (None, self._non_ws_set())
            cp = self._consume_single_char_escape(in_char_class=True)
            return (cp, ((cp, cp),))

        self._pos += 1
        cp = ord(ch)
        return (cp, ((cp, cp),))

    def _parse_quantifier(self) -> tuple[int, float] | None:
        ch = self._peek()
        bounds: tuple[int, float] | None = None

        if ch == "*":
            self._pos += 1
            bounds = (0, math.inf)
        elif ch == "+":
            self._pos += 1
            bounds = (1, math.inf)
        elif ch == "?":
            self._pos += 1
            bounds = (0, 1)
        elif ch == "{":
            saved = self._pos
            self._pos += 1
            min_chars: list[str] = []
            while self._pos < self._length and _is_ascii_digit(self._pattern[self._pos]):
                min_chars.append(self._pattern[self._pos])
                self._pos += 1
            if not min_chars:
                self._pos = saved
                return None
            min_val = int("".join(min_chars))
            if min_val > _MAX_QUANTIFIER_BOUND:
                raise _ParseRejectError("quantifier_too_large")
            if self._peek() == "}":
                self._pos += 1
                bounds = (min_val, min_val)
            elif self._peek() == ",":
                self._pos += 1
                max_chars: list[str] = []
                while self._pos < self._length and _is_ascii_digit(self._pattern[self._pos]):
                    max_chars.append(self._pattern[self._pos])
                    self._pos += 1
                if self._peek() != "}":
                    self._pos = saved
                    return None
                self._pos += 1
                if not max_chars:
                    bounds = (min_val, math.inf)
                else:
                    max_val = int("".join(max_chars))
                    if max_val < min_val:
                        raise _ParseRejectError("invalid_syntax")
                    if max_val > _MAX_QUANTIFIER_BOUND:
                        raise _ParseRejectError("quantifier_too_large")
                    bounds = (min_val, max_val)
            else:
                self._pos = saved
                return None

        if bounds is None:
            return None

        if self._peek() == "?":
            self._pos += 1
        after = self._peek()
        if after in ("+", "*", "?"):
            raise _ParseRejectError("invalid_syntax")
        if after == "{":
            saved = self._pos
            if self._parse_quantifier() is not None:
                raise _ParseRejectError("invalid_syntax")
            self._pos = saved

        return bounds


# Exact ECMA-262 `/u` `\s` code-point set and its exact Unicode complement (`\S`), both built
# from `WHITESPACE_EXACT_INTERVALS` (one source; the divergence sweep checks that table).
_JS_WS_CLASS_BODY = class_body(_WHITESPACE_EXACT_INTERVALS)
_JS_NON_WS_CLASS_BODY = class_body(_NON_WHITESPACE_EXACT_INTERVALS)


def translate_portable_ecma_pattern(pattern: str) -> str:
    """Translate a `check_regex_safety`-validated pattern to JS `RegExp(..., 'u')` semantics.

    Rewrites, for Python `re`: `\\s` / `\\S` to the exact ECMA-262 whitespace set (inside and
    outside character classes), `.` to `[^\\n\\r\\u2028\\u2029]`, and `$` to `\\Z` (JS `$`
    without the `m` flag). `^` already matches only at the start without `re.MULTILINE`.
    """
    out: list[str] = []
    in_class = False
    i = 0
    length = len(pattern)
    while i < length:
        ch = pattern[i]
        if ch == "\\" and i + 1 < length:
            nxt = pattern[i + 1]
            if nxt == "s":
                out.append(_JS_WS_CLASS_BODY if in_class else f"[{_JS_WS_CLASS_BODY}]")
                i += 2
                continue
            if nxt == "S":
                out.append(_JS_NON_WS_CLASS_BODY if in_class else f"[^{_JS_WS_CLASS_BODY}]")
                i += 2
                continue
            out.append(pattern[i : i + 2])
            i += 2
            continue
        if ch == "[" and not in_class:
            in_class = True
            out.append(ch)
            i += 1
            if i < length and pattern[i] == "^":
                out.append("^")
                i += 1
            if i < length and pattern[i] == "]":
                out.append("]")
                i += 1
            continue
        if ch == "]" and in_class:
            in_class = False
            out.append(ch)
            i += 1
            continue
        if not in_class:
            if ch == "$":
                out.append(r"\Z")
                i += 1
                continue
            if ch == ".":
                out.append(r"[^\n\r\u2028\u2029]")
                i += 1
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def compile_portable_ecma_regex(pattern: str) -> re.Pattern[str]:
    """Compile a portable-dialect pattern with Python `re` using JS-identical semantics.

    Does not run `check_regex_safety`; callers must validate first. Compiles with `re.ASCII`
    (no Unicode-aware `\\b`), after `translate_portable_ecma_pattern`.
    """
    return re.compile(translate_portable_ecma_pattern(pattern), re.ASCII)



_QUANT_START_RE = re.compile(r"[*+?]|\{[0-9]")


def _inline_groups(pattern: str) -> str:
    """Rule C-2 (SEC-19): replace every unquantified, single-branch, non-lookaround group by its
    body, so `X(Y)`, `(X)Y` and `XY` get one polynomial verdict. Input passed pass 1 (valid)."""
    n = len(pattern)

    def scan(i: int, in_group: bool) -> tuple[str, int, bool]:
        """Return (text, index after the closing paren or end, saw top-level `|`)."""
        out: list[str] = []
        bar = False
        while i < n:
            c = pattern[i]
            if c == "\\":
                out.append(pattern[i : i + 2])
                i += 2
            elif c == "[":
                j = i + 1
                if j < n and pattern[j] == "^":
                    j += 1
                if j < n and pattern[j] == "]":
                    j += 1
                while j < n and pattern[j] != "]":
                    j += 2 if pattern[j] == "\\" else 1
                out.append(pattern[i : j + 1])
                i = j + 1
            elif c == "(":
                head_end = i + 1
                if pattern.startswith("(?", i):
                    head_end = i + 3 if pattern[i + 2 : i + 3] in (":", "=", "!") else i + 4
                head = pattern[i:head_end]
                body, i, inner_bar = scan(head_end, True)
                plain = head in ("(", "(?:")
                quantified = i < n and _QUANT_START_RE.match(pattern, i) is not None
                if plain and not inner_bar and not quantified:
                    out.append(body)
                else:
                    out.append(head + body + ")")
            elif c == ")" and in_group:
                return "".join(out), i + 1, bar
            else:
                if c == "|":
                    bar = True
                out.append(c)
                i += 1
        return "".join(out), i, bar

    return scan(0, False)[0]


@lru_cache(maxsize=_MAX_CACHE_ENTRIES)
def _check_regex_safety_cached(pattern: str, lang: Lang | None) -> RegexSafetyResult:
    try:
        _PortableRegexParser(pattern, lang, False).parse_full()
        _PortableRegexParser(_inline_groups(pattern), lang, True).parse_full()
    except _ParseRejectError as exc:
        return RegexSafetyResult(ok=False, reason=exc.reason)

    try:
        re.compile(pattern)
    except (re.error, OverflowError):
        return RegexSafetyResult(ok=False, reason="invalid_syntax")

    return _OK_RESULT


_LANG_TRIM_RE = re.compile(f"^[{_JS_WS_CLASS_BODY}]+|[{_JS_WS_CLASS_BODY}]+$")


def _normalize_lang(raw: object) -> Lang | None:
    """Trim (Unicode whitespace) -> ASCII lowercase -> primary subtag before `-` or `_`."""
    if not isinstance(raw, str):
        return None
    trimmed = _LANG_TRIM_RE.sub("", raw)
    lowered = "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in trimmed)
    primary = re.split(r"[-_]", lowered, maxsplit=1)[0]
    return primary  # type: ignore[return-value]


def check_regex_safety(
    pattern: str,
    opts: RegexSafetyOptions | None = None,
) -> RegexSafetyResult:
    """Validate a regex pattern against portable dialect and static ReDoS rules.

    Results for patterns within `MAX_REGEX_LENGTH` are memoized in a bounded
    1024-entry LRU cache. Runs synchronously without spawning subprocesses.

    Args:
        pattern: Raw regex pattern string.
        opts: Optional language configuration.

    Returns:
        Frozen `RegexSafetyResult(ok=True)` or `RegexSafetyResult(ok=False, reason=...)`.
    """
    if not isinstance(pattern, str):
        return RegexSafetyResult(ok=False, reason="invalid_syntax")
    if len(pattern) == 0:
        return RegexSafetyResult(ok=False, reason="empty_pattern")
    if len(pattern) > MAX_REGEX_LENGTH:
        return RegexSafetyResult(ok=False, reason="pattern_too_long")

    lang = _normalize_lang(opts.lang if opts is not None else None)
    return _check_regex_safety_cached(pattern, lang)


__all__ = [
    "MAX_REGEX_LENGTH",
    "REDOS_PROBE_MS",
    "START_ALLOWANCE_MS",
    "RegexSafetyOptions",
    "RegexSafetyResult",
    "check_regex_safety",
    "compile_portable_ecma_regex",
    "translate_portable_ecma_pattern",
]
