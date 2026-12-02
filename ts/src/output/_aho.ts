/**
 * Multi-pattern scan seam of `checkOutput` (rule C-14, Tasks 002-07 and 002-33). Internal leaf
 * module: not in the package `exports` map, imports nothing.
 *
 * `linearScan` is the retained reference implementation (the encode-variant scan of `checkOutput`,
 * moved here unchanged). `buildMatcher` builds an Aho-Corasick automaton over all patterns (build
 * cost linear in the total pattern length) whose `scan` reads the text once and returns exactly
 * what `linearScan` returns: the same patterns, the same first-occurrence UTF-16 indexes, the same
 * (pattern) order, duplicates included.
 *
 * `buildScanner` is what `checkOutput` calls: it dedupes the patterns and, per scanned text, picks
 * the automaton only where it pays off and fits under a hard size cap (see `AHO_K`, `AHO_CAP`);
 * otherwise it runs `linearScan`. Both paths return identical results. Sizes are UTF-16 units here
 * and code points in the Python twin, so the choice may differ between runtimes for astral text,
 * the results never do.
 */

/**
 * One pattern occurrence: the pattern and the index of its first occurrence in the text. In TS the
 * index is a UTF-16 code-unit offset; the Python twin reports a code-point offset.
 */
export interface Match {
  readonly pattern: string;
  readonly index: number;
}

/**
 * Reference scan: every pattern that occurs in `text`, in pattern order.
 *
 * @param text Text to search.
 * @param patterns Patterns to look for.
 * @returns One `Match` per occurring pattern (first occurrence).
 */
export function linearScan(text: string, patterns: readonly string[]): Match[] {
  const out: Match[] = [];
  for (const pattern of patterns) {
    const index = text.indexOf(pattern);
    if (index >= 0) {
      out.push({ pattern, index });
    }
  }
  return out;
}

/** Test-only work counters of the matcher (never part of the public API). */
export interface AhoStats {
  /** Number of automaton `scan` calls that read a text. */
  readonly scans: number;
  /** Text positions consumed by all automaton scans (one per UTF-16 code unit read). */
  readonly steps: number;
  /** Automaton builds. */
  readonly builds: number;
  /** Texts scanned by the linear reference path of `buildScanner`. */
  readonly linearScans: number;
}

let SCANS = 0;
let STEPS = 0;
let BUILDS = 0;
let LINEAR = 0;
let PEAK_LIVE = 0;

/** @returns A snapshot of the work counters. */
export function __ahoStats(): AhoStats {
  return { scans: SCANS, steps: STEPS, builds: BUILDS, linearScans: LINEAR };
}

/** Resets the work counters. */
export function __resetAhoStats(): void {
  SCANS = 0;
  STEPS = 0;
  BUILDS = 0;
  LINEAR = 0;
  PEAK_LIVE = 0;
}

/**
 * Test-only: records how many pattern units `checkOutput` holds alive at once (collected variants,
 * or one fragment's variants while streaming).
 *
 * @param units Currently live pattern units.
 */
export function __ahoNoteLive(units: number): void {
  if (units > PEAK_LIVE) {
    PEAK_LIVE = units;
  }
}

/** @returns The peak number of live pattern units noted since the last reset. */
export function __ahoPeakLiveUnits(): number {
  return PEAK_LIVE;
}

/** Shortest pattern `checkOutput` can produce (`encodeVariants` minimum, in code units). */
export const AHO_MIN_PATTERN = 8;

/**
 * True when the linear scan is certain for a text of `textLen` units: every pattern has at least
 * `AHO_MIN_PATTERN` units, so `P <= T / 8` and `P*n > K*(T+n)` needs `n > 8*K`.
 *
 * @param textLen Length of the longest text to scan.
 * @returns `true` when no automaton can pay off.
 */
export function linearCertain(textLen: number): boolean {
  return textLen <= AHO_MIN_PATTERN * AHO_K;
}

/**
 * Counted `linearScan`: used by `checkOutput` to decide the collected fragments from their owner map
 * when the cap is passed.
 *
 * @param text Text to search.
 * @param patterns Patterns to look for.
 * @returns `linearScan(text, patterns)`.
 */
export function linearMatches(text: string, patterns: readonly string[]): Match[] {
  LINEAR += 1;
  return linearScan(text, patterns);
}

/**
 * Linear reference check: does any pattern occur in `text`? Same predicate as
 * `linearScan(text, patterns).length > 0`, with an early exit.
 *
 * @param text Text to search.
 * @param patterns Patterns to look for.
 * @returns `true` when at least one pattern occurs.
 */
export function linearAny(text: string, patterns: readonly string[]): boolean {
  LINEAR += 1;
  for (const pattern of patterns) {
    if (text.indexOf(pattern) >= 0) {
      return true;
    }
  }
  return false;
}

/**
 * Dispatch constant: the automaton is used for a text only when
 * `uniquePatterns * textLen > AHO_K * (totalPatternUnits + textLen)`, i.e. when the linear cost
 * (one `indexOf` pass per pattern) clearly exceeds the automaton cost (build over all pattern
 * units plus one pass over the text).
 *
 * Measured (Task 002-33 fix round, median of 3, Cyrillic fragments, `rho = P*n/(T+n)`):
 * 30 fragments of 60 chars (P=2579, T=489K): n=20K rho=101 linear 5 ms vs automaton 14 ms;
 * n=200K rho=749 linear 54 vs 15 ms; n=1M rho=1732 linear 268 vs 22 ms. 100 fragments (P=8497,
 * T=1.6M): n=20K rho=104 linear 18 vs 71 ms; n=200K rho=935 linear 182 vs 73 ms. The crossover
 * lies at rho of about 250 to 400; 300 leans to the automaton because its cost does not depend on
 * the text, while `indexOf` degrades on texts that share many prefixes with the patterns.
 */
export const AHO_K = 300;

/**
 * Hard cap on the total pattern length (UTF-16 units) the automaton may be built for. Measured
 * heap plus external memory of a built automaton: 41 MB at T=489K, 147 MB at T=1.6M (about 85
 * bytes per unit), so 750,000 units bound it near 65 MB. The one-megabyte output shape
 * (30 fragments, T about 489K) fits; one 10 KB fragment (T about 4.3M) never builds.
 */
export const AHO_CAP = 750_000;

/**
 * Decides whether the automaton beats the linear scan for one text.
 *
 * @param patternCount Number of distinct patterns.
 * @param totalUnits Total length of the distinct patterns.
 * @param textLen Length of the text to scan.
 * @returns `true` when the automaton should be built and used.
 */
export function useAutomaton(patternCount: number, totalUnits: number, textLen: number): boolean {
  return totalUnits <= AHO_CAP && patternCount * textLen > AHO_K * (totalUnits + textLen);
}

/**
 * Hybrid scanner of `checkOutput`: dedupes `patterns`, then per scanned text uses the automaton
 * (built once, on first use) or `linearScan`, per `useAutomaton`. The result equals
 * `linearScan(text, unique patterns)`.
 *
 * @param patterns Patterns to look for.
 * @returns An object with `scan(text)`.
 */
export function buildScanner(patterns: readonly string[]): { scan(text: string): Match[] } {
  const unique = [...new Set(patterns)];
  let units = 0;
  for (const pattern of unique) {
    units += pattern.length;
  }
  let matcher: { scan(text: string): Match[] } | null = null;
  return {
    scan(text: string): Match[] {
      if (!useAutomaton(unique.length, units, text.length)) {
        LINEAR += 1;
        return linearScan(text, unique);
      }
      matcher ??= buildMatcher(unique);
      return matcher.scan(text);
    },
  };
}

const EMPTY = -1;

/**
 * Builds a reusable matcher for `patterns`: an Aho-Corasick automaton over UTF-16 code units with
 * flat typed-array storage (one open-addressing edge table, no container per node).
 *
 * @param patterns Patterns to look for (the list is copied).
 * @returns An object whose `scan` equals `linearScan(text, patterns)`; the text is read once.
 */
export function buildMatcher(patterns: readonly string[]): { scan(text: string): Match[] } {
  BUILDS += 1;
  const list = [...patterns];
  // Distinct non-empty patterns get one terminal id; `slots[id]` are their positions in `list`.
  const ids = new Map<string, number>();
  const slots: number[][] = [];
  const unique: string[] = [];
  const emptySlots: number[] = [];
  let units = 0;
  list.forEach((pattern, pos) => {
    if (pattern.length === 0) {
      emptySlots.push(pos);
      return;
    }
    let id = ids.get(pattern);
    if (id === undefined) {
      id = unique.length;
      ids.set(pattern, id);
      unique.push(pattern);
      slots.push([]);
      units += pattern.length;
    }
    slots[id]!.push(pos);
  });

  const maxNodes = units + 1;
  let cap = 16;
  while (cap < 2 * maxNodes) {
    cap *= 2;
  }
  const mask = cap - 1;
  const hNode = new Int32Array(cap).fill(EMPTY);
  const hUnit = new Uint16Array(cap);
  const hVal = new Int32Array(cap);
  const slot = (node: number, unit: number): number => {
    let h = Math.imul(node ^ Math.imul(unit + 1, 0x45d9f3b), 0x9e3779b1);
    h ^= h >>> 15;
    return h & mask;
  };
  // A corrupted table must fail loudly, never loop: probes are bounded by the table size.
  const corrupt = (): never => {
    throw new Error('aho: corrupted edge table');
  };
  const getEdge = (node: number, unit: number): number => {
    let i = slot(node, unit);
    for (let probes = 0; hNode[i] !== EMPTY; probes += 1) {
      if (probes > cap) {
        corrupt();
      }
      if (hNode[i] === node && hUnit[i] === unit) {
        return hVal[i]!;
      }
      i = (i + 1) & mask;
    }
    return EMPTY;
  };

  const firstChild = new Int32Array(maxNodes).fill(EMPTY);
  const nextSibling = new Int32Array(maxNodes).fill(EMPTY);
  const unitOf = new Uint16Array(maxNodes);
  const terminal = new Int32Array(maxNodes).fill(EMPTY);
  let nodes = 1;
  for (let id = 0; id < unique.length; id += 1) {
    const pattern = unique[id]!;
    let node = 0;
    for (let k = 0; k < pattern.length; k += 1) {
      const unit = pattern.charCodeAt(k);
      let child = getEdge(node, unit);
      if (child === EMPTY) {
        child = nodes;
        nodes += 1;
        let i = slot(node, unit);
        for (let probes = 0; hNode[i] !== EMPTY; probes += 1) {
          if (probes > cap) {
            corrupt();
          }
          i = (i + 1) & mask;
        }
        hNode[i] = node;
        hUnit[i] = unit;
        hVal[i] = child;
        unitOf[child] = unit;
        nextSibling[child] = firstChild[node]!;
        firstChild[node] = child;
      }
      node = child;
    }
    terminal[node] = id;
  }

  // Failure links (breadth-first) and dictionary links (nearest terminal on the failure chain).
  const fail = new Int32Array(nodes);
  const dict = new Int32Array(nodes).fill(EMPTY);
  const queue = new Int32Array(nodes);
  let qTail = 0;
  for (let c = firstChild[0]!; c !== EMPTY; c = nextSibling[c]!) {
    queue[qTail] = c;
    qTail += 1;
  }
  for (let head = 0; head < qTail; head += 1) {
    const node = queue[head]!;
    for (let child = firstChild[node]!; child !== EMPTY; child = nextSibling[child]!) {
      const unit = unitOf[child]!;
      let f = fail[node]!;
      for (let hops = 0; f !== 0 && getEdge(f, unit) === EMPTY; hops += 1) {
        if (hops > nodes) {
          corrupt();
        }
        f = fail[f]!;
      }
      const target = getEdge(f, unit);
      const link = target !== EMPTY && target !== child ? target : 0;
      fail[child] = link;
      dict[child] = terminal[link]! >= 0 ? link : dict[link]!;
      queue[qTail] = child;
      qTail += 1;
    }
  }

  const scan = (text: string): Match[] => {
    SCANS += 1;
    const first = new Int32Array(unique.length).fill(EMPTY);
    let remaining = unique.length;
    let state = 0;
    for (let i = 0; i < text.length && remaining > 0; i += 1) {
      STEPS += 1;
      const unit = text.charCodeAt(i);
      let next = getEdge(state, unit);
      for (let hops = 0; next === EMPTY && state !== 0; hops += 1) {
        if (hops > nodes) {
          corrupt();
        }
        state = fail[state]!;
        next = getEdge(state, unit);
      }
      state = next === EMPTY ? 0 : next;
      let hops = 0;
      for (let n = terminal[state]! >= 0 ? state : dict[state]!; n > 0; n = dict[n]!) {
        hops += 1;
        if (hops > nodes) {
          corrupt();
        }
        const id = terminal[n]!;
        if (first[id]! < 0) {
          first[id] = i - unique[id]!.length + 1;
          remaining -= 1;
        }
      }
    }
    const index: number[] = new Array<number>(list.length).fill(-1);
    for (const pos of emptySlots) {
      index[pos] = 0;
    }
    for (let id = 0; id < unique.length; id += 1) {
      if (first[id]! >= 0) {
        for (const pos of slots[id]!) {
          index[pos] = first[id]!;
        }
      }
    }
    const out: Match[] = [];
    for (let pos = 0; pos < list.length; pos += 1) {
      if (index[pos]! >= 0) {
        out.push({ pattern: list[pos]!, index: index[pos]! });
      }
    }
    return out;
  };
  return { scan };
}
