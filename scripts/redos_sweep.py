#!/usr/bin/env python3
"""ReDoS sweep tool (Task 003-01; system-architecture section 3.3; TASK AC-4.4 to AC-4.10).

Maintainer and reviewer tool. No CI job and no test runs it. Python 3.12 or later, standard
library only. Run it with `.venv/bin/python scripts/redos_sweep.py <subcommand>`; run
`npm run build` first (TS verdicts come from `dist/esm/_redos.js` through
`scripts/redos-verdicts.mjs`). Output: JSON lines on standard output, progress on standard error.

Subcommands:

* `sample [--seed N] [--count N] [--base REV] [--list over|loose|diff]`: a seeded generator of
  at least `--count` distinct patterns and three verdicts per pattern (`base_py` at REV,
  `work_py`, `work_ts`). The last line is `{"summary": {...}}`.
* `time --patterns FILE [--subset N --seed S] [--runtime py|node|both]`: the AC-4.4 timing bar.
  One child process per probe, one probe at a time, kill timeout 10 s.
* `speed --sample FILE --base REV --base-dist DIR`: the AC-4.8 check speed, base against work.

The timing bar (AC-4.4): doubling the input from `n` to `2n` multiplies the match time by at
least 6 in at least one runtime; the `n` of the verdict is chosen so that the `2n` probe takes at
least 100 ms; a `2n` probe killed by the timeout meets the bar only when the `n` probe took at
most 1.6 s; a kill at n = 16 meets the bar and skips the 2n probe; the input cap is 65,536 code
points. Outcomes: `meets`, `miss` (a candidate reached 100 ms and none meets the bar) and
`not_measured` (every `2n` probe stays under 100 ms at the cap). A fourth outcome, `error`, means the pattern does not compile in that runtime (or a probe
child failed); it counts neither as a meet nor as a miss.
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
import random
import re
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Iterable

REPO = Path(__file__).resolve().parent.parent
NODE_VERDICTS = REPO / "scripts" / "redos-verdicts.mjs"

DEFAULT_SEED = 20261203
DEFAULT_COUNT = 30000
DEFAULT_BASE = "0efbcf9"

MIN_LEN = 3
MAX_LEN = 40
ALPHABET = ("a", "b", "-", "x")
CLASSES = ("[ab]", "[a-]", "[^a]", ".", r"\S", r"\s")
TAIL = "!"

# AC-4.4 and system-architecture section 3.3.
BAR_RATIO = 6.0
FLOOR_MS = 100.0
KILL_S = 10.0
KILL_MS = KILL_S * 1000.0
SLOW_N_MS = 1600.0  # a killed 2n probe meets the bar only when the n probe took at most this
INPUT_CAP = 65536
STAGE1_N = 256
STAGE1_MAX = 24
STAGE15_N = 128
STAGE15_KEEP = 8
STAGE2_KEEP = 4
STAGE2_START_N = 16
CONFIRM_RUNS = 4  # extra probes of the deciding n and 2n pair; the median of five counts
TERMINATORS = ("#", "~", "\x01", "\x02", "Z", "Q")

# Static-ReDoS reasons of `check_regex_safety`; every other reject is a dialect reject.
SAFETY_REASONS = frozenset({"nested_quantifier", "overlapping_alternation", "polynomial_backtracking"})

WARM_PATTERN = "(?:warm|up)+[0-9]{2}x$"

# Child program of every Python verdict run: `python -I -c CODE ROOT`. `ROOT` holds `python/inguard`
# (the work tree or a `git archive` extract of the base revision). A stub `inguard` package
# keeps the package `__init__` (all ten submodules) out of the child, so only `_redos`, `_types`
# and `_unicode_sets` load.
PY_VERDICT_CODE = r"""
import json, sys, time, types
root = sys.argv[1]
sys.path.insert(0, root + '/python')
stub = types.ModuleType('inguard')
stub.__path__ = [root + '/python/inguard']
sys.modules['inguard'] = stub
from inguard._redos import check_regex_safety
check_regex_safety('(?:warm|up)+[0-9]{2}x$')
out = []
for line in sys.stdin:
    if not line.strip():
        continue
    rec = json.loads(line)
    t0 = time.perf_counter()
    res = check_regex_safety(rec['pattern'])
    ms = (time.perf_counter() - t0) * 1000.0
    out.append(json.dumps({'id': rec.get('id'), 'ok': res.ok, 'reason': None if res.ok else res.reason,
                           'check_ms': ms}))
sys.stdout.write('\n'.join(out) + ('\n' if out else ''))
"""

# Child program of one Python timing probe: compile with `compile_portable_ecma_regex` of the work
# tree, run one unanchored search; the time is the child CPU time of compile plus search.
PY_PROBE_CODE = r"""
import json, re, sys, time, types
root = sys.argv[1]
sys.path.insert(0, root + '/python')
stub = types.ModuleType('inguard')
stub.__path__ = [root + '/python/inguard']
sys.modules['inguard'] = stub
from inguard._redos import compile_portable_ecma_regex
req = json.loads(sys.stdin.read())
t0 = time.process_time()
try:
    rx = compile_portable_ecma_regex(req['pattern'])
except (re.error, OverflowError):
    sys.stdout.write(json.dumps({'error': 'invalid_syntax'}))
    sys.exit(0)
rx.search(req['text'])
sys.stdout.write(json.dumps({'ms': (time.process_time() - t0) * 1000.0}))
"""

# Child program of one V8 timing probe: compile the pattern as the `lintRulePack` probe does
# (`new RegExp(pattern, 'u')`, `test`), CPU time of compile plus test.
NODE_PROBE_CODE = r"""
'use strict';
let raw = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (chunk) => { raw += chunk; });
process.stdin.on('end', () => {
  const req = JSON.parse(raw);
  const c0 = process.cpuUsage();
  let re;
  try {
    re = new RegExp(req.pattern, 'u');
  } catch (e) {
    process.stdout.write(JSON.stringify({ error: 'invalid_syntax' }));
    return;
  }
  re.lastIndex = 0;
  re.test(req.text);
  const c1 = process.cpuUsage(c0);
  process.stdout.write(JSON.stringify({ ms: (c1.user + c1.system) / 1000 }));
});
"""


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def emit(obj: Any) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


# ---------------------------------------------------------------------------------------------
# sample: the seeded generator
# ---------------------------------------------------------------------------------------------


def _gen_quant(rng: random.Random) -> str:
    """A quantifier, possibly lazy; bounds up to 40."""
    kind = rng.random()
    if kind < 0.2:
        q = "?"
    elif kind < 0.45:
        q = "*"
    elif kind < 0.7:
        q = "+"
    else:
        lo = rng.choice((0, 1, 1, 2, 3, 4, 8, 16, 32, 40))
        form = rng.random()
        if form < 0.2:
            q = "{%d}" % lo
        elif form < 0.45:
            q = "{%d,}" % lo
        else:
            hi = rng.randint(max(lo, 1), MAX_BOUND) if rng.random() < 0.5 else min(MAX_BOUND, lo + rng.randint(0, 4))
            hi = max(hi, lo)
            q = "{%d,%d}" % (lo, hi)
    if rng.random() < 0.15:
        q += "?"
    return q


MAX_BOUND = 40


def _gen_atom(rng: random.Random, budget: int, depth: int) -> tuple[str, bool]:
    """Return (text, quantifiable) of one atom no longer than `budget` code points."""
    roll = rng.random()
    if roll < 0.42 or budget < 5:
        return rng.choice(ALPHABET), True
    if roll < 0.62:
        return rng.choice(CLASSES), True
    if roll < 0.66:
        return rng.choice(("^", "$")), False
    if depth >= 3:
        return rng.choice(ALPHABET), True
    inner_budget = budget - 4
    if roll < 0.72:
        head = rng.choice(("(?=", "(?!"))
        return head + _gen_alt(rng, max(1, min(inner_budget, 12)), depth + 1) + ")", False
    head = "(?:" if rng.random() < 0.55 else "("
    inner = _gen_alt(rng, max(1, inner_budget), depth + 1)
    return head + inner + ")", True


def _gen_seq(rng: random.Random, budget: int, depth: int) -> str:
    out: list[str] = []
    used = 0
    count = rng.randint(1, 5)
    for _ in range(count):
        remaining = budget - used
        if remaining < 1:
            break
        text, quantifiable = _gen_atom(rng, remaining, depth)
        if quantifiable and rng.random() < 0.6:
            q = _gen_quant(rng)
            if len(text) + len(q) <= remaining:
                text += q
        if len(text) > remaining:
            continue
        out.append(text)
        used += len(text)
    return "".join(out)


def _gen_alt(rng: random.Random, budget: int, depth: int) -> str:
    n = rng.choice((1, 1, 2, 2, 3))
    if n == 1 or budget < 3:
        return _gen_seq(rng, budget, depth)
    share = max(1, (budget - (n - 1)) // n)
    return "|".join(_gen_seq(rng, share, depth) for _ in range(n))


def generate_patterns(seed: int, count: int) -> list[str]:
    """`count` distinct patterns of 3 to 40 code points, from `random.Random(seed)` only."""
    rng = random.Random(seed)
    seen: set[str] = set()
    out: list[str] = []
    while len(out) < count:
        budget = rng.randint(MIN_LEN, MAX_LEN)
        body = _gen_alt(rng, budget, 0)
        roll = rng.random()
        pattern = body
        if rng.random() < 0.15:
            pattern = "^" + pattern
        if roll < 0.35:
            pattern += TAIL
        elif roll < 0.5:
            pattern += "$"
        if not (MIN_LEN <= len(pattern) <= MAX_LEN) or pattern in seen:
            continue
        seen.add(pattern)
        out.append(pattern)
    return out


def _run(cmd: list[str], data: str | bytes | None = None, *, text: bool = True, cwd: Path | None = None,
         env: dict[str, str] | None = None, timeout: float | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, input=data, capture_output=True, text=text, cwd=cwd, env=env, timeout=timeout)


def extract_python_tree(rev: str, dest: Path) -> None:
    """`git archive <rev> python/inguard | tar -x -C <dest>`."""
    arc = subprocess.run(["git", "-C", str(REPO), "archive", rev, "python/inguard"], capture_output=True)
    if arc.returncode != 0:
        raise SystemExit("redos_sweep: git archive %s failed: %s" % (rev, arc.stderr.decode(errors="replace")))
    tar = subprocess.run(["tar", "-x", "-C", str(dest)], input=arc.stdout, capture_output=True)
    if tar.returncode != 0:
        raise SystemExit("redos_sweep: tar failed: %s" % tar.stderr.decode(errors="replace"))


def py_verdicts(root: Path, patterns: list[str]) -> list[dict[str, Any]]:
    """Verdict records `{id, ok, reason, check_ms}` of the Python tree under `root`."""
    data = "".join(json.dumps({"id": i, "pattern": p}) + "\n" for i, p in enumerate(patterns))
    res = _run([sys.executable, "-I", "-c", PY_VERDICT_CODE, str(root)], data)
    if res.returncode != 0:
        raise SystemExit("redos_sweep: python verdict child failed: %s" % res.stderr[-2000:])
    recs = [json.loads(line) for line in res.stdout.splitlines() if line.strip()]
    if len(recs) != len(patterns):
        raise SystemExit("redos_sweep: python verdict child returned %d of %d lines" % (len(recs), len(patterns)))
    return recs


def node_verdicts(patterns: list[str], dist: Path | None = None) -> list[dict[str, Any]]:
    """Verdict records of `checkRegexSafety` through `redos-verdicts.mjs`."""
    cmd = ["node", str(NODE_VERDICTS)]
    if dist is not None:
        cmd += ["--dist", str(dist)]
    data = "".join(json.dumps({"id": i, "pattern": p}) + "\n" for i, p in enumerate(patterns))
    res = _run(cmd, data)
    if res.returncode != 0:
        raise SystemExit("redos_sweep: redos-verdicts.mjs failed: %s" % res.stderr[-2000:])
    recs = [json.loads(line) for line in res.stdout.splitlines() if line.strip()]
    if len(recs) != len(patterns):
        raise SystemExit("redos_sweep: redos-verdicts.mjs returned %d of %d lines" % (len(recs), len(patterns)))
    return recs


def _verdict(rec: dict[str, Any]) -> dict[str, Any]:
    return {"ok": rec["ok"], "reason": rec["reason"]}


def cmd_sample(args: argparse.Namespace) -> int:
    patterns = generate_patterns(args.seed, args.count)
    log("sample: %d patterns, seed %d, base %s" % (len(patterns), args.seed, args.base))
    with tempfile.TemporaryDirectory(prefix="redos-base-") as tmp:
        extract_python_tree(args.base, Path(tmp))
        base = py_verdicts(Path(tmp), patterns)
    log("sample: base_py done")
    work = py_verdicts(REPO, patterns)
    log("sample: work_py done")
    ts = node_verdicts(patterns)
    log("sample: work_ts done")
    records: list[dict[str, Any]] = []
    valid = over = loose = diff = 0
    for i, pattern in enumerate(patterns):
        b, w, t = _verdict(base[i]), _verdict(work[i]), _verdict(ts[i])
        is_valid = w["ok"] or w["reason"] in SAFETY_REASONS
        is_over = b["ok"] and not w["ok"]
        is_loose = (not b["ok"]) and w["ok"]
        is_diff = w != t
        valid += is_valid
        over += is_over
        loose += is_loose
        diff += is_diff
        records.append({"id": i, "pattern": pattern, "base_py": b, "work_py": w, "work_ts": t,
                        "_over": is_over, "_loose": is_loose, "_diff": is_diff})
    wanted = {"over": "_over", "loose": "_loose", "diff": "_diff"}.get(args.list or "")
    for rec in records:
        flags = {k: rec.pop(k) for k in ("_over", "_loose", "_diff")}
        if args.list is None or flags[wanted]:  # type: ignore[index]
            emit(rec)
    summary = {
        "patterns": len(patterns),
        "valid": valid,
        "base_accept_work_reject": over,
        "base_reject_work_accept": loose,
        "runtime_diff": diff,
    }
    if args.list is None:
        emit({"summary": summary})
    log("sample: " + json.dumps(summary))
    return 0


# ---------------------------------------------------------------------------------------------
# time: the pattern parser (modelled on ProbeParser of ts/src/rules/index.ts)
# ---------------------------------------------------------------------------------------------

# Nodes: ("lit", c) ("zero",) ("class", neg, ranges, ws, nws) ("group", inner) ("look", inner)
#        ("alt", branches) ("seq", items) ("quant", atom, lo, hi)
# `.`, `\S`, `\d`, `\w` are the literal `a`; `\s` is a space; a negative assertion, a lookbehind,
# `^`, `$` and `\b` are zero-width and hold no text. A positive lookahead keeps its body: the
# body follows the position, so its elements join the path of the input.
Node = tuple

WS_SET = frozenset({0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x20, 0xA0, 0x1680, 0x2028, 0x2029, 0x202F, 0x205F,
                    0x3000, 0xFEFF, *range(0x2000, 0x200B)})
_BRACE_RE = re.compile(r"\{(\d+)(,(\d*))?\}")


class _Parser:
    def __init__(self, src: str) -> None:
        self.s = src
        self.i = 0

    def parse(self) -> Node:
        node = self.alt()
        if self.i != len(self.s):
            raise ValueError("trailing pattern")
        return node

    def starts(self, lit: str) -> bool:
        return self.s.startswith(lit, self.i)

    def alt(self) -> Node:
        branches = [self.seq()]
        while self.i < len(self.s) and self.s[self.i] == "|":
            self.i += 1
            branches.append(self.seq())
        return ("alt", branches) if len(branches) > 1 else branches[0]

    def seq(self) -> Node:
        items: list[Node] = []
        while self.i < len(self.s) and self.s[self.i] not in "|)":
            items.append(self.quant(self.atom()))
        return ("seq", items)

    def atom(self) -> Node:
        c = self.s[self.i]
        if c == "(":
            self.i += 1
            kind = "group"
            if self.i < len(self.s) and self.s[self.i] == "?":
                if self.starts("?:"):
                    self.i += 2
                elif self.starts("?="):
                    self.i += 2
                    kind = "look"
                elif self.starts("?!") or self.starts("?<=") or self.starts("?<!"):
                    self.i += 2 if self.starts("?!") else 3
                    kind = "zero"
                elif self.starts("?<"):
                    self.i = self.s.index(">", self.i) + 1
                else:
                    raise ValueError("group")
            inner = self.alt()
            if self.i >= len(self.s) or self.s[self.i] != ")":
                raise ValueError("unclosed group")
            self.i += 1
            return ("zero",) if kind == "zero" else (kind, inner)
        if c == "[":
            return self.cls()
        if c == "\\":
            return self.escape(False)
        self.i += 1
        if c == ".":
            return ("lit", "a")
        if c in "^$":
            return ("zero",)
        return ("lit", c)

    def escape(self, in_class: bool) -> Node:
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
            if self.s[self.i] == "{":
                j = self.s.index("}", self.i)
                cp = int(self.s[self.i + 1:j], 16)
                self.i = j + 1
            else:
                cp = int(self.s[self.i:self.i + 4], 16)
                self.i += 4
            return ("lit", chr(cp))
        if e == "x":
            cp = int(self.s[self.i:self.i + 2], 16)
            self.i += 2
            return ("lit", chr(cp))
        return ("lit", e)

    def cls(self) -> Node:
        self.i += 1
        neg = False
        if self.s[self.i] == "^":
            neg = True
            self.i += 1
        ranges: list[tuple[int, int]] = []
        ws = nws = False
        while self.i < len(self.s) and self.s[self.i] != "]":
            if self.s[self.i] == "\\":
                item = self.escape(True)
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
            if self.s[self.i] == "-" and self.i + 1 < len(self.s) and self.s[self.i + 1] != "]":
                self.i += 1
                if self.s[self.i] == "\\":
                    hi_item = self.escape(True)
                    hi = ord(hi_item[1]) if hi_item[0] == "lit" else lo
                else:
                    hi = ord(self.s[self.i])
                    self.i += 1
            ranges.append((lo, hi))
        self.i += 1
        return ("class", neg, ranges, ws, nws)

    def quant(self, atom: Node) -> Node:
        if self.i >= len(self.s):
            return atom
        c = self.s[self.i]
        if c == "*":
            lo, hi = 0, float("inf")
            self.i += 1
        elif c == "+":
            lo, hi = 1, float("inf")
            self.i += 1
        elif c == "?":
            lo, hi = 0, 1
            self.i += 1
        elif c == "{" and (m := _BRACE_RE.match(self.s, self.i)):
            lo = int(m.group(1))
            hi = lo if m.group(2) is None else (float("inf") if m.group(3) == "" else int(m.group(3)))
            self.i = m.end()
        else:
            return atom
        if self.i < len(self.s) and self.s[self.i] == "?":
            self.i += 1
        return ("quant", atom, lo, hi)


def parse_pattern(pattern: str) -> Node | None:
    try:
        return _Parser(pattern).parse()
    except (ValueError, IndexError):
        return None


def _class_has(node: Node, cp: int) -> bool:
    _, neg, ranges, ws, nws = node
    hit = any(lo <= cp <= hi for lo, hi in ranges) or (ws and cp in WS_SET) or (nws and cp not in WS_SET)
    return hit != neg


def _class_rep(node: Node) -> str:
    _, neg, ranges, ws, _nws = node
    if not neg:
        if ranges:
            return chr(ranges[0][0])
        return " " if ws else "a"
    for cand in ("a", "!", "1", " ", "\n", "я"):
        if not _class_has(node, ord(cand)):
            return cand
    return "a"


def shortest(node: Node, doubled: bool = False) -> str:
    """The shortest string of a node (a repeat contributes `lo` bodies). With `doubled` a repeat
    with an upper bound above 1 contributes at least two bodies (the open-repeat doubling)."""
    t = node[0]
    if t == "lit":
        return node[1]
    if t == "class":
        return _class_rep(node)
    if t in ("group", "look"):
        return shortest(node[1], doubled) if t == "group" else ""
    if t == "alt":
        best = None
        for b in node[1]:
            s = shortest(b, doubled)
            if best is None or len(s) < len(best):
                best = s
        return best or ""
    if t == "seq":
        return "".join(shortest(x, doubled) for x in node[1])
    if t == "quant":
        _, atom, lo, hi = node
        reps = lo
        if doubled and hi > 1:
            reps = int(min(hi, max(lo, 2)))
        return shortest(atom, doubled) * reps
    return ""


def collect_units(node: Node, units: list[str]) -> None:
    """Pump units of every repeat with an upper bound above 1 (one per alternation branch of a
    repeated group), and of every alternation branch."""
    t = node[0]
    if t == "quant":
        _, atom, lo, hi = node
        if hi > 1:
            inner = atom[1] if atom[0] == "group" else None
            if inner is not None and inner[0] == "alt":
                for b in inner[1]:
                    units.append(shortest(b))
            else:
                units.append(shortest(atom))
        collect_units(atom, units)
    elif t in ("group", "look"):
        collect_units(node[1], units)
    elif t == "alt":
        for b in node[1]:
            units.append(shortest(b))
            collect_units(b, units)
    elif t == "seq":
        for x in node[1]:
            collect_units(x, units)


def literal_runs(node: Node, runs: list[str]) -> None:
    """Maximal runs of consecutive literal code points of every sequence (one code point counts)."""
    t = node[0]
    if t == "seq":
        cur = ""
        for x in node[1]:
            if x[0] == "lit":
                cur += x[1]
                continue
            if cur:
                runs.append(cur)
            cur = ""
            literal_runs(x, runs)
        if cur:
            runs.append(cur)
    elif t in ("group", "look"):
        literal_runs(node[1], runs)
    elif t == "alt":
        for b in node[1]:
            literal_runs(b, runs)
    elif t == "quant":
        literal_runs(node[1], runs)


def max_branches(node: Node) -> int:
    t = node[0]
    if t == "alt":
        return max(len(node[1]), max(max_branches(b) for b in node[1]))
    if t in ("group", "look"):
        return max_branches(node[1])
    if t == "seq":
        return max((max_branches(x) for x in node[1]), default=1)
    if t == "quant":
        return max_branches(node[1])
    return 1


# A slot of a path: ("fix", text) or ("rep", unit, unit2, lo, hi).
Slot = tuple


def walk(node: Node, pick: int, take_opt: bool) -> list[Slot]:
    t = node[0]
    if t == "lit":
        return [("fix", node[1])]
    if t == "class":
        return [("fix", _class_rep(node))]
    if t == "zero":
        return []
    if t in ("group", "look"):
        return walk(node[1], pick, take_opt)
    if t == "alt":
        branches = node[1]
        return walk(branches[pick % len(branches)], pick, take_opt)
    if t == "seq":
        out: list[Slot] = []
        for x in node[1]:
            out += walk(x, pick, take_opt)
        return out
    if t == "quant":
        _, atom, lo, hi = node
        if hi > 1:
            unit = shortest(atom)
            if unit == "":
                return []
            return [("rep", unit, shortest(atom, True), lo, hi)]
        if hi >= 1 and (lo >= 1 or take_opt):
            return walk(atom, pick, take_opt)
        return []
    return []


class Candidate:
    """An input family: `segs[0] + pumps[0]*n + segs[1] + ... + segs[k]`."""

    def __init__(self, kind: str, segs: list[str], pumps: list[str]) -> None:
        self.kind = kind
        self.segs = segs
        self.pumps = pumps

    def key(self) -> tuple:
        return (tuple(self.segs), tuple(self.pumps))

    def per_n(self) -> int:
        return sum(len(p) for p in self.pumps)

    def fixed(self) -> int:
        return sum(len(s) for s in self.segs)

    def max_n(self) -> int:
        per = self.per_n()
        return (INPUT_CAP - self.fixed()) // per if per else 0

    def text(self, n: int) -> str:
        out = [self.segs[0]]
        for pump, seg in zip(self.pumps, self.segs[1:]):
            out.append(pump * n)
            out.append(seg)
        return "".join(out)


def terminator_for(pattern: str) -> str:
    for cand in TERMINATORS:
        if cand not in pattern:
            return cand
    return "\x03"


def _path_candidate(kind: str, slots: list[Slot], pumped: set[int], use2: bool, tail: str) -> Candidate | None:
    """Text of one path: the shortest strings of the required elements as prefix and separators,
    a pump for each slot in `pumped`, then the failing suffix (the last code point of the final
    required element dropped, a line feed, a character that occurs nowhere in the pattern)."""
    pieces: list[str | tuple[int, str]] = []
    last_fixed = -1
    for idx, slot in enumerate(slots):
        if slot[0] == "fix":
            pieces.append(slot[1])
            if slot[1]:
                last_fixed = len(pieces) - 1
        elif idx in pumped:
            pieces.append((idx, slot[2] if use2 else slot[1]))
        else:
            text = slot[1] * slot[3]
            pieces.append(text)
            if text:
                last_fixed = len(pieces) - 1
    if last_fixed >= 0:
        last = pieces[last_fixed]
        assert isinstance(last, str)
        pieces[last_fixed] = last[:-1]
    segs: list[str] = [""]
    pumps: list[str] = []
    for piece in pieces:
        if isinstance(piece, tuple):
            pumps.append(piece[1])
            segs.append("")
        else:
            segs[-1] += piece
    segs[-1] += "\n" + tail
    if not pumps:
        return None
    return Candidate(kind, segs, pumps)


def build_candidates(pattern: str, witnesses: list[tuple[str, str, str]]) -> list[Candidate]:
    """Candidates in priority order; at most `STAGE1_MAX` go to stage 1."""
    cands: list[Candidate] = []
    seen: set[tuple] = set()

    def add(c: Candidate | None) -> None:
        if c is None or c.per_n() == 0:
            return
        if c.key() in seen:
            return
        seen.add(c.key())
        cands.append(c)

    for k, (prefix, pump, suffix) in enumerate(witnesses):
        add(Candidate("witness-%d" % k, [prefix, suffix], [pump]))
    ast = parse_pattern(pattern)
    if ast is None:
        return cands[:STAGE1_MAX]
    tail = terminator_for(pattern)

    paths: list[list[Slot]] = []
    for pick in range(min(max_branches(ast), 4)):
        for take_opt in (False, True):
            slots = walk(ast, pick, take_opt)
            if slots not in paths:
                paths.append(slots)

    units: list[str] = []
    collect_units(ast, units)
    runs: list[str] = []
    literal_runs(ast, runs)
    uniq_units = list(dict.fromkeys(u for u in units + runs if u))

    def reps_of(slots: list[Slot]) -> list[int]:
        return [i for i, s in enumerate(slots) if s[0] == "rep"]

    for pi, slots in enumerate(paths):
        reps = reps_of(slots)
        if reps:
            add(_path_candidate("path%d-all" % pi, slots, set(reps), False, tail))
            if any(slots[i][1] != slots[i][2] for i in reps):
                add(_path_candidate("path%d-all-doubled" % pi, slots, set(reps), True, tail))
        if pi == 0:
            # one unit of the pattern, alone
            for u in uniq_units:
                add(Candidate("unit:" + u[:12], ["", "\n" + tail], [u]))
    first = paths[0] if paths else []
    first_reps = reps_of(first)
    for i in first_reps:
        add(_path_candidate("path0-rep%d" % i, first, {i}, False, tail))
    for i, j in itertools.combinations(first_reps, 2):
        add(_path_candidate("path0-pair%d-%d" % (i, j), first, {i, j}, False, tail))
    for u, v in itertools.combinations(uniq_units, 2):
        add(Candidate("units:%s+%s" % (u[:8], v[:8]), ["", "\n" + tail], [u + v]))
        add(Candidate("units2:%s,%s" % (u[:8], v[:8]), ["", "", "\n" + tail], [u, v]))
    for pi, slots in enumerate(paths[1:], start=1):
        reps = reps_of(slots)
        for i in reps:
            add(_path_candidate("path%d-rep%d" % (pi, i), slots, {i}, False, tail))
        for i, j in itertools.combinations(reps, 2):
            add(_path_candidate("path%d-pair%d-%d" % (pi, i, j), slots, {i, j}, False, tail))
    return cands[:STAGE1_MAX]


# ---------------------------------------------------------------------------------------------
# time: witnesses (AC-4.4 hand-built inputs)
# ---------------------------------------------------------------------------------------------

_WALK_STOP_PUMP = "-x" + "a" * 16
_WALK_STOP_GROUP = "(?:-xa*){2,}(?:" + "a" * 16 + "-(?:xa*-)+y|z)!"
_WALK_STOP_LOOK = "(?:-xa*){2,}(?=" + "a" * 16 + "-(?:xa*-)+y)!"

# A witness counts like a generated candidate: the text is `prefix + pump * n + suffix`.
WITNESSES: dict[str, list[tuple[str, str, str]]] = {
    # C-2 rule 10, walk stop (TASK AC-4.3 and AC-4.5): the walk stops at the 17th prefix element and
    # rotates the group entry; cubic on `(-x` + `a`x16 + `)^k` + `#`.
    _WALK_STOP_GROUP: [("", _WALK_STOP_PUMP, "#")],
    # C-2 rule 10, walk stop, lookahead form (same witness as the group form; TASK AC-4.5).
    _WALK_STOP_LOOK: [("", _WALK_STOP_PUMP, "#")],
    # C-2 rule 6, trace: `(ab)^k a` splits the iterations at any of k places; no `!` follows.
    "(?:ab)+a(?:ba)+!": [("", "ab", "a")],
    # C-2 rule 6, nullable part (AD-14 rule 6, N1): `(ba)^k`, `b?a` overlaps the iteration `ba`.
    "(?:ba)+(?:b?a|z)(?:ba)+!": [("", "ba", "")],
    # C-2 rule 8, trace: `a` repeated; `a*` followed by the alternation branch `a*b` that cannot
    # match, so each start position splits the run in two places.
    "a*(?:a*b|c)": [("", "a", "")],
    # C-2 rule 9, trace: `b` repeated and a failing `$`; the optional group `[ab]b+` hides the
    # trailing `b+` so the pair `b+` `b+` splits the run (cubic with the unanchored start).
    "(?:[ab]b+)?b+$": [("", "b", "#")],
    # C-2 rule 2, trace: `secret` repeated; `.*` then the branch `secret` then `.*` before `$`
    # that fails at the line feed of the suffix.
    ".*(?:password|secret).*$": [("", "secret", "\n#")],
}


# ---------------------------------------------------------------------------------------------
# time: probes and the bar
# ---------------------------------------------------------------------------------------------


class ProbeError(RuntimeError):
    """A probe child crashed or printed no result (apart from a compile failure)."""


def run_probe(runtime: str, pattern: str, text: str) -> tuple[float | None, bool]:
    """One child process, 10 s kill. Returns (ms, killed); ms is None for an invalid pattern."""
    payload = json.dumps({"pattern": pattern, "text": text})
    if runtime == "py":
        cmd = [sys.executable, "-I", "-c", PY_PROBE_CODE, str(REPO)]
        env = None
    else:
        # V8 runs the first `exec` of a RegExp in the interpreter on a subject under 1000 characters
        # and compiles to native code on a longer one (Node 24). A pair that straddles 1000 characters
        # compares interpreted time with native time and hides the growth (factor 1.5 instead of 7).
        # `--no-regexp-tier-up` keeps one tier for every size.
        cmd = ["node", "--no-regexp-tier-up", "-e", NODE_PROBE_CODE]
        env = {k: v for k, v in os.environ.items() if k != "NODE_OPTIONS"}
    try:
        res = subprocess.run(cmd, input=payload, capture_output=True, text=True, timeout=KILL_S, env=env)
    except subprocess.TimeoutExpired:
        return KILL_MS, True
    try:
        out = json.loads(res.stdout)
    except json.JSONDecodeError:
        out = {}
    if "error" in out:  # the child reports a compile failure itself
        return None, False
    if res.returncode != 0 or "ms" not in out:
        raise ProbeError("%s probe child failed (exit %s): %s" % (runtime, res.returncode, res.stderr[-300:]))
    return float(out["ms"]), False


class Prober:
    """Runs and memoises probes of one pattern in one runtime."""

    def __init__(self, runtime: str, pattern: str) -> None:
        self.runtime = runtime
        self.pattern = pattern
        self.cache: dict[tuple[tuple, int], tuple[float | None, bool]] = {}
        self.invalid = False
        self.count = 0

    def probe(self, cand: Candidate, n: int) -> tuple[float, bool]:
        key = (cand.key(), n)
        if key not in self.cache:
            self.count += 1
            self.cache[key] = run_probe(self.runtime, self.pattern, cand.text(n))
        ms, killed = self.cache[key]
        if ms is None:
            self.invalid = True
            return 0.0, False
        return ms, killed


def meets_bar(t_n: float, t_2n: float, killed_2n: bool) -> bool:
    if killed_2n:
        return t_n <= SLOW_N_MS
    return t_2n / max(t_n, 1e-3) >= BAR_RATIO


def rank_candidates(prober: Prober, cands: list[Candidate]) -> list[Candidate]:
    """Stage 1 at n = 256 over at most 24 candidates; a probe at n = 128 re-ranks the best eight.
    The key is the growth t(256) / t(128) once t(256) is at least 1 ms, then t(256)."""
    stage1: list[tuple[float, int, Candidate, int]] = []
    for idx, cand in enumerate(cands[:STAGE1_MAX]):
        n1 = min(STAGE1_N, cand.max_n())
        if n1 < 2:
            continue
        t, _ = prober.probe(cand, n1)
        if prober.invalid:
            return []
        stage1.append((t, idx, cand, n1))
    stage1.sort(key=lambda r: (-r[0], r[1]))
    top = stage1[:STAGE15_KEEP]
    rerank: list[tuple[tuple[float, float], int, Candidate]] = []
    for t1, idx, cand, n1 in top:
        n15 = max(1, n1 // 2) if n1 < STAGE1_N else STAGE15_N
        t15, _ = prober.probe(cand, n15)
        growth = (t1 / max(t15, 0.05)) if t1 >= 1.0 else 1.0
        rerank.append(((growth, t1), idx, cand))
    rerank.sort(key=lambda r: (-r[0][0], -r[0][1], r[1]))
    return [c for _, _, c in rerank[:STAGE2_KEEP]]


def run_probe_ms(prober: Prober, cand: Candidate, n: int) -> tuple[float, bool]:
    """A fresh probe (no memo). A kill is `(KILL_MS, True)`; an invalid pattern marks the prober."""
    prober.count += 1
    ms, killed = run_probe(prober.runtime, prober.pattern, cand.text(n))
    if ms is None:
        prober.invalid = True
        return 0.0, False
    return ms, killed


def stage2(prober: Prober, cand: Candidate) -> dict[str, Any]:
    """Double n from 16 until the 2n probe takes at least 100 ms."""
    max_n = cand.max_n()
    n = STAGE2_START_N
    last: dict[str, Any] | None = None
    t_n: float | None = None
    killed_n = False
    while 2 * n <= max_n:
        if t_n is None:
            t_n, killed_n = prober.probe(cand, n)
            if killed_n and n == STAGE2_START_N:
                # A probe killed at the smallest n meets the bar (AC-4.4); the 2n probe is skipped.
                return {"candidate": cand.kind, "n": n, "t_n_ms": KILL_MS, "t_2n_ms": None, "ratio": None,
                        "killed": True, "reached_floor": True, "meets": True}
        t_2n, killed_2n = prober.probe(cand, 2 * n)
        if t_2n >= FLOOR_MS and not killed_2n and not killed_n:
            # The deciding pair: four more fresh-process probes of each, median of five (a host under
            # load makes the time bimodal; the minimum would pair a fast n with a slow 2n).
            ns, n2s = [t_n], [t_2n]
            for _ in range(CONFIRM_RUNS):
                ns.append(run_probe_ms(prober, cand, n)[0])
                n2s.append(run_probe_ms(prober, cand, 2 * n)[0])
            # a kill counts as KILL_MS; a median at KILL_MS is a kill, so the 1.6 s rule applies
            t_n, t_2n = statistics.median(ns), statistics.median(n2s)
            killed_n, killed_2n = t_n >= KILL_MS, t_2n >= KILL_MS
        ratio = t_2n / max(t_n, 1e-3)
        last = {"candidate": cand.kind, "n": n, "t_n_ms": round(t_n, 3), "t_2n_ms": round(t_2n, 3),
                "ratio": round(ratio, 2), "killed": killed_2n}
        if t_2n >= FLOOR_MS or killed_2n:
            last["reached_floor"] = True
            last["meets"] = meets_bar(t_n, t_2n, killed_2n) and not killed_n
            return last
        n *= 2
        t_n, killed_n = t_2n, killed_2n
    if last is None:
        last = {"candidate": cand.kind, "n": None, "t_n_ms": None, "t_2n_ms": None, "ratio": None, "killed": False}
    last["reached_floor"] = False
    last["meets"] = False
    return last


def time_runtime(runtime: str, pattern: str, cands: list[Candidate]) -> dict[str, Any]:
    prober = Prober(runtime, pattern)
    try:
        return _time_runtime(prober, runtime, pattern, cands)
    except ProbeError as exc:
        return {"outcome": "error", "error": str(exc)}


def _time_runtime(prober: Prober, runtime: str, pattern: str, cands: list[Candidate]) -> dict[str, Any]:
    top = rank_candidates(prober, cands)
    if prober.invalid:
        return {"outcome": "error", "error": "pattern does not compile in %s" % runtime}
    best: dict[str, Any] | None = None
    reached = False
    for cand in top:
        res = stage2(prober, cand)
        reached = reached or res["reached_floor"]
        if res["meets"]:
            best = res
            break
        if best is None or (res["t_2n_ms"] or 0) > (best["t_2n_ms"] or 0):
            best = res
        if prober.invalid:
            return {"outcome": "error", "error": "pattern does not compile in %s" % runtime}
    outcome = "meets" if best is not None and best["meets"] else ("miss" if reached else "not_measured")
    out: dict[str, Any] = {"outcome": outcome}
    if best is not None:
        out.update({k: best[k] for k in ("candidate", "n", "t_n_ms", "t_2n_ms", "ratio", "killed")})
    out["probes"] = prober.count
    return out


def cmd_time(args: argparse.Namespace) -> int:
    rows = []
    with open(args.patterns, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rec = json.loads(line)
                if "pattern" in rec:
                    rows.append(rec)
    if args.subset is not None and args.subset < len(rows):
        rng = random.Random(args.seed)
        keep = sorted(rng.sample(range(len(rows)), args.subset))
        rows = [rows[i] for i in keep]
    runtimes = {"py": ["py"], "node": ["node"], "both": ["py", "node"]}[args.runtime]
    counts = {"meets": 0, "miss": 0, "not_measured": 0, "error": 0}
    for k, rec in enumerate(rows):
        pattern = rec["pattern"]
        t0 = time.monotonic()
        cands = build_candidates(pattern, WITNESSES.get(pattern, []))
        per: dict[str, dict[str, Any]] = {rt: time_runtime(rt, pattern, cands) for rt in runtimes}
        outcomes = [r["outcome"] for r in per.values()]
        if "meets" in outcomes:
            outcome = "meets"
        elif "miss" in outcomes:
            outcome = "miss"
        elif "not_measured" in outcomes:
            outcome = "not_measured"
        else:
            outcome = "error"
        counts[outcome] += 1
        out = {"id": rec.get("id"), "pattern": pattern, "outcome": outcome}
        out.update(per)
        emit(out)
        log("time %d/%d %s %s (%.1f s)" % (k + 1, len(rows), outcome, pattern[:60], time.monotonic() - t0))
    emit({"summary": {"patterns": len(rows), **counts}})
    log("time: " + json.dumps(counts))
    return 0


# ---------------------------------------------------------------------------------------------
# speed: AC-4.8
# ---------------------------------------------------------------------------------------------

_LETTERS_DIGITS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"


def _nested_alt() -> str:
    pat = "(a*|b)"
    for _ in range(99):
        pat = "(" + pat + "|b)"
    return pat


def crafted_patterns() -> list[tuple[str, str]]:
    """The SEC-19 pattern and the crafted worst cases of the AD-14 check-speed table, each built
    from its row. Distinct letters stand in where a row says "letters"."""
    lit32 = "bcdefghijklmnopqrstuvwyz" + "01234567"  # 32 literals, none of a, x
    g1 = "ABCDEFGHIJKLMNOP"
    g2 = "QRSTUVWXYZ0123456"[:16]
    g3 = "abcdefghijklmnop"[:16]
    out: list[tuple[str, str]] = [
        ("a? x170, a x172", "a?" * 170 + "a" * 172),
        ("(.? x150, 62 letters and digits x3, .*)", ".?" * 150 + _LETTERS_DIGITS * 3 + ".*"),
        (".? x31, (?: x140 a*x x63 )?x", ".?" * 31 + "(?:" + "x" * 140 + "a*x" * 63 + ")?x"),
        ("8 nested (.? x12, (?:), a*x x50, )?", (".?" * 12 + "(?:") * 8 + "a*x" * 50 + ")?" * 8 + "x"),
        ("a? x120, a x120, b* x5", "a?" * 120 + "a" * 120 + "b*" * 5),
        ("127 nested capture groups around .*a, each )?", "(" * 127 + ".*a" + ")?" * 127),
        ("100 nested (a*|b) levels", _nested_alt()),
        ("SEC-19 511-code-point pattern", "[a-z]*[a-z]{2}" * 36 + "[a-z]*!"),
        ("W1", ".?" * 31 + lit32 + "(?:" + g1 + "a*x" * 63 + ")?" + "(?:" + g2 + "a*x" * 62 + ")?" + "x"),
        ("W3", ".?" * 31 + lit32 + "(?:" + g1 + "a*x" * 63 + ")?" + "(?=" + g2 + "a*x" * 62 + ")" + "x"),
        ("W6", ".?" * 31 + lit32[:31] + "(?:" + "U" * 16 + "a*x" * 63 + ")?" + "(?:" + "U" * 16 + "a*x" * 62 + ")?" + "x"),
        ("W8", ".?" * 31 + lit32[:16] + "(?:" + g1 + "a*x" * 63 + ")?" + "(?:" + g2 + "a*x" * 62 + ")?" + "x"),
        ("W10", ".?" * 29 + lit32[:12] + "".join("(?:" + g + "a*b*c*x" * 18 + ")?" for g in (g1, g2, g3)) + "x"),
        ("review candidate", ".*" * 31 + "(?:" + "a" * 200 + "|z)" + "y" + "(?=" + "[^y]*|" * 36 + "[^y]*)"),
    ]
    # S1: eight groups of `a*` and a letter, 17 times, with 17 distinct letters in each group.
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    s1_groups = ["(?:" + "".join("a*" + letters[(k * 3 + i) % 26] for i in range(17)) + ")?" for k in range(8)]
    out.append(("S1", ".?" * 23 + lit32[:16] + "".join(s1_groups) + "x"))
    return out


# Code points of each row as stated in AD-14.
CRAFTED_CODE_POINTS = {
    "a? x170, a x172": 512, "(.? x150, 62 letters and digits x3, .*)": 488,
    ".? x31, (?: x140 a*x x63 )?x": 397, "8 nested (.? x12, (?:), a*x x50, )?": 383,
    "a? x120, a x120, b* x5": 370, "127 nested capture groups around .*a, each )?": 384,
    "100 nested (a*|b) levels": 402, "SEC-19 511-code-point pattern": 511, "W1": 512, "W3": 511,
    "W6": 511, "W8": 496, "W10": 512, "S1": 511, "review candidate": 494,
}


def cmd_speed(args: argparse.Namespace) -> int:
    patterns: list[str] = []
    with open(args.sample, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                rec = json.loads(line)
                if "pattern" in rec:
                    patterns.append(rec["pattern"])
    base_dist = Path(args.base_dist).resolve()
    log("speed: %d sample patterns" % len(patterns))
    with tempfile.TemporaryDirectory(prefix="redos-base-") as tmp:
        extract_python_tree(args.base, Path(tmp))
        base_root = Path(tmp)
        total = {}
        total[("py", "base")] = sum(r["check_ms"] for r in py_verdicts(base_root, patterns))
        total[("py", "work")] = sum(r["check_ms"] for r in py_verdicts(REPO, patterns))
        total[("node", "base")] = sum(r["check_ms"] for r in node_verdicts(patterns, base_dist))
        total[("node", "work")] = sum(r["check_ms"] for r in node_verdicts(patterns))
        log("speed: sample done")
        for rt in ("py", "node"):
            b, w = total[(rt, "base")], total[(rt, "work")]
            emit({"kind": "sample", "runtime": rt, "patterns": len(patterns), "base_ms": round(b, 1),
                  "work_ms": round(w, 1), "ratio": round(w / b, 3) if b else None, "ceiling": 2})
        for name, pattern in crafted_patterns():
            if len(pattern) != CRAFTED_CODE_POINTS[name]:
                log("speed: note: %s has %d code points, the AD-14 row says %d"
                    % (name, len(pattern), CRAFTED_CODE_POINTS[name]))
            row: dict[str, Any] = {"kind": "crafted", "name": name, "code_points": len(pattern),
                                   "ceiling_ms": 50 if name.startswith("SEC-19") else 100}
            for rt in ("py", "node"):
                for which in ("base", "work"):
                    times = []
                    for _ in range(5):
                        if rt == "py":
                            root = base_root if which == "base" else REPO
                            rec = py_verdicts(root, [pattern])[0]
                        else:
                            rec = node_verdicts([pattern], base_dist if which == "base" else None)[0]
                        times.append(rec["check_ms"])
                    row["%s_%s_ms" % (rt, which)] = round(min(times), 2)
                    row["%s_%s_ok" % (rt, which)] = rec["ok"]
            emit(row)
            log("speed: %s done" % name)
    return 0


# ---------------------------------------------------------------------------------------------


def main(argv: Iterable[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="ReDoS sweep tool (Task 003-01)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("sample", help="seeded pattern sample and verdict lists (AC-4.6)")
    sp.add_argument("--seed", type=int, default=DEFAULT_SEED)
    sp.add_argument("--count", type=int, default=DEFAULT_COUNT)
    sp.add_argument("--base", default=DEFAULT_BASE)
    sp.add_argument("--list", choices=("over", "loose", "diff"))
    sp.set_defaults(fn=cmd_sample)

    tp = sub.add_parser("time", help="the AC-4.4 timing bar")
    tp.add_argument("--patterns", required=True)
    tp.add_argument("--subset", type=int)
    tp.add_argument("--seed", type=int, default=DEFAULT_SEED)
    tp.add_argument("--runtime", choices=("py", "node", "both"), default="both")
    tp.set_defaults(fn=cmd_time)

    xp = sub.add_parser("speed", help="check speed, base against work tree (AC-4.8)")
    xp.add_argument("--sample", required=True)
    xp.add_argument("--base", required=True)
    xp.add_argument("--base-dist", required=True)
    xp.set_defaults(fn=cmd_speed)

    args = ap.parse_args(list(argv) if argv is not None else None)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
