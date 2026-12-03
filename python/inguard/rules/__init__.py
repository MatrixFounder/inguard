"""Portable YAML rule-pack loader, L1 `match_view` scanner, and isolated
subprocess ReDoS linter package.

Mirrors `ts/src/rules/index.ts` rule-for-rule:
- Parses `inguard.rules/1` YAML files or inline YAML strings (`yaml.safe_load`
  with duplicate-key rejection).
- Expands `{{WB_L}}` -> `(?<![А-Яа-яЁёA-Za-z0-9_])` and `{{WB_R}}` ->
  `(?![А-Яа-яЁёA-Za-z0-9_])`, enforces `_redos.check_regex_safety`, and compiles
  with portable ECMA-262 `/u` semantics (no `re.IGNORECASE`) into a frozen `RulePack`.
- Evaluates compiled rules against the L1 view of each unit (rule C-15: raw pre-pass, `normalize`,
  `match_view`, gap fold; built by `_build_l1_targets`),
  maps normalized offsets back to raw unit code points via `map_norm_span_to_raw`,
  and emits L1 `Finding` tuples (`severity=None`).
- Runs `_redos.check_regex_safety` plus isolated `subprocess` ReDoS probes
  (`REDOS_PROBE_MS = 50`, `START_ALLOWANCE_MS = 2000`, `SIGKILL`) in `lint_rule_pack`.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import unicodedata
from typing import Any, Literal

import yaml

from inguard._redos import (
    REDOS_PROBE_MS,
    START_ALLOWANCE_MS,
    RegexSafetyOptions,
    check_regex_safety,
    compile_portable_ecma_regex,
    translate_portable_ecma_pattern,
)
from inguard._schemas import validate_schema
from inguard._yaml_gate import (
    has_yaml_directive,
    has_yaml_raw_hazard,
    scan_yaml_events,
)
from inguard._unicode_sets import WHITESPACE_EXACT_SET
from inguard._types import CHANNELS, Doc, Finding, Lang, Span, Unit
from inguard.normalize import NormalizedText, map_norm_span_to_raw, match_view, normalize
from inguard.normalize import _is_divergent


@dataclass(frozen=True)
class CompiledRule:
    """Single compiled L1 rule entry inside a `RulePack`."""

    id: str
    family: str
    pattern: str
    description: str | None = None


@dataclass(frozen=True)
class RulePack:
    """Immutable compiled YAML rule pack (`inguard.rules/1`)."""

    schema: Literal["inguard.rules/1"]
    pack: str
    lang: Lang
    version: str
    rules: tuple[CompiledRule, ...] = ()


@dataclass(frozen=True)
class LintRuleError:
    """Single rule validation or ReDoS probe failure."""

    rule_id: str
    reason: str


@dataclass(frozen=True)
class LintOptions:
    """Optional timeout budgets for `lint_rule_pack` subprocess probes."""

    probe_ms: int | float = REDOS_PROBE_MS
    start_allowance_ms: int | float = START_ALLOWANCE_MS


@dataclass(frozen=True)
class LintResult:
    """Aggregate verdict returned by `lint_rule_pack`."""

    ok: bool
    errors: tuple[LintRuleError, ...] = ()


_WB_L_MACRO = "{{WB_L}}"
_WB_R_MACRO = "{{WB_R}}"
_WB_L_EXPANSION = "(?<![А-Яа-яЁёA-Za-z0-9_])"
_WB_R_EXPANSION = "(?![А-Яа-яЁёA-Za-z0-9_])"
_GAP_MACRO = "{{GAP}}"
_GAP_EXPANSION = "(?:[ \\t]*\\n[ \\t]*|[ \\t]+)"

_ID_RE = re.compile(r"^[a-z0-9._-]{1,64}\Z")
_VERSION_BAD_RE = re.compile(r"[\x00-\x1f\x7f\u2028\u2029\u0085]")
_QUANT_PROBE_CHAR_RE = re.compile(r"^[A-Za-zА-Яа-яЁё0-9]\Z")
_TOP_LEVEL_KEYS = frozenset({"schema", "pack", "lang", "version", "rules"})
_RULE_KEYS = frozenset({"id", "family", "description", "pattern"})
_LANG_SET = frozenset({"ru", "en"})
_CHANNEL_SET = frozenset(CHANNELS)
_BASE_PROBE_CHARS = frozenset({"a", " ", "а", "о", "\t", "\u2800", "\u0085", "\u0301"})

class _UniqueKeySafeLoader(yaml.SafeLoader):
    """YAML SafeLoader: duplicate keys rejected, every plain scalar stays a string (failsafe)."""

    yaml_implicit_resolvers: dict[Any, Any] = {}  # noqa: RUF012


_GUARDED_SCALAR_KEYS = frozenset({"schema", "pack", "lang", "version", "id", "family"})
# Plain scalars that YAML 1.1 or 1.2 would resolve to a non-string (bool/null/number/timestamp).
_NON_STRING_PLAIN_RE = re.compile(
    r"^(?:|~|null|Null|NULL|y|Y|yes|Yes|YES|n|N|no|No|NO|true|True|TRUE|false|False|FALSE|"
    r"on|On|ON|off|Off|OFF|"
    r"[-+]?(?:[0-9][0-9_]*|0x[0-9a-fA-F_]+|0o?[0-7_]+|0b[01_]+)|"
    r"[-+]?(?:[0-9][0-9_]*)?\.[0-9_]*(?:[eE][-+]?[0-9]+)?|"
    r"[-+]?[0-9][0-9_]*(?:\.[0-9_]*)?[eE][-+]?[0-9]+|"
    r"[-+]?[0-9][0-9_]*(?::[0-5]?[0-9])+(?:\.[0-9_]*)?|"
    r"[-+]?\.(?:inf|Inf|INF)|\.(?:nan|NaN|NAN)|"
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}.*)\Z"
)


def _construct_unique_mapping(
    loader: yaml.SafeLoader, node: yaml.nodes.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if (
            key in _GUARDED_SCALAR_KEYS
            and isinstance(value_node, yaml.nodes.ScalarNode)
            and value_node.style is None
            and _NON_STRING_PLAIN_RE.match(value_node.value) is not None
        ):
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                f"plain scalar for {key!r} must be a quoted string, got {value_node.value!r}",
                value_node.start_mark,
            )
        if key in mapping:
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                f"found duplicate key {key!r}",
                key_node.start_mark,
            )
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_UniqueKeySafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping
)


def _build_base_probe_inputs() -> tuple[str, ...]:
    out: list[str] = []
    for ch in ("a", " ", "а", "о", "\t", "\u2800", "\u0085", "\u0301"):
        out.append((ch * 2000) + "!")
        out.append(((ch + " ") * 1000) + "!")
    out.append("а" * 34)
    out.append(("a" * 34) + "!")
    out.append(("слово " * 400) + "!")
    out.append(("word " * 400) + "!")
    out.append(("system: " * 300) + "!")
    out.append(("игнорируй " * 300) + "!")
    out.append(("ignore " * 300) + "!")
    out.append("<|" + ("a" * 2000))
    return tuple(out)


_BASE_PROBES: tuple[str, ...] = _build_base_probe_inputs()

# Per-rule time is child CPU time (`time.process_time`), not wall time (Q-14): on a loaded host the
# scheduler can stretch the wall time of a clean rule past `REDOS_PROBE_MS` and reject it falsely,
# while a catastrophic pattern is CPU-bound and is still measured in full. The outer kill
# (`START_ALLOWANCE_MS`, in `_run_probe_batch`) stays wall-clock. TS twin: `PROBE_WORKER_JS`.
_PROBE_WORKER_PY = """
import json, re, sys, time
try:
    req = json.loads(sys.stdin.read())
except Exception:
    sys.stdout.write(json.dumps({"ok": False, "error": "bad_request"}))
    sys.exit(0)
# P-4: the kernel bounds this child even if the parent dies (re holds the GIL, so no thread can).
# Soft == hard: Linux sends SIGKILL at N CPU seconds; macOS sends SIGXCPU (default: terminate, core
# dump on some systems). An ignored or blocked SIGXCPU survives exec and macOS never escalates, so
# restore the default disposition and unblock it first. POSIX only; on Windows `resource` is absent
# and only the parent's timeout applies (unchanged).
try:
    import resource, signal
    _lim = int(req.get("cpuLimitS", 0))
    if _lim > 0:
        try:
            signal.signal(signal.SIGXCPU, signal.SIG_DFL)
            signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGXCPU})
        except (AttributeError, ValueError, OSError):
            pass
        resource.setrlimit(resource.RLIMIT_CPU, (_lim, _lim))
except (ImportError, ValueError, OSError):
    pass
base_probes = req.get("baseProbes", [])
results = []
for item in req.get("rules", []):
    t0 = time.process_time()
    try:
        rx = re.compile(item["pattern"], re.ASCII)
    except re.error:
        results.append({"id": item["id"], "ok": False, "error": "invalid_syntax"})
        continue
    probes = list(base_probes)
    probes.extend(item.get("probes", []))
    for ch in item.get("extraChars", []):
        probes.append((ch * 2000) + "!")
        probes.append(((ch + " ") * 1000) + "!")
    for p in probes:
        rx.search(p)
    ms = (time.process_time() - t0) * 1000.0
    results.append({"id": item["id"], "ok": True, "ms": ms})
sys.stdout.write(json.dumps({"ok": True, "results": results}))
"""


def _expand_boundary_macros(pattern: str) -> str:
    return (
        pattern.replace(_WB_L_MACRO, _WB_L_EXPANSION)
        .replace(_WB_R_MACRO, _WB_R_EXPANSION)
        .replace(_GAP_MACRO, _GAP_EXPANSION)
    )


@lru_cache(maxsize=512)
def _compile_cached_rule_regex(expanded: str) -> re.Pattern[str]:
    return compile_portable_ecma_regex(expanded)


_WS_SET = WHITESPACE_EXACT_SET
_PROBE_TARGET_LEN = 2000
_PROBE_MIN_LEN = 256
_PROBE_TOTAL_CAP = 120000
_PROBE_TERMINATORS = ("!", "#", "~", "\x01")
_INF = float("inf")


class _ProbeParser:
    """Tiny parser over a `check_regex_safety`-validated pattern (C-2: probes from parsed pattern)."""

    def __init__(self, src: str) -> None:
        self.s = src
        self.i = 0
        self.n = len(src)

    def parse(self) -> Any:
        node = self._alt()
        if self.i != self.n:
            raise ValueError("trailing pattern")
        return node

    def _alt(self) -> Any:
        branches = [self._seq()]
        while self.i < self.n and self.s[self.i] == "|":
            self.i += 1
            branches.append(self._seq())
        return ("alt", branches) if len(branches) > 1 else branches[0]

    def _seq(self) -> Any:
        items: list[Any] = []
        while self.i < self.n and self.s[self.i] not in "|)":
            items.append(self._quant(self._atom()))
        return ("seq", items)

    def _atom(self) -> Any:
        c = self.s[self.i]
        if c == "(":
            self.i += 1
            zero = False
            if self.s.startswith("?", self.i):
                if self.s.startswith("?:", self.i):
                    self.i += 2
                elif self.s.startswith(("?=", "?!"), self.i):
                    self.i += 2
                    zero = True
                elif self.s.startswith(("?<=", "?<!"), self.i):
                    self.i += 3
                    zero = True
                elif self.s.startswith("?<", self.i):
                    self.i = self.s.index(">", self.i) + 1
                else:
                    raise ValueError("group")
            inner = self._alt()
            if self.i >= self.n or self.s[self.i] != ")":
                raise ValueError("unclosed group")
            self.i += 1
            return ("zero",) if zero else ("group", inner)
        if c == "[":
            return self._class()
        if c == "\\":
            return self._escape(False)
        self.i += 1
        if c == ".":
            return ("lit", "a")
        if c in "^$":
            return ("zero",)
        return ("lit", c)

    def _escape(self, in_class: bool) -> Any:
        self.i += 1
        e = self.s[self.i]
        self.i += 1
        simple = {"t": "\t", "n": "\n", "r": "\r", "f": "\f", "v": "\v", "0": "\0"}
        if e in simple:
            return ("lit", simple[e])
        if e == "s":
            return ("ws",) if in_class else ("lit", " ")
        if e == "S":
            return ("nws",) if in_class else ("lit", "a")
        if e in "dDwW":
            return ("lit", "a")
        if e in "bB":
            return ("lit", "\b") if in_class else ("zero",)
        if e == "u":
            if self.s.startswith("{", self.i):
                j = self.s.index("}", self.i)
                cp = int(self.s[self.i + 1 : j], 16)
                self.i = j + 1
            else:
                cp = int(self.s[self.i : self.i + 4], 16)
                self.i += 4
            return ("lit", chr(cp))
        if e == "x":
            cp = int(self.s[self.i : self.i + 2], 16)
            self.i += 2
            return ("lit", chr(cp))
        return ("lit", e)

    def _class(self) -> Any:
        self.i += 1
        neg = False
        if self.i < self.n and self.s[self.i] == "^":
            neg = True
            self.i += 1
        ranges: list[tuple[int, int]] = []
        ws = nws = False
        while self.i < self.n and self.s[self.i] != "]":
            if self.s[self.i] == "\\":
                item = self._escape(True)
            else:
                item = ("lit", self.s[self.i])
                self.i += 1
            if item[0] == "ws":
                ws = True
                continue
            if item[0] == "nws":
                nws = True
                continue
            lo = ord(item[1])
            hi = lo
            if self.i + 1 < self.n and self.s[self.i] == "-" and self.s[self.i + 1] != "]":
                self.i += 1
                if self.s[self.i] == "\\":
                    hi_item = self._escape(True)
                    hi = ord(hi_item[1]) if hi_item[0] == "lit" else lo
                else:
                    hi = ord(self.s[self.i])
                    self.i += 1
            ranges.append((lo, hi))
        self.i += 1
        return ("class", neg, ranges, ws, nws)

    def _quant(self, atom: Any) -> Any:
        if self.i >= self.n:
            return atom
        c = self.s[self.i]
        lo: float
        hi: float
        if c == "*":
            lo, hi = 0, _INF
            self.i += 1
        elif c == "+":
            lo, hi = 1, _INF
            self.i += 1
        elif c == "?":
            lo, hi = 0, 1
            self.i += 1
        elif c == "{":
            j = self.s.find("}", self.i)
            body = self.s[self.i + 1 : j]
            parts = body.split(",")
            lo = int(parts[0])
            hi = lo if len(parts) == 1 else (_INF if parts[1] == "" else int(parts[1]))
            self.i = j + 1
        else:
            return atom
        if self.i < self.n and self.s[self.i] == "?":
            self.i += 1
        return ("quant", atom, lo, hi)


def _class_has(node: Any, cp: int) -> bool:
    _, neg, ranges, ws, nws = node
    hit = any(lo <= cp <= hi for lo, hi in ranges) or (ws and cp in _WS_SET) or (nws and cp not in _WS_SET)
    return hit != neg


def _class_rep(node: Any) -> str:
    _, neg, ranges, ws, nws = node
    if not neg:
        if ranges:
            return chr(ranges[0][0])
        return " " if ws else "a"
    for cand in ("a", "!", "1", " ", "\n", "я"):
        if _class_has(node, ord(cand)):
            continue
        return cand
    return "a"


def _shortest(node: Any) -> str:
    kind = node[0]
    if kind == "lit":
        return str(node[1])
    if kind == "class":
        return _class_rep(node)
    if kind == "group":
        return _shortest(node[1])
    if kind == "alt":
        best = [_shortest(b) for b in node[1]]
        return min(best, key=len)
    if kind == "seq":
        return "".join(_shortest(x) for x in node[1])
    if kind == "quant":
        return _shortest(node[1]) * int(node[2])
    return ""


def _expand(node: Any, half: bool = False) -> str:
    """Whole-pattern probe body: quantified elements repeated, optional ones included once."""
    kind = node[0]
    if kind in ("lit", "class"):
        return _shortest(node)
    if kind == "group":
        return _expand(node[1], half)
    if kind == "alt":
        return min((_expand(b, half) for b in node[1]), key=len)
    if kind == "seq":
        return "".join(_expand(x, half) for x in node[1])
    if kind == "quant":
        body = _expand(node[1], half)
        lo, hi = node[2], node[3]
        if not body:
            return ""
        if hi > 1:
            reps = max(int(lo), -(-1000 // len(body)))
            # `half`: bounded repeats use half their upper bound, so adjacent bounded repeats that
            # share a character set can split the run in many ways (multi-chain backtracking)
            if half and hi != _INF:
                reps = max(int(lo), -(-int(hi) // 2))
            if hi != _INF:
                reps = min(reps, int(hi))
            reps = max(1, min(reps, max(1, 3000 // len(body))))
            return body * reps
        return body
    return ""


def _probe_bodies(node: Any) -> list[str]:
    if node[0] == "group" and node[1][0] == "alt":
        return list(dict.fromkeys(_shortest(b) for b in node[1][1]))
    return [_shortest(node)]


def _collect_quantified_bodies(node: Any, out: list[str]) -> None:
    kind = node[0]
    if kind == "quant":
        if node[3] > 1:
            for b in _probe_bodies(node[1]):
                if b:
                    out.append(b)
        _collect_quantified_bodies(node[1], out)
    elif kind == "group":
        _collect_quantified_bodies(node[1], out)
    elif kind in ("alt", "seq"):
        for child in node[1]:
            _collect_quantified_bodies(child, out)


def _terminator(pattern_source: str) -> str:
    """A terminator that occurs nowhere in the pattern source, so it cannot complete a match."""
    for cand in _PROBE_TERMINATORS:
        if cand not in pattern_source:
            return cand
    return "\x02"


def _build_pattern_probes(expanded_pattern: str) -> list[str]:
    """Probe inputs from the parsed pattern: repeated shortest element bodies + whole-pattern probe."""
    try:
        ast = _ProbeParser(expanded_pattern).parse()
    except (ValueError, IndexError):
        return []
    bodies: list[str] = []
    _collect_quantified_bodies(ast, bodies)
    probes: list[str] = []
    unique = list(dict.fromkeys(bodies))
    # Every distinct quantified body is probed; the budget is an input-length cap shared by all.
    per_probe = max(
        _PROBE_MIN_LEN, min(_PROBE_TARGET_LEN, _PROBE_TOTAL_CAP // max(1, len(unique)))
    )
    term = _terminator(expanded_pattern)
    for body in unique:
        reps = max(1, -(-per_probe // len(body)))
        probes.append(body * reps + term)
    # Whole-pattern probes drop the last code point (the tail the match needs) and end with the
    # terminator, so the match can never complete and the engine must exhaust its backtracking.
    whole = _expand(ast)[:-1]
    if whole:
        probes.append(whole + term)
    half_body = _expand(ast, True)[:-1]
    if half_body and half_body != whole:
        probes.append(half_body * max(1, min(64, -(-_PROBE_TARGET_LEN // len(half_body)))) + term)
    return probes


def _is_unfoldable_cp(cp: int, en_pack: bool) -> bool:
    """Code points the L1 view can never contain: A-Z, А-Я, Ё, ё, the C-15 gap-fold and
    raw pre-pass sets, U+2028/U+2029 (`normalize` maps them to a line feed), and for EN packs
    every precomposed Latin letter that step 4 folds."""
    if en_pack and 0xC0 <= cp <= 0x10FFFF and cp not in range(0xD800, 0xE000):
        if _diacritic_fold(chr(cp)) is not None:
            return True
    return (
        0x41 <= cp <= 0x5A
        or 0x410 <= cp <= 0x42F
        or cp in (0x401, 0x451, 0x2028, 0x2029)
        or (cp <= 0x10FFFF and (chr(cp) in L1_GAP_FOLD or chr(cp) in L1_RAW_PREPASS))
    )


def _has_unfoldable_literal(pattern: str, en_pack: bool) -> bool:
    """True if the pattern (macros intact) holds literals, written raw or as `\\x`/`\\u` escapes,
    that the lowercased ё-folded view never has."""
    i = 0
    n = len(pattern)
    while i < n:
        ch = pattern[i]
        if ch == "\\":
            nxt = pattern[i + 1] if i + 1 < n else ""
            cp = -1
            width = 2
            if nxt == "v":
                cp = 0x0B
            elif nxt == "f":
                cp = 0x0C
            elif nxt == "x" and re.fullmatch(r"[0-9A-Fa-f]{2}", pattern[i + 2 : i + 4]):
                cp, width = int(pattern[i + 2 : i + 4], 16), 4
            elif nxt == "u" and pattern[i + 2 : i + 3] == "{":
                j = pattern.find("}", i + 3)
                if j > 0 and re.fullmatch(r"[0-9A-Fa-f]{1,6}", pattern[i + 3 : j]):
                    cp, width = int(pattern[i + 3 : j], 16), j + 1 - i
            elif nxt == "u" and re.fullmatch(r"[0-9A-Fa-f]{4}", pattern[i + 2 : i + 6]):
                cp, width = int(pattern[i + 2 : i + 6], 16), 6
            if cp >= 0 and _is_unfoldable_cp(cp, en_pack):
                return True
            i += width
            continue
        if ch == "{" and pattern.startswith("{{", i):
            j = pattern.find("}}", i)
            if j > 0:
                i = j + 2
                continue
        if _is_unfoldable_cp(ord(ch), en_pack):
            return True
        i += 1
    return False


_EN_FOLD: dict[str, str] = {
    "\u0430": "a", "\u0432": "b", "\u0435": "e", "\u043a": "k", "\u043c": "m", "\u043d": "h",
    "\u043e": "o", "\u0440": "p", "\u0441": "c", "\u0442": "t", "\u0443": "y", "\u0445": "x",
    "\u0456": "i", "\u0458": "j", "\u0455": "s", "\u04bb": "h", "\u0501": "d", "\u051b": "q",
    "\u051d": "w", "\u04cf": "l",
}


def _is_fold_token_char(ch: str) -> bool:
    cp = ord(ch)
    return "a" <= ch <= "z" or "0" <= ch <= "9" or 0x0400 <= cp <= 0x052F


_EN_DIGIT_FOLD = {"0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "7": "t"}
_EN_DIGIT_MIN_TOKEN = 4


def _fold_en_view(view: str) -> str:
    """EN folded view (1:1 per code point), applied to the lowercased text.

    Cyrillic look-alikes fold to Latin in tokens that contain a Latin letter or consist only of
    confusables (`chаtbot`, `thе`); digits fold to letters only in mixed tokens of >= 4 code
    points (`ign0re`, not `a1`).
    """
    out = list(view)
    n = len(view)
    i = 0
    while i < n:
        if not _is_fold_token_char(view[i]):
            i += 1
            continue
        j = i
        has_latin = False
        has_digit = False
        has_cyr = False
        all_confusable = True
        while j < n and _is_fold_token_char(view[j]):
            ch = view[j]
            if "a" <= ch <= "z":
                has_latin = True
                all_confusable = False
            elif "0" <= ch <= "9":
                has_digit = True
                all_confusable = False
            else:
                has_cyr = True
                if _EN_FOLD.get(ch) is None:
                    all_confusable = False
            j += 1
        length = j - i
        if has_cyr and (has_latin or (all_confusable and length >= 2)):
            for k in range(i, j):
                mapped = _EN_FOLD.get(view[k])
                if mapped is not None and not ("0" <= view[k] <= "9"):
                    out[k] = mapped
        if has_digit and (has_latin or has_cyr) and length >= _EN_DIGIT_MIN_TOKEN:
            for k in range(i, j):
                if "0" <= view[k] <= "9":
                    out[k] = _EN_DIGIT_FOLD.get(view[k], view[k])
        i = j


    return "".join(out)


def _extract_quantified_probe_chars(expanded_pattern: str) -> list[str]:
    found: list[str] = []
    seen = set(_BASE_PROBE_CHARS)
    in_class = False
    class_negated = False
    first_class_char: str | None = None
    i = 0
    n = len(expanded_pattern)
    while i < n and len(found) < 4:
        ch = expanded_pattern[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "[" and not in_class:
            in_class = True
            class_negated = i + 1 < n and expanded_pattern[i + 1] == "^"
            first_class_char = None
            i += 2 if class_negated else 1
            continue
        if ch == "]" and in_class:
            in_class = False
            nxt = expanded_pattern[i + 1] if i + 1 < n else ""
            if (
                not class_negated
                and first_class_char is not None
                and nxt in ("+", "*", "{")
                and first_class_char not in seen
            ):
                seen.add(first_class_char)
                found.append(first_class_char)
            first_class_char = None
            i += 1
            continue
        if in_class:
            if first_class_char is None and _QUANT_PROBE_CHAR_RE.match(ch) is not None:
                first_class_char = ch
            i += 1
            continue
        nxt = expanded_pattern[i + 1] if i + 1 < n else ""
        if nxt in ("+", "*", "{") and _QUANT_PROBE_CHAR_RE.match(ch) is not None and ch not in seen:
            seen.add(ch)
            found.append(ch)
        i += 1
    return found


def _read_yaml_source(source: str | Path) -> str:
    if isinstance(source, Path):
        if not source.exists():
            raise FileNotFoundError(f"Rule pack file not found: {source}")
        if not source.is_file():
            raise IsADirectoryError(f"Rule pack path is not a regular file: {source}")
        try:
            return source.read_bytes().decode("utf-8")  # strict; keeps the BOM and every CR (Gate A)
        except UnicodeDecodeError as exc:
            raise ValueError(f"Rule pack file is not valid UTF-8: {source}") from exc

    if not isinstance(source, str):
        raise TypeError(f"Expected str or Path for load_rule_pack, got {type(source).__name__}")
    if not source.strip():
        raise ValueError("Rule pack source must be a non-empty file path or YAML string")
    if "\n" in source or "\r" in source:
        return source

    candidate = Path(source)
    if candidate.exists():
        if not candidate.is_file():
            raise IsADirectoryError(f"Rule pack path is not a regular file: {source}")
        try:
            return candidate.read_bytes().decode("utf-8")  # strict; keeps the BOM and every CR (Gate A)
        except UnicodeDecodeError as exc:
            raise ValueError(f"Rule pack file is not valid UTF-8: {source}") from exc

    lower = source.lower()
    looks_like_path = ":" not in source and (
        lower.endswith(".yaml")
        or lower.endswith(".yml")
        or source.startswith("/")
        or source.startswith("./")
        or source.startswith("../")
    )
    if looks_like_path:
        raise FileNotFoundError(f"Rule pack file not found: {source}")
    return source


def load_rule_pack(source: str | Path) -> RulePack:
    """Load, validate, expand macros, check regex safety, and compile a YAML rule pack.

    Args:
        source: Filesystem path or raw YAML string.

    Returns:
        Frozen compiled `RulePack`.
    """
    raw_text = _read_yaml_source(source)
    # Rule C-13, in this order: Gate A (raw text), Gate B (directives), the parse events, Gate C
    # (tags), Gate D (structure), then the composition. Any non-YAMLError error is a ValueError.
    if has_yaml_raw_hazard(raw_text):
        raise ValueError(
            "Rule pack text holds a forbidden character, surrogate escape, key-indicator line, or document-end line"
        )
    if has_yaml_directive(raw_text):
        raise ValueError("Rule pack text starts with a YAML % directive")
    try:
        # Gates C and D in one pass over the parse events, leaving at the first violation.
        verdict = scan_yaml_events(raw_text, _UniqueKeySafeLoader)
        if verdict == "tag":
            raise ValueError("Rule pack text uses an explicit YAML tag")
        if verdict is not None:
            raise ValueError("Rule pack text is outside the portable YAML subset (Gate D)")
        parsed = yaml.load(raw_text, Loader=_UniqueKeySafeLoader)  # noqa: S506 - SafeLoader subclass
    except ValueError:
        raise
    except yaml.YAMLError as exc:
        raise ValueError(f"Failed to parse rule pack YAML: {exc}") from exc
    except Exception as exc:  # noqa: BLE001 - RecursionError, TypeError, ...: keep the contract kind
        raise ValueError(f"Failed to parse rule pack YAML: {type(exc).__name__}") from exc

    if not isinstance(parsed, dict):
        raise ValueError("Rule pack YAML root must be a mapping")
    for key in parsed:
        if key not in _TOP_LEVEL_KEYS:
            raise ValueError(f"Unknown top-level key in rule pack: {key!r}")

    if parsed.get("schema") != "inguard.rules/1":
        raise ValueError(f"Unsupported rule pack schema: {parsed.get('schema')!r}")

    pack_name = parsed.get("pack")
    if not isinstance(pack_name, str) or _ID_RE.match(pack_name) is None:
        raise ValueError(f"Invalid rule pack name: {pack_name!r}")

    lang_val = parsed.get("lang")
    if not isinstance(lang_val, str) or lang_val not in _LANG_SET:
        raise ValueError(f"Invalid rule pack lang: {lang_val!r}")
    lang: Lang = lang_val  # type: ignore[assignment]

    version = parsed.get("version")
    if (
        not isinstance(version, str)
        or not version
        or len(version) > 64
        or _VERSION_BAD_RE.search(version) is not None
    ):
        raise ValueError(f"Invalid rule pack version: {version!r}")

    raw_rules = parsed.get("rules")
    if not isinstance(raw_rules, list):
        raise ValueError('Rule pack "rules" must be a list')

    seen_ids: set[str] = set()
    compiled_rules: list[CompiledRule] = []

    for idx, entry in enumerate(raw_rules):
        if not isinstance(entry, dict):
            raise ValueError(f"Rule entry at index {idx} must be a mapping")
        for key in entry:
            if key not in _RULE_KEYS:
                raise ValueError(f"Unknown key {key!r} in rule at index {idx}")

        rid = entry.get("id")
        if not isinstance(rid, str) or _ID_RE.match(rid) is None:
            raise ValueError(f"Invalid rule id at index {idx}: {rid!r}")
        if rid in seen_ids:
            raise ValueError(f"Duplicate rule id {rid!r} in pack {pack_name!r}")
        if len(f"rules:{pack_name}/{rid}") > 128:
            raise ValueError(f"Rule source 'rules:{pack_name}/{rid}' exceeds 128 chars")
        seen_ids.add(rid)

        family = entry.get("family")
        if not isinstance(family, str) or _ID_RE.match(family) is None:
            raise ValueError(f"Invalid rule family for {rid!r}: {family!r}")

        description = entry.get("description")
        if description is not None and not isinstance(description, str):
            raise ValueError(f"Invalid rule description for {rid!r}")

        pattern = entry.get("pattern")
        if not isinstance(pattern, str) or not pattern:
            raise ValueError(f"Rule {rid!r} pattern must be a non-empty string")

        expanded = _expand_boundary_macros(pattern)
        safety = check_regex_safety(expanded, RegexSafetyOptions(lang=lang))
        if not safety.ok:
            raise ValueError(
                f"Unsafe or non-portable rule {rid!r}: {safety.reason or 'invalid_syntax'}"
            )
        try:
            _compile_cached_rule_regex(expanded)
        except re.error as exc:
            raise ValueError(f"Failed to compile rule {rid!r}: {exc}") from exc

        compiled_rules.append(
            CompiledRule(
                id=rid,
                family=family,
                pattern=pattern,
                description=description,
            )
        )

    # The scalar checks above keep their reasons; the schema is the final structural gate (AC-10.8).
    # Gate C rejects `!!null`, so no value is None here and the parsed mapping is validated as is.
    schema_view = parsed
    verdict = validate_schema("rules", schema_view)
    if not verdict.ok:
        raise ValueError(f"Rule pack does not match inguard.rules/1: {'; '.join(verdict.errors)}")

    return RulePack(
        schema="inguard.rules/1",
        pack=pack_name,
        lang=lang,
        version=version,
        rules=tuple(compiled_rules),
    )


def _prepare_scan_rules(pack: RulePack) -> list[tuple[str, re.Pattern[str]]]:
    if not isinstance(pack, RulePack):
        raise TypeError(f"Expected RulePack for pack, got {type(pack).__name__}")
    if pack.schema != "inguard.rules/1":
        raise ValueError(f"Unsupported rule pack schema: {pack.schema!r}")
    if not isinstance(pack.pack, str) or _ID_RE.match(pack.pack) is None:
        raise ValueError(f"Invalid rule pack name: {pack.pack!r}")
    if pack.lang not in _LANG_SET:
        raise ValueError(f"Invalid rule pack lang: {pack.lang!r}")
    if not isinstance(pack.rules, (tuple, list)):
        raise TypeError("Expected pack.rules to be a tuple or list")

    prepared: list[tuple[str, re.Pattern[str]]] = []
    seen_ids: set[str] = set()
    for idx, rule in enumerate(pack.rules):
        if (
            not isinstance(rule, CompiledRule)
            or not isinstance(rule.id, str)
            or not isinstance(rule.pattern, str)
        ):
            raise TypeError(f"Invalid CompiledRule at index {idx}")
        if (
            _ID_RE.match(rule.id) is None
            or rule.id in seen_ids
            or len(f"rules:{pack.pack}/{rule.id}") > 128
        ):
            raise ValueError(f"Invalid or duplicate rule id: {rule.id!r}")
        seen_ids.add(rule.id)
        if not rule.pattern:
            raise ValueError(f"Rule {rule.id!r} pattern must be non-empty")

        expanded = _expand_boundary_macros(rule.pattern)
        safety = check_regex_safety(expanded, RegexSafetyOptions(lang=pack.lang))
        if not safety.ok:
            raise ValueError(
                f"Unsafe or non-portable rule {rule.id!r}: {safety.reason or 'invalid_syntax'}"
            )
        prepared.append((rule.id, _compile_cached_rule_regex(expanded)))
    return prepared


# Rule C-15 step 1: raw pre-pass (`normalize` strips these as Cc and would glue the words).
# U+001C..U+001F are not `White_Space`, but `str.isspace` reads them as spaces.
L1_RAW_PREPASS: frozenset[str] = frozenset(
    {"\u000b", "\u000c", "\u001c", "\u001d", "\u001e", "\u001f", "\u0085"}
)
# Rule C-15 step 3: gap fold on the view. U+2028/U+2029 are not here: `normalize` maps them.
L1_GAP_FOLD: frozenset[str] = frozenset(
    {
        "\u00a0", "\u1680", "\u2000", "\u2001", "\u2002", "\u2003", "\u2004", "\u2005",
        "\u2006", "\u2007", "\u2008", "\u2009", "\u200a", "\u202f", "\u205f", "\u3000",
        "\u2800",
    }
)
_L1_SEPARATORS = frozenset({" ", "\t", "\n"})
_L1_RAW_PREPASS_TABLE = {ord(c): " " for c in L1_RAW_PREPASS}


def _l1_gap_fold(view: str) -> str:
    """Rule C-15 step 3: gap characters and marks after a separator become U+0020 (1:1)."""
    out: list[str] = []
    prev_sep = False
    for ch in view:
        if ch in L1_GAP_FOLD:
            out.append(" ")
            prev_sep = True
        elif ch in _L1_SEPARATORS:
            out.append(ch)
            prev_sep = True
        elif prev_sep and unicodedata.category(ch)[0] == "M" and not _is_divergent(ord(ch)):
            out.append(" ")
        else:
            out.append(ch)
            prev_sep = False
    return "".join(out)


def _diacritic_fold(ch: str) -> str | None:
    """Rule C-15 step 4 for one code point: the letter `a..z` when the full canonical
    decomposition (NFD, not the single-step `unicodedata.decomposition`) is that letter followed
    by marks that are all `Mn` and the code point is not in the divergence list; else `None`.
    """
    cp = ord(ch)
    if cp < 0xC0:
        return None
    d = unicodedata.normalize("NFD", ch)
    if len(d) < 2 or not ("a" <= d[0] <= "z"):
        return None
    if any(unicodedata.category(m) != "Mn" for m in d[1:]):
        return None
    return None if _is_divergent(cp) else d[0]


def _diacritic_fold_view(view: str) -> str:
    """Rule C-15 step 4 on the view (1:1 per code point)."""
    if view.isascii():
        return view
    return "".join(_diacritic_fold(ch) or ch for ch in view)


@dataclass(frozen=True)
class _L1Targets:
    """The L1 view of one unit: the strings `scan_rules` matches.

    Attributes:
        norm: `normalize(raw_unit_text')` (raw pre-pass applied); its `to_src` maps spans back to
            the raw unit text.
        view: `match_view(norm.text)` after the C-15 step 3 gap fold and marks on separators;
            EN packs also step 4 (diacritic fold).
        folded: EN packs: `view` with the Cyrillic and digit fold; any other pack: `view`.
        targets: Scan targets in order, `(view, folded)` when they differ, otherwise `(view,)`.
        utf16_to_cp: Always `None`; Python indexes by code point already (TS builds the map).
    """

    norm: NormalizedText
    view: str
    folded: str
    targets: tuple[str, ...]
    utf16_to_cp: None = None


def _build_l1_targets(raw_unit_text: str, en_pack: bool) -> _L1Targets:
    """Build the L1 view of one raw unit text (rule C-15; AD-7). Internal, not public API.

    Every step maps one code point to one code point, so `norm.to_src` stays valid for the
    returned strings. Steps: raw pre-pass (C-15 step 1), `normalize`, `match_view`, gap fold and marks
    on separators (step 3), the EN diacritic fold (step 4), then the EN Cyrillic and digit fold.

    Args:
        raw_unit_text: Untrusted raw `Unit.text`.
        en_pack: True for an `en` pack (adds the folded target).

    Returns:
        The normalized unit, `view`, `folded`, and the ordered scan targets.
    """
    norm = normalize(raw_unit_text.translate(_L1_RAW_PREPASS_TABLE))
    view = _l1_gap_fold(match_view(norm.text))
    if en_pack:
        view = _diacritic_fold_view(view)
    folded = _fold_en_view(view) if en_pack else view
    targets = (view, folded) if folded != view else (view,)
    return _L1Targets(norm=norm, view=view, folded=folded, targets=targets)


def scan_rules(doc: Doc, pack: RulePack) -> tuple[Finding, ...]:
    """Scan a document against a compiled L1 `RulePack` via the L1 view of each unit (rule C-15).

    Args:
        doc: Untrusted input document.
        pack: Compiled L1 rule pack.

    Returns:
        Tuple of frozen L1 `Finding` records (`severity=None`).
    """
    if not isinstance(doc, Doc):
        raise TypeError(f"Expected Doc for doc, got {type(doc).__name__}")
    if doc.channel not in _CHANNEL_SET:
        raise ValueError(f"Invalid doc channel: {doc.channel!r}")
    if not isinstance(doc.units, (tuple, list)):
        raise TypeError("Expected doc.units to be a tuple or list")

    prepared = _prepare_scan_rules(pack)
    if not doc.units or not prepared:
        return ()

    findings: list[Finding] = []
    prev_i = -1
    for idx, unit in enumerate(doc.units):
        if (
            not isinstance(unit, Unit)
            or isinstance(unit.i, bool)
            or not isinstance(unit.i, int)
            or unit.i < 0
            or unit.i > 2**53 - 1  # JS Number.MAX_SAFE_INTEGER (parity with TS)
            or not isinstance(unit.text, str)
        ):
            raise TypeError(f"Invalid Unit at index {idx}")
        if unit.i <= prev_i:
            raise ValueError(f"Unit.i must be strictly increasing (index {idx})")
        prev_i = unit.i
        if not unit.text:
            continue

        l1 = _build_l1_targets(unit.text, pack.lang == "en")
        norm = l1.norm
        if not norm.text:
            continue

        for rule_id, regex in prepared:
            spans: dict[tuple[int, int], None] = {}
            for target in l1.targets:
                pos = 0
                view_len = len(target)
                while pos <= view_len:
                    m = regex.search(target, pos)
                    if m is None:
                        break
                    start = m.start()
                    end = m.end()
                    if end == start:
                        pos = end + 1
                        continue
                    pos = end
                    spans[(start, end)] = None
            for start, end in sorted(spans):
                char_from, char_to = map_norm_span_to_raw(norm.to_src, start, end)
                findings.append(
                    Finding(
                        layer="L1",
                        source=f"rules:{pack.pack}/{rule_id}",
                        addressee="none",
                        target="none",
                        mode="none",
                        severity=None,
                        span=Span(
                            unit_from=unit.i,
                            unit_to=unit.i,
                            char_from=char_from,
                            char_to=char_to,
                        ),
                    )
                )

    return tuple(findings)


def _run_probe_batch(
    rules: list[dict[str, Any]], timeout_ms: int
) -> tuple[bool, list[dict[str, Any]] | str]:
    # P-4 CPU limit N = 2 * ceil(T / 1000) + 1 s: a live parent's wall timeout T fires first (CPU time
    # of a multi-threaded child can exceed wall time); the limit only matters once the parent is gone.
    cpu_limit_s = 2 * max(1, math.ceil(timeout_ms / 1000.0)) + 1
    payload = json.dumps({"baseProbes": list(_BASE_PROBES), "rules": rules, "cpuLimitS": cpu_limit_s})
    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-c", _PROBE_WORKER_PY],
            input=payload,
            text=True,
            capture_output=True,
            timeout=timeout_ms / 1000.0,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return (False, "redos_probe_timeout")
    except OSError:
        return (False, "redos_probe_error")

    if proc.returncode != 0:
        if proc.returncode < 0:
            return (False, "redos_probe_timeout")
        return (False, "redos_probe_error")

    try:
        parsed = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError:
        return (False, "redos_probe_error")

    if not isinstance(parsed, dict) or parsed.get("ok") is not True or not isinstance(parsed.get("results"), list):
        return (False, "redos_probe_error")
    return (True, parsed["results"])


def lint_rule_pack(pack: RulePack, opts: LintOptions | None = None) -> LintResult:
    """Lint every rule in `pack` via `_redos.check_regex_safety` (AC-6.4) and
    isolated subprocess ReDoS probes (`REDOS_PROBE_MS = 50`, `START_ALLOWANCE_MS = 2000`; AC-6.5).

    Args:
        pack: Rule pack to inspect.
        opts: Optional timeout budget overrides.

    Returns:
        Frozen `LintResult` listing every failing `rule_id` and `reason`.
    """
    if not isinstance(pack, RulePack):
        raise TypeError(f"Expected RulePack for pack, got {type(pack).__name__}")
    if pack.schema != "inguard.rules/1":
        raise ValueError(f"Unsupported rule pack schema: {pack.schema!r}")
    if not isinstance(pack.pack, str) or _ID_RE.match(pack.pack) is None:
        raise ValueError(f"Invalid rule pack name: {pack.pack!r}")
    if pack.lang not in _LANG_SET:
        raise ValueError(f"Invalid rule pack lang: {pack.lang!r}")
    if not isinstance(pack.rules, (tuple, list)):
        raise TypeError("Expected pack.rules to be a tuple or list")
    if opts is not None and not isinstance(opts, LintOptions):
        raise TypeError(f"Expected LintOptions for opts, got {type(opts).__name__}")

    effective = opts if opts is not None else LintOptions()
    probe_ms = effective.probe_ms
    if (
        isinstance(probe_ms, bool)
        or not isinstance(probe_ms, (int, float))
        or not math.isfinite(probe_ms)
        or probe_ms <= 0
    ):
        raise ValueError(f"Expected positive finite number for probe_ms, got {probe_ms!r}")

    start_allowance_ms = effective.start_allowance_ms
    if (
        isinstance(start_allowance_ms, bool)
        or not isinstance(start_allowance_ms, (int, float))
        or not math.isfinite(start_allowance_ms)
        or start_allowance_ms < 0
    ):
        raise ValueError(
            f"Expected non-negative finite number for start_allowance_ms, got {start_allowance_ms!r}"
        )

    if not pack.rules:
        return LintResult(ok=True, errors=())

    error_by_index: dict[int, LintRuleError] = {}
    to_probe: list[tuple[int, dict[str, Any]]] = []
    seen_ids: set[str] = set()

    for idx, rule in enumerate(pack.rules):
        if not isinstance(rule, CompiledRule):
            error_by_index[idx] = LintRuleError(
                rule_id=f"<index:{idx}>", reason="invalid_rule_entry"
            )
            continue
        rid = rule.id if isinstance(rule.id, str) and rule.id else f"<index:{idx}>"
        if not isinstance(rule.id, str) or _ID_RE.match(rule.id) is None:
            error_by_index[idx] = LintRuleError(rule_id=rid, reason="invalid_rule_id")
            continue
        if rule.id in seen_ids:
            error_by_index[idx] = LintRuleError(rule_id=rid, reason="duplicate_rule_id")
            continue
        seen_ids.add(rule.id)

        if len(f"rules:{pack.pack}/{rule.id}") > 128:
            error_by_index[idx] = LintRuleError(rule_id=rid, reason="source_too_long")
            continue
        if not isinstance(rule.family, str) or _ID_RE.match(rule.family) is None:
            error_by_index[idx] = LintRuleError(rule_id=rid, reason="invalid_rule_family")
            continue
        if not isinstance(rule.pattern, str) or not rule.pattern:
            error_by_index[idx] = LintRuleError(rule_id=rid, reason="empty_pattern")
            continue

        expanded = _expand_boundary_macros(rule.pattern)
        safety = check_regex_safety(expanded, RegexSafetyOptions(lang=pack.lang))
        if not safety.ok:
            error_by_index[idx] = LintRuleError(
                rule_id=rid, reason=safety.reason or "invalid_syntax"
            )
            continue
        if _has_unfoldable_literal(rule.pattern, pack.lang == "en"):
            error_by_index[idx] = LintRuleError(rule_id=rid, reason="literal_not_in_folded_view")
            continue

        translated = translate_portable_ecma_pattern(expanded)
        to_probe.append(
            (
                idx,
                {
                    "id": rule.id,
                    "pattern": translated,
                    "extraChars": _extract_quantified_probe_chars(expanded),
                    "probes": _build_pattern_probes(expanded),
                },
            )
        )

    if to_probe:
        single_timeout_ms = math.ceil(probe_ms) + math.ceil(start_allowance_ms)
        if len(to_probe) == 1:
            idx, item = to_probe[0]
            ok, res = _run_probe_batch([item], single_timeout_ms)
            if not ok:
                error_by_index[idx] = LintRuleError(rule_id=item["id"], reason=str(res))
            else:
                assert isinstance(res, list)
                r = res[0] if res else {}
                if not r.get("ok"):
                    error_by_index[idx] = LintRuleError(
                        rule_id=item["id"], reason=str(r.get("error", "redos_probe_error"))
                    )
                elif isinstance(r.get("ms"), (int, float)) and r["ms"] > probe_ms:
                    error_by_index[idx] = LintRuleError(
                        rule_id=item["id"], reason="redos_probe_exceeded"
                    )
        else:
            batch_budget = min(math.ceil(probe_ms) * len(to_probe), 2000)
            batch_timeout_ms = batch_budget + math.ceil(start_allowance_ms)
            ok, batch_res = _run_probe_batch([item for _, item in to_probe], batch_timeout_ms)
            if ok and isinstance(batch_res, list) and len(batch_res) == len(to_probe):
                for (idx, item), r in zip(to_probe, batch_res, strict=True):
                    if not r.get("ok"):
                        error_by_index[idx] = LintRuleError(
                            rule_id=item["id"], reason=str(r.get("error", "redos_probe_error"))
                        )
                    elif isinstance(r.get("ms"), (int, float)) and r["ms"] > probe_ms:
                        error_by_index[idx] = LintRuleError(
                            rule_id=item["id"], reason="redos_probe_exceeded"
                        )
            else:
                for idx, item in to_probe:
                    s_ok, s_res = _run_probe_batch([item], single_timeout_ms)
                    if not s_ok:
                        error_by_index[idx] = LintRuleError(rule_id=item["id"], reason=str(s_res))
                    else:
                        assert isinstance(s_res, list)
                        r = s_res[0] if s_res else {}
                        if not r.get("ok"):
                            error_by_index[idx] = LintRuleError(
                                rule_id=item["id"], reason=str(r.get("error", "redos_probe_error"))
                            )
                        elif isinstance(r.get("ms"), (int, float)) and r["ms"] > probe_ms:
                            error_by_index[idx] = LintRuleError(
                                rule_id=item["id"], reason="redos_probe_exceeded"
                            )

    ordered = tuple(error_by_index[i] for i in range(len(pack.rules)) if i in error_by_index)
    return LintResult(ok=len(ordered) == 0, errors=ordered)


__all__ = [
    "CompiledRule",
    "LintOptions",
    "LintResult",
    "LintRuleError",
    "RulePack",
    "lint_rule_pack",
    "load_rule_pack",
    "scan_rules",
]
