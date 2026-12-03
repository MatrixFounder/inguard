/**
 * Portable YAML rule-pack loader, L1 `matchView` scanner, and isolated
 * subprocess ReDoS linter package.
 *
 * Ported from `whip-insight/skills/default/call-analysis/lib/redos.js` and
 * `obsidian-llm-wiki/tests/test_h6_injection_canary.py`:
 * - Parses `inguard.rules/1` YAML files or inline YAML strings (`yaml` package).
 * - Expands `{{WB_L}}` -> `(?<![А-Яа-яЁёA-Za-z0-9_])` and `{{WB_R}}` ->
 *   `(?![А-Яа-яЁёA-Za-z0-9_])`, enforces `_redos.checkRegexSafety`, and compiles
 *   with `gu` flags into an immutable `RulePack`.
 * - Evaluates compiled rules against the L1 view of each unit (rule C-15: raw pre-pass, `normalize`,
 *   `matchView`, gap fold; built by `_l1_view.ts`),
 *   maps UTF-16 match indices to Unicode code points and raw `Unit` offsets via
 *   `mapNormSpanToRaw`, and emits L1 `Finding[]` (`severity: null`).
 * - Runs `_redos.checkRegexSafety` plus isolated `child_process` ReDoS probes
 *   (`REDOS_PROBE_MS = 50`, `START_ALLOWANCE_MS = 2000`, `SIGKILL`) in `lintRulePack`.
 */

import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import { isScalar, parseDocument, visit } from 'yaml';

import {
  REDOS_PROBE_MS,
  START_ALLOWANCE_MS,
  checkRegexSafety,
} from '../_redos.js';
import type { Doc, Finding, Lang } from '../_types.js';
import { CHANNELS } from '../_types.js';
import { validateSchema } from '../_schemas.js';
import { mapNormSpanToRaw, normalize } from '../normalize/index.js';
import { hasExplicitYamlTag, hasYamlDirective, hasYamlRawHazard, violatesYamlStructure } from '../_yaml_gate.js';
import { buildL1Targets, diacriticFold, L1_GAP_FOLD, L1_RAW_PREPASS } from './_l1_view.js';
import { BASE_PROBE_CHARS, buildBaseProbeInputs } from './_probes.js';

export interface CompiledRule {
  readonly id: string;
  readonly family: string;
  readonly description?: string;
  readonly pattern: string;
}

export interface RulePack {
  readonly schema: 'inguard.rules/1';
  readonly pack: string;
  readonly lang: Lang;
  readonly version: string;
  readonly rules: readonly CompiledRule[];
}

export interface LintRuleError {
  readonly ruleId: string;
  readonly reason: string;
}

export interface LintOptions {
  readonly probeMs?: number;
  readonly startAllowanceMs?: number;
}

export interface LintResult {
  readonly ok: boolean;
  readonly errors: readonly LintRuleError[];
}

interface InternalCompiledRule {
  readonly id: string;
  readonly expanded: string;
  readonly regex: RegExp;
}

interface ProbeRuleInput {
  readonly id: string;
  readonly pattern: string;
  readonly extraChars: readonly string[];
  readonly probes: readonly string[];
}

interface ProbeRuleOutput {
  readonly id: string;
  readonly ok: boolean;
  readonly ms?: number;
  readonly error?: string;
}

const WB_L_MACRO = '{{WB_L}}';
const WB_R_MACRO = '{{WB_R}}';
const WB_L_EXPANSION = '(?<![А-Яа-яЁёA-Za-z0-9_])';
const WB_R_EXPANSION = '(?![А-Яа-яЁёA-Za-z0-9_])';
const GAP_MACRO = '{{GAP}}';
const GAP_EXPANSION = '(?:[ \\t]*\\n[ \\t]*|[ \\t]+)';

const ID_RE = /^[a-z0-9._-]{1,64}$/;
const VERSION_BAD_RE = /[\x00-\x1f\x7f\u2028\u2029\u0085]/u;
const TOP_LEVEL_KEYS = new Set(['schema', 'pack', 'lang', 'version', 'rules']);
const RULE_KEYS = new Set(['id', 'family', 'description', 'pattern']);
const LANG_SET: ReadonlySet<string> = new Set(['ru', 'en']);
const CHANNEL_SET: ReadonlySet<string> = new Set(CHANNELS);

const UTF8_FATAL_DECODER = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true });

const COMPILED_CACHE = new WeakMap<RulePack, readonly InternalCompiledRule[]>();

// Inline Node child worker script: receives JSON over stdin, measures compile +
// test() runtime as child CPU time (user + system; excludes process startup and the time the
// scheduler gives to other processes, so a loaded host cannot push a clean rule over the budget; a
// catastrophic pattern is CPU-bound and is still measured in full), writes JSON.
const PROBE_WORKER_JS = `
'use strict';
let raw = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (chunk) => { raw += chunk; });
process.stdin.on('end', () => {
  let req;
  try {
    req = JSON.parse(raw);
  } catch {
    process.stdout.write(JSON.stringify({ ok: false, error: 'bad_request' }));
    return;
  }
  const baseProbes = req.baseProbes || [];
  const results = [];
  for (const item of (req.rules || [])) {
    const c0 = process.cpuUsage();
    let re;
    try {
      re = new RegExp(item.pattern, 'u');
    } catch {
      results.push({ id: item.id, ok: false, error: 'invalid_syntax' });
      continue;
    }
    const probes = baseProbes.slice();
    for (const p of (item.probes || [])) probes.push(p);
    for (const ch of (item.extraChars || [])) {
      probes.push(ch.repeat(2000) + '!');
      probes.push((ch + ' ').repeat(1000) + '!');
    }
    for (const p of probes) {
      re.lastIndex = 0;
      re.test(p);
    }
    const c1 = process.cpuUsage(c0);
    const ms = (c1.user + c1.system) / 1000;
    results.push({ id: item.id, ok: true, ms });
  }
  process.stdout.write(JSON.stringify({ ok: true, results }));
});
`;

function expandBoundaryMacros(pattern: string): string {
  return pattern
    .split(WB_L_MACRO)
    .join(WB_L_EXPANSION)
    .split(WB_R_MACRO)
    .join(WB_R_EXPANSION)
    .split(GAP_MACRO)
    .join(GAP_EXPANSION);
}

const BASE_PROBES: readonly string[] = Object.freeze(buildBaseProbeInputs());

type ProbeNode =
  | { readonly t: 'lit'; readonly c: string }
  | { readonly t: 'zero' }
  | {
      readonly t: 'class';
      readonly neg: boolean;
      readonly ranges: ReadonlyArray<readonly [number, number]>;
      readonly ws: boolean;
      readonly nws: boolean;
    }
  | { readonly t: 'group'; readonly inner: ProbeNode }
  | { readonly t: 'alt'; readonly branches: readonly ProbeNode[] }
  | { readonly t: 'seq'; readonly items: readonly ProbeNode[] }
  | { readonly t: 'quant'; readonly atom: ProbeNode; readonly lo: number; readonly hi: number };

const WS_SET: ReadonlySet<number> = new Set([
  0x09, 0x0a, 0x0b, 0x0c, 0x0d, 0x20, 0xa0, 0x1680, 0x2028, 0x2029, 0x202f, 0x205f, 0x3000, 0xfeff,
  0x2000, 0x2001, 0x2002, 0x2003, 0x2004, 0x2005, 0x2006, 0x2007, 0x2008, 0x2009, 0x200a,
]);
const PROBE_TARGET_LEN = 2000;
const PROBE_MIN_LEN = 256;
const PROBE_TOTAL_CAP = 120000;
const PROBE_TERMINATORS = ['!', '#', '~', '\x01'];

/** Tiny parser over a `checkRegexSafety`-validated pattern (C-2: probes from parsed pattern). */
class ProbeParser {
  private readonly s: readonly string[];
  private i = 0;

  constructor(src: string) {
    this.s = Array.from(src);
  }

  parse(): ProbeNode {
    const node = this.alt();
    if (this.i !== this.s.length) throw new Error('trailing pattern');
    return node;
  }

  private starts(lit: string): boolean {
    const chars = Array.from(lit);
    return chars.every((c, k) => this.s[this.i + k] === c);
  }

  private alt(): ProbeNode {
    const branches = [this.seq()];
    while (this.s[this.i] === '|') {
      this.i += 1;
      branches.push(this.seq());
    }
    return branches.length > 1 ? { t: 'alt', branches } : branches[0]!;
  }

  private seq(): ProbeNode {
    const items: ProbeNode[] = [];
    while (this.i < this.s.length && this.s[this.i] !== '|' && this.s[this.i] !== ')') {
      items.push(this.quant(this.atom()));
    }
    return { t: 'seq', items };
  }

  private atom(): ProbeNode {
    const c = this.s[this.i]!;
    if (c === '(') {
      this.i += 1;
      let zero = false;
      if (this.s[this.i] === '?') {
        if (this.starts('?:')) this.i += 2;
        else if (this.starts('?=') || this.starts('?!')) {
          this.i += 2;
          zero = true;
        } else if (this.starts('?<=') || this.starts('?<!')) {
          this.i += 3;
          zero = true;
        } else if (this.starts('?<')) {
          this.i = this.s.indexOf('>', this.i) + 1;
        } else throw new Error('group');
      }
      const inner = this.alt();
      if (this.s[this.i] !== ')') throw new Error('unclosed group');
      this.i += 1;
      return zero ? { t: 'zero' } : { t: 'group', inner };
    }
    if (c === '[') return this.cls();
    if (c === '\\') return this.escape(false) as ProbeNode;
    this.i += 1;
    if (c === '.') return { t: 'lit', c: 'a' };
    if (c === '^' || c === '$') return { t: 'zero' };
    return { t: 'lit', c };
  }

  private escape(inClass: boolean): ProbeNode | { readonly t: 'ws' } | { readonly t: 'nws' } {
    this.i += 1;
    const e = this.s[this.i]!;
    this.i += 1;
    const simple: Record<string, string> = { t: '\t', n: '\n', r: '\r', f: '\f', v: '\v', '0': '\0' };
    if (e in simple) return { t: 'lit', c: simple[e]! };
    if (e === 's') return inClass ? { t: 'ws' } : { t: 'lit', c: ' ' };
    if (e === 'S') return inClass ? { t: 'nws' } : { t: 'lit', c: 'a' };
    if ('dDwW'.includes(e)) return { t: 'lit', c: 'a' };
    if (e === 'b' || e === 'B') return inClass ? { t: 'lit', c: '\b' } : { t: 'zero' };
    if (e === 'u') {
      if (this.s[this.i] === '{') {
        const j = this.s.indexOf('}', this.i);
        const cp = parseInt(this.s.slice(this.i + 1, j).join(''), 16);
        this.i = j + 1;
        return { t: 'lit', c: String.fromCodePoint(cp) };
      }
      const cp = parseInt(this.s.slice(this.i, this.i + 4).join(''), 16);
      this.i += 4;
      return { t: 'lit', c: String.fromCodePoint(cp) };
    }
    if (e === 'x') {
      const cp = parseInt(this.s.slice(this.i, this.i + 2).join(''), 16);
      this.i += 2;
      return { t: 'lit', c: String.fromCodePoint(cp) };
    }
    return { t: 'lit', c: e };
  }

  private cls(): ProbeNode {
    this.i += 1;
    let neg = false;
    if (this.s[this.i] === '^') {
      neg = true;
      this.i += 1;
    }
    const ranges: Array<readonly [number, number]> = [];
    let ws = false;
    let nws = false;
    while (this.i < this.s.length && this.s[this.i] !== ']') {
      let item: { readonly t: string; readonly c?: string };
      if (this.s[this.i] === '\\') {
        item = this.escape(true);
      } else {
        item = { t: 'lit', c: this.s[this.i]! };
        this.i += 1;
      }
      if (item.t === 'ws') {
        ws = true;
        continue;
      }
      if (item.t === 'nws') {
        nws = true;
        continue;
      }
      const lo = item.c!.codePointAt(0)!;
      let hi = lo;
      if (this.s[this.i] === '-' && this.i + 1 < this.s.length && this.s[this.i + 1] !== ']') {
        this.i += 1;
        if (this.s[this.i] === '\\') {
          const hiItem = this.escape(true);
          hi = hiItem.t === 'lit' ? (hiItem as { c: string }).c.codePointAt(0)! : lo;
        } else {
          hi = this.s[this.i]!.codePointAt(0)!;
          this.i += 1;
        }
      }
      ranges.push([lo, hi]);
    }
    this.i += 1;
    return { t: 'class', neg, ranges, ws, nws };
  }

  private quant(atom: ProbeNode): ProbeNode {
    const c = this.s[this.i];
    let lo: number;
    let hi: number;
    if (c === '*') {
      lo = 0;
      hi = Infinity;
      this.i += 1;
    } else if (c === '+') {
      lo = 1;
      hi = Infinity;
      this.i += 1;
    } else if (c === '?') {
      lo = 0;
      hi = 1;
      this.i += 1;
    } else if (c === '{') {
      const j = this.s.indexOf('}', this.i);
      const parts = this.s.slice(this.i + 1, j).join('').split(',');
      lo = parseInt(parts[0]!, 10);
      hi = parts.length === 1 ? lo : parts[1] === '' ? Infinity : parseInt(parts[1]!, 10);
      this.i = j + 1;
    } else {
      return atom;
    }
    if (this.s[this.i] === '?') this.i += 1;
    return { t: 'quant', atom, lo, hi };
  }
}

function classHas(node: Extract<ProbeNode, { t: 'class' }>, cp: number): boolean {
  const hit =
    node.ranges.some(([lo, hi]) => lo <= cp && cp <= hi) ||
    (node.ws && WS_SET.has(cp)) ||
    (node.nws && !WS_SET.has(cp));
  return hit !== node.neg;
}

function classRep(node: Extract<ProbeNode, { t: 'class' }>): string {
  if (!node.neg) {
    if (node.ranges.length > 0) return String.fromCodePoint(node.ranges[0]![0]);
    return node.ws ? ' ' : 'a';
  }
  for (const cand of ['a', '!', '1', ' ', '\n', 'я']) {
    if (!classHas(node, cand.codePointAt(0)!)) return cand;
  }
  return 'a';
}

function shortestOf(node: ProbeNode): string {
  switch (node.t) {
    case 'lit':
      return node.c;
    case 'class':
      return classRep(node);
    case 'group':
      return shortestOf(node.inner);
    case 'alt':
      return node.branches.map(shortestOf).reduce((a, b) => (b.length < a.length ? b : a));
    case 'seq':
      return node.items.map(shortestOf).join('');
    case 'quant':
      return shortestOf(node.atom).repeat(node.lo);
    default:
      return '';
  }
}

function expandOf(node: ProbeNode, half = false): string {
  switch (node.t) {
    case 'lit':
    case 'class':
      return shortestOf(node);
    case 'group':
      return expandOf(node.inner, half);
    case 'alt':
      return node.branches.map((b) => expandOf(b, half)).reduce((a, b) => (b.length < a.length ? b : a));
    case 'seq':
      return node.items.map((b) => expandOf(b, half)).join('');
    case 'quant': {
      const body = expandOf(node.atom, half);
      if (body.length === 0) return '';
      if (node.hi > 1) {
        let reps = Math.max(node.lo, Math.ceil(1000 / body.length));
        // `half`: bounded repeats use half their upper bound, so adjacent bounded repeats that
        // share a character set can split the run in many ways (multi-chain backtracking)
        if (half && node.hi !== Infinity) reps = Math.max(node.lo, Math.ceil(node.hi / 2));
        if (node.hi !== Infinity) reps = Math.min(reps, node.hi);
        reps = Math.max(1, Math.min(reps, Math.max(1, Math.floor(3000 / body.length))));
        return body.repeat(reps);
      }
      return body;
    }
    default:
      return '';
  }
}

function probeBodies(node: ProbeNode): string[] {
  if (node.t === 'group' && node.inner.t === 'alt') {
    return [...new Set(node.inner.branches.map(shortestOf))];
  }
  return [shortestOf(node)];
}

function collectQuantifiedBodies(node: ProbeNode, out: string[]): void {
  switch (node.t) {
    case 'quant':
      if (node.hi > 1) {
        for (const b of probeBodies(node.atom)) if (b.length > 0) out.push(b);
      }
      collectQuantifiedBodies(node.atom, out);
      break;
    case 'group':
      collectQuantifiedBodies(node.inner, out);
      break;
    case 'alt':
      for (const b of node.branches) collectQuantifiedBodies(b, out);
      break;
    case 'seq':
      for (const b of node.items) collectQuantifiedBodies(b, out);
      break;
    default:
  }
}

/** A terminator that occurs nowhere in the pattern source, so it cannot complete a match. */
function terminatorFor(patternSource: string): string {
  for (const cand of PROBE_TERMINATORS) if (!patternSource.includes(cand)) return cand;
  return '\x02';
}

/** Probe inputs from the parsed pattern: repeated shortest element bodies + a whole-pattern probe. */
function buildPatternProbes(expandedPattern: string): string[] {
  let ast: ProbeNode;
  try {
    ast = new ProbeParser(expandedPattern).parse();
  } catch {
    return [];
  }
  const bodies: string[] = [];
  collectQuantifiedBodies(ast, bodies);
  const probes: string[] = [];
  const unique = [...new Set(bodies)];
  // Every distinct quantified body is probed; the budget is an input-length cap shared by all.
  const perProbe = Math.max(
    PROBE_MIN_LEN,
    Math.min(PROBE_TARGET_LEN, Math.floor(PROBE_TOTAL_CAP / Math.max(1, unique.length))),
  );
  const term = terminatorFor(expandedPattern);
  for (const body of unique) {
    const reps = Math.max(1, Math.ceil(perProbe / Array.from(body).length));
    probes.push(body.repeat(reps) + term);
  }
  // Whole-pattern probes drop the last code point (the tail the match needs) and end with the
  // terminator, so the match can never complete and the engine must exhaust its backtracking.
  const dropLast = (text: string): string => Array.from(text).slice(0, -1).join('');
  const whole = dropLast(expandOf(ast));
  if (whole.length > 0) probes.push(whole + term);
  const halfBody = dropLast(expandOf(ast, true));
  if (halfBody.length > 0 && halfBody !== whole) {
    probes.push(halfBody.repeat(Math.max(1, Math.min(64, Math.ceil(PROBE_TARGET_LEN / halfBody.length)))) + term);
  }
  return probes;
}

/**
 * Code points the L1 view can never contain: A-Z, А-Я, Ё, ё, the C-15 gap-fold and raw pre-pass
 * sets (the latter includes U+001C..U+001F), U+2028/U+2029 (`normalize` maps them to a line feed),
 * and, for an EN pack (`enPack`), every code point that C-15 step 4 folds to a plain letter
 * (precomposed Latin letters such as `é`, `ế`, `ǘ`).
 */
function isUnfoldableCp(cp: number, enPack: boolean): boolean {
  if (enPack && cp >= 0xc0 && cp <= 0x10ffff && !(cp >= 0xd800 && cp <= 0xdfff)) {
    if (diacriticFold(String.fromCodePoint(cp)) !== null) return true;
  }
  return (
    (cp >= 0x41 && cp <= 0x5a) ||
    (cp >= 0x410 && cp <= 0x42f) ||
    cp === 0x401 ||
    cp === 0x451 ||
    cp === 0x2028 ||
    cp === 0x2029 ||
    (cp <= 0x10ffff && (L1_GAP_FOLD.has(String.fromCodePoint(cp)) || L1_RAW_PREPASS.has(String.fromCodePoint(cp))))
  );
}

/** True if the pattern (macros intact) holds literals, raw or as `\x`/`\u` escapes, the view never has. */
function hasUnfoldableLiteral(pattern: string, enPack: boolean): boolean {
  const cps = Array.from(pattern);
  const hex = (from: number, len: number): string => cps.slice(from, from + len).join('');
  let i = 0;
  while (i < cps.length) {
    const ch = cps[i]!;
    if (ch === '\\') {
      const nxt = cps[i + 1] ?? '';
      let cp = -1;
      let width = 2;
      if (nxt === 'v') {
        cp = 0x0b;
      } else if (nxt === 'f') {
        cp = 0x0c;
      } else if (nxt === 'x' && /^[0-9A-Fa-f]{2}$/.test(hex(i + 2, 2))) {
        cp = parseInt(hex(i + 2, 2), 16);
        width = 4;
      } else if (nxt === 'u' && cps[i + 2] === '{') {
        const j = cps.indexOf('}', i + 3);
        if (j > 0 && /^[0-9A-Fa-f]{1,6}$/.test(cps.slice(i + 3, j).join(''))) {
          cp = parseInt(cps.slice(i + 3, j).join(''), 16);
          width = j + 1 - i;
        }
      } else if (nxt === 'u' && /^[0-9A-Fa-f]{4}$/.test(hex(i + 2, 4))) {
        cp = parseInt(hex(i + 2, 4), 16);
        width = 6;
      }
      if (cp >= 0 && isUnfoldableCp(cp, enPack)) return true;
      i += width;
      continue;
    }
    if (ch === '{' && cps[i + 1] === '{') {
      let j = -1;
      for (let k = i + 2; k < cps.length - 1; k += 1) {
        if (cps[k] === '}' && cps[k + 1] === '}') {
          j = k;
          break;
        }
      }
      if (j > 0) {
        i = j + 2;
        continue;
      }
    }
    if (isUnfoldableCp(ch.codePointAt(0)!, enPack)) return true;
    i += 1;
  }
  return false;
}

function extractQuantifiedProbeChars(expandedPattern: string): string[] {
  const found: string[] = [];
  const seen = new Set<string>(BASE_PROBE_CHARS);
  let inClass = false;
  let classNegated = false;
  let firstClassChar: string | null = null;
  for (let i = 0; i < expandedPattern.length && found.length < 4; i += 1) {
    const ch = expandedPattern[i]!;
    if (ch === '\\') {
      i += 1;
      continue;
    }
    if (ch === '[' && !inClass) {
      inClass = true;
      classNegated = expandedPattern[i + 1] === '^';
      firstClassChar = null;
      if (classNegated) i += 1;
      continue;
    }
    if (ch === ']' && inClass) {
      inClass = false;
      const next = expandedPattern[i + 1];
      if (
        !classNegated &&
        firstClassChar !== null &&
        (next === '+' || next === '*' || next === '{') &&
        !seen.has(firstClassChar)
      ) {
        seen.add(firstClassChar);
        found.push(firstClassChar);
      }
      firstClassChar = null;
      continue;
    }
    if (inClass) {
      if (firstClassChar === null && /[A-Za-zА-Яа-яЁё0-9]/u.test(ch)) {
        firstClassChar = ch;
      }
      continue;
    }
    const next = expandedPattern[i + 1];
    if (next === '+' || next === '*' || next === '{') {
      if (/[A-Za-zА-Яа-яЁё0-9]/u.test(ch) && !seen.has(ch)) {
        seen.add(ch);
        found.push(ch);
      }
    }
  }
  return found;
}

function readUtf8FileStrict(filePath: string): string {
  const rawBytes = fs.readFileSync(filePath);
  try {
    return UTF8_FATAL_DECODER.decode(rawBytes);
  } catch {
    throw new RangeError(`Rule pack file is not valid UTF-8: ${filePath}`);
  }
}

function readYamlSource(source: string): string {
  if (typeof source !== 'string') {
    throw new TypeError(`Expected string for loadRulePack source, got ${typeof source}`);
  }
  if (source.trim().length === 0) {
    throw new RangeError('Rule pack source must be a non-empty file path or YAML string');
  }
  if (source.includes('\n') || source.includes('\r')) {
    return source;
  }
  let stat: fs.Stats | null = null;
  try {
    stat = fs.statSync(source);
  } catch {
    stat = null;
  }
  if (stat !== null) {
    if (!stat.isFile()) {
      throw new Error(`Rule pack path is not a regular file: ${source}`);
    }
    return readUtf8FileStrict(source);
  }
  const looksLikePath =
    !source.includes(':') &&
    (/\.(?:yaml|yml)$/i.test(source) ||
      source.startsWith('/') ||
      source.startsWith('./') ||
      source.startsWith('../'));
  if (looksLikePath) {
    // Trigger standard ENOENT error instead of parsing filename as YAML scalar
    return readUtf8FileStrict(source);
  }
  return source;
}

const GUARDED_SCALAR_KEYS: ReadonlySet<string> = new Set([
  'schema',
  'pack',
  'lang',
  'version',
  'id',
  'family',
]);
// Plain scalars that YAML 1.1 or 1.2 would resolve to a non-string (bool/null/number/timestamp).
const NON_STRING_PLAIN_RE =
  /^(?:|~|null|Null|NULL|y|Y|yes|Yes|YES|n|N|no|No|NO|true|True|TRUE|false|False|FALSE|on|On|ON|off|Off|OFF|[-+]?(?:[0-9][0-9_]*|0x[0-9a-fA-F_]+|0o?[0-7_]+|0b[01_]+)|[-+]?(?:[0-9][0-9_]*)?\.[0-9_]*(?:[eE][-+]?[0-9]+)?|[-+]?[0-9][0-9_]*(?:\.[0-9_]*)?[eE][-+]?[0-9]+|[-+]?[0-9][0-9_]*(?::[0-5]?[0-9])+(?:\.[0-9_]*)?|[-+]?\.(?:inf|Inf|INF)|\.(?:nan|NaN|NAN)|[0-9]{4}-[0-9]{2}-[0-9]{2}.*)$/u;

/**
 * Parses a rule pack with the failsafe schema (every scalar is a string) and rejects plain
 * scalars for id/family/version/lang/pack/schema that YAML 1.1 or 1.2 would not read as strings.
 */
function parseRulePackYaml(rawText: string): unknown {
  // Rule C-13, in this order: Gate A (raw text), Gate B (directives), the parse, Gate C (tags),
  // Gate D (structure). Any other error class becomes a RangeError.
  if (hasYamlRawHazard(rawText)) {
    throw new RangeError('Rule pack text holds a forbidden character, surrogate escape, key-indicator line, or document-end line');
  }
  if (hasYamlDirective(rawText)) {
    throw new RangeError('Rule pack text starts with a YAML % directive');
  }
  let doc: ReturnType<typeof parseDocument>;
  try {
    doc = parseDocument(rawText, { schema: 'failsafe', uniqueKeys: true });
  } catch (err) {
    const msg = err instanceof Error ? err.message : String(err);
    throw new RangeError(`Failed to parse rule pack YAML: ${msg}`);
  }
  if (doc.errors.length > 0) {
    throw new RangeError(`Failed to parse rule pack YAML: ${doc.errors[0]!.message}`);
  }
  try {
    if (hasExplicitYamlTag(rawText)) {
      throw new RangeError('Rule pack text uses an explicit YAML tag');
    }
    if (violatesYamlStructure(doc, rawText)) {
      throw new RangeError('Rule pack text is outside the portable YAML subset (Gate D)');
    }
  } catch (err) {
    if (err instanceof RangeError) {
      throw err;
    }
    const msg = err instanceof Error ? err.message : String(err);
    throw new RangeError(`Failed to parse rule pack YAML: ${msg}`);
  }
  let bad: string | null = null;
  visit(doc, {
    Pair(_key, pair) {
      if (
        bad === null &&
        isScalar(pair.key) &&
        GUARDED_SCALAR_KEYS.has(String(pair.key.value)) &&
        isScalar(pair.value) &&
        pair.value.type === 'PLAIN' &&
        NON_STRING_PLAIN_RE.test(String(pair.value.value ?? ''))
      ) {
        bad = `${String(pair.key.value)}: ${String(pair.value.value ?? '')}`;
      }
    },
  });
  if (bad !== null) {
    throw new RangeError(`Rule pack scalar must be a quoted string: ${bad}`);
  }
  try {
    return doc.toJS();
  } catch (err) {
    // Gate D rejects aliases first, so this is a safety net: keep the documented error kind
    const msg = err instanceof Error ? err.message : String(err);
    throw new RangeError(`Failed to parse rule pack YAML: ${msg}`);
  }
}

function isPlainRecord(val: unknown): val is Record<string, unknown> {
  return val !== null && typeof val === 'object' && !Array.isArray(val);
}

/**
 * Loads, validates, expands `{{WB_L}}`/`{{WB_R}}` macros, checks static regex
 * safety, and compiles a portable YAML rule pack into a frozen `RulePack`.
 *
 * @param source - Filesystem path or raw YAML string.
 * @returns Frozen compiled `RulePack`.
 */
export function loadRulePack(source: string): RulePack {
  const rawText = readYamlSource(source);
  const parsed = parseRulePackYaml(rawText);

  if (!isPlainRecord(parsed)) {
    throw new RangeError('Rule pack YAML root must be a mapping');
  }
  for (const key of Object.keys(parsed)) {
    if (!TOP_LEVEL_KEYS.has(key)) {
      throw new RangeError(`Unknown top-level key in rule pack: ${key}`);
    }
  }

  if (parsed.schema !== 'inguard.rules/1') {
    throw new RangeError(`Unsupported rule pack schema: ${String(parsed.schema)}`);
  }
  if (typeof parsed.pack !== 'string' || !ID_RE.test(parsed.pack)) {
    throw new RangeError(`Invalid rule pack name: ${String(parsed.pack)}`);
  }
  if (typeof parsed.lang !== 'string' || !LANG_SET.has(parsed.lang)) {
    throw new RangeError(`Invalid rule pack lang: ${String(parsed.lang)}`);
  }
  const lang = parsed.lang as Lang;

  if (
    typeof parsed.version !== 'string' ||
    parsed.version.length === 0 ||
    parsed.version.length > 64 ||
    VERSION_BAD_RE.test(parsed.version)
  ) {
    throw new RangeError(`Invalid rule pack version: ${String(parsed.version)}`);
  }
  if (!Array.isArray(parsed.rules)) {
    throw new RangeError('Rule pack "rules" must be a list');
  }

  const seenIds = new Set<string>();
  const rules: CompiledRule[] = [];
  const compiledEntries: InternalCompiledRule[] = [];

  for (let i = 0; i < parsed.rules.length; i += 1) {
    const entry = parsed.rules[i];
    if (!isPlainRecord(entry)) {
      throw new RangeError(`Rule entry at index ${i} must be a mapping`);
    }
    for (const key of Object.keys(entry)) {
      if (!RULE_KEYS.has(key)) {
        throw new RangeError(`Unknown key '${key}' in rule at index ${i}`);
      }
    }
    if (typeof entry.id !== 'string' || !ID_RE.test(entry.id)) {
      throw new RangeError(`Invalid rule id at index ${i}: ${String(entry.id)}`);
    }
    if (seenIds.has(entry.id)) {
      throw new RangeError(`Duplicate rule id '${entry.id}' in pack '${parsed.pack}'`);
    }
    if (`rules:${parsed.pack}/${entry.id}`.length > 128) {
      throw new RangeError(`Rule source 'rules:${parsed.pack}/${entry.id}' exceeds 128 chars`);
    }
    seenIds.add(entry.id);

    if (typeof entry.family !== 'string' || !ID_RE.test(entry.family)) {
      throw new RangeError(`Invalid rule family for '${entry.id}': ${String(entry.family)}`);
    }
    if (entry.description !== undefined && typeof entry.description !== 'string') {
      throw new RangeError(`Invalid rule description for '${entry.id}'`);
    }
    if (typeof entry.pattern !== 'string' || entry.pattern.length === 0) {
      throw new RangeError(`Rule '${entry.id}' pattern must be a non-empty string`);
    }

    const expanded = expandBoundaryMacros(entry.pattern);
    const safety = checkRegexSafety(expanded, { lang });
    if (!safety.ok) {
      throw new RangeError(
        `Unsafe or non-portable rule '${entry.id}': ${safety.reason ?? 'invalid_syntax'}`,
      );
    }

    let regex: RegExp;
    try {
      regex = new RegExp(expanded, 'gu');
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      throw new RangeError(`Failed to compile rule '${entry.id}': ${msg}`);
    }

    const compiledRule: CompiledRule = Object.freeze({
      id: entry.id,
      family: entry.family,
      ...(entry.description !== undefined ? { description: entry.description } : {}),
      pattern: entry.pattern,
    });
    rules.push(compiledRule);
    compiledEntries.push(Object.freeze({ id: entry.id, expanded, regex }));
  }

  // The scalar checks above keep their reasons; the schema is the final structural gate (AC-10.8).
  const verdict = validateSchema('rules', parsed);
  if (!verdict.ok) {
    throw new RangeError(`Rule pack does not match inguard.rules/1: ${verdict.errors.join('; ')}`);
  }

  const rulePack: RulePack = Object.freeze({
    schema: 'inguard.rules/1',
    pack: parsed.pack,
    lang,
    version: parsed.version,
    rules: Object.freeze(rules),
  });
  COMPILED_CACHE.set(rulePack, Object.freeze(compiledEntries));
  return rulePack;
}

function getCompiledEntriesForScan(pack: RulePack): readonly InternalCompiledRule[] {
  if (!isPlainRecord(pack)) {
    throw new TypeError('Expected RulePack object for pack');
  }
  const cached = COMPILED_CACHE.get(pack);
  if (cached !== undefined) {
    return cached;
  }
  if (pack.schema !== 'inguard.rules/1') {
    throw new RangeError(`Unsupported rule pack schema: ${String(pack.schema)}`);
  }
  if (typeof pack.pack !== 'string' || !ID_RE.test(pack.pack)) {
    throw new RangeError(`Invalid rule pack name: ${String(pack.pack)}`);
  }
  if (typeof pack.lang !== 'string' || !LANG_SET.has(pack.lang)) {
    throw new RangeError(`Invalid rule pack lang: ${String(pack.lang)}`);
  }
  if (!Array.isArray(pack.rules)) {
    throw new TypeError('Expected pack.rules to be an array');
  }

  const compiled: InternalCompiledRule[] = [];
  const seenIds = new Set<string>();
  for (let i = 0; i < pack.rules.length; i += 1) {
    const r = pack.rules[i];
    if (!isPlainRecord(r) || typeof r.id !== 'string' || typeof r.pattern !== 'string') {
      throw new TypeError(`Invalid rule entry at index ${i}`);
    }
    if (!ID_RE.test(r.id) || seenIds.has(r.id) || `rules:${pack.pack}/${r.id}`.length > 128) {
      throw new RangeError(`Invalid or duplicate rule id: ${r.id}`);
    }
    seenIds.add(r.id);
    if (r.pattern.length === 0) {
      throw new RangeError(`Rule '${r.id}' pattern must be non-empty`);
    }
    const expanded = expandBoundaryMacros(r.pattern);
    const safety = checkRegexSafety(expanded, { lang: pack.lang });
    if (!safety.ok) {
      throw new RangeError(
        `Unsafe or non-portable rule '${r.id}': ${safety.reason ?? 'invalid_syntax'}`,
      );
    }
    compiled.push(
      Object.freeze({
        id: r.id,
        expanded,
        regex: new RegExp(expanded, 'gu'),
      }),
    );
  }
  return compiled;
}

/**
 * Scans a document against a compiled L1 `RulePack` via the L1 view of each unit (rule C-15: raw
 * pre-pass, `normalize`, `matchView`, gap fold and marks on separators)
 * and emits frozen L1 `Finding[]` with raw code-point spans mapped via `mapNormSpanToRaw`.
 *
 * @param doc - Untrusted input document.
 * @param pack - Compiled L1 rule pack.
 * @returns Frozen array of L1 `Finding` records (`severity: null`).
 */
export function scanRules(doc: Doc, pack: RulePack): readonly Finding[] {
  if (!isPlainRecord(doc)) {
    throw new TypeError('Expected Doc object for doc');
  }
  if (typeof doc.channel !== 'string' || !CHANNEL_SET.has(doc.channel)) {
    throw new RangeError(`Invalid doc channel: ${String(doc.channel)}`);
  }
  if (!Array.isArray(doc.units)) {
    throw new TypeError('Expected doc.units to be an array');
  }

  const compiledRules = getCompiledEntriesForScan(pack);
  if (doc.units.length === 0 || compiledRules.length === 0) {
    return Object.freeze([]);
  }

  const findings: Finding[] = [];
  let prevI = -1;

  for (let uIdx = 0; uIdx < doc.units.length; uIdx += 1) {
    const unit = doc.units[uIdx];
    if (
      !isPlainRecord(unit) ||
      typeof unit.i !== 'number' ||
      !Number.isSafeInteger(unit.i) ||
      unit.i < 0 ||
      typeof unit.text !== 'string'
    ) {
      throw new TypeError(`Invalid Unit at index ${uIdx}`);
    }
    if (unit.i <= prevI) {
      throw new RangeError(`Unit.i must be strictly increasing (index ${uIdx})`);
    }
    prevI = unit.i;
    if (unit.text.length === 0) {
      continue;
    }

    const l1 = buildL1Targets(unit.text, pack.lang === 'en');
    const norm = l1.norm;
    if (norm.text.length === 0) {
      continue;
    }
    const { utf16ToCp, targets } = l1;

    for (const entry of compiledRules) {
      const seen = new Map<string, readonly [number, number]>();
      for (const target of targets) {
        const re = entry.regex;
        re.lastIndex = 0;
        let m: RegExpExecArray | null;
        while ((m = re.exec(target)) !== null) {
          if (m[0].length === 0) {
            re.lastIndex += (target.codePointAt(re.lastIndex) ?? 0) > 0xffff ? 2 : 1;
            continue;
          }
          const normStart = utf16ToCp[m.index]!;
          const normEnd = utf16ToCp[m.index + m[0].length]!;
          if (normEnd > normStart) {
            seen.set(`${normStart}:${normEnd}`, [normStart, normEnd]);
          }
        }
      }
      const spans = [...seen.values()].sort((x, y) => (x[0] !== y[0] ? x[0] - y[0] : x[1] - y[1]));
      for (const [normStart, normEnd] of spans) {
        const [charFrom, charTo] = mapNormSpanToRaw(norm.toSrc, normStart, normEnd);
        findings.push(
          Object.freeze({
            layer: 'L1',
            source: `rules:${pack.pack}/${entry.id}`,
            addressee: 'none',
            target: 'none',
            mode: 'none',
            severity: null,
            span: Object.freeze({
              unit_from: unit.i,
              unit_to: unit.i,
              char_from: charFrom,
              char_to: charTo,
            }),
          }),
        );
      }
    }
  }

  return Object.freeze(findings);
}

function probeUsesShell(): boolean {
  if (process.platform === 'win32') return false;
  try {
    fs.accessSync('/bin/sh', fs.constants.X_OK);
    return true;
  } catch {
    return false;
  }
}

function runProbeBatch(
  rules: readonly ProbeRuleInput[],
  timeoutMs: number,
):
  | { readonly ok: true; readonly results: readonly ProbeRuleOutput[] }
  | { readonly ok: false; readonly reason: string } {
  // P-4: the kernel, not only this parent, bounds the child. On POSIX the worker starts through
  // `sh` with `ulimit -t N` (RLIMIT_CPU, whole seconds); `exec` keeps the pid, so the parent's
  // SIGKILL hits node itself. At soft == hard (what `ulimit -t` sets) Linux sends SIGKILL at N CPU
  // seconds, macOS sends SIGXCPU (terminate); both work inside one synchronous `test()` and with
  // the parent dead. RLIMIT_CPU counts every thread of the process, and node's helper threads
  // (GC, libuv) can make CPU time exceed wall time (measured up to 1.84x), so
  // N = 2 * ceil(T / 1000) + 1 keeps a live parent's wall `timeout` T first. Gaps, parent-only
  // timeout as before: win32 (no `ulimit`) and a host without an executable `/bin/sh`.
  const cpuLimitS = 2 * Math.max(1, Math.ceil(timeoutMs / 1000)) + 1;
  const [cmd, args] = probeUsesShell()
    ? ['/bin/sh', ['-c', `ulimit -t ${cpuLimitS} 2>/dev/null; exec "$0" -e "$1"`, process.execPath, PROBE_WORKER_JS]]
    : [process.execPath, ['-e', PROBE_WORKER_JS]];
  const res = spawnSync(cmd, args, {
    env: Object.fromEntries(Object.entries(process.env).filter(([k]) => k !== 'NODE_OPTIONS')),
    input: JSON.stringify({ baseProbes: BASE_PROBES, rules }),
    timeout: timeoutMs,
    killSignal: 'SIGKILL',
    maxBuffer: 1 << 20,
    encoding: 'utf8',
    stdio: ['pipe', 'pipe', 'pipe'],
  });

  if (res.error !== undefined) {
    const errCode = (res.error as NodeJS.ErrnoException).code;
    if (errCode === 'ETIMEDOUT') {
      return { ok: false, reason: 'redos_probe_timeout' };
    }
    return { ok: false, reason: 'redos_probe_error' };
  }
  if (res.signal !== null) {
    return { ok: false, reason: 'redos_probe_timeout' };
  }
  if (res.status !== 0) {
    return { ok: false, reason: 'redos_probe_error' };
  }

  let parsed: unknown;
  try {
    parsed = JSON.parse(res.stdout || '{}');
  } catch {
    return { ok: false, reason: 'redos_probe_error' };
  }
  if (!isPlainRecord(parsed) || parsed.ok !== true || !Array.isArray(parsed.results)) {
    return { ok: false, reason: 'redos_probe_error' };
  }
  return { ok: true, results: parsed.results as ProbeRuleOutput[] };
}

/**
 * Lints every rule in `pack` via `_redos.checkRegexSafety` (AC-6.4) and
 * isolated `child_process` ReDoS probes (`REDOS_PROBE_MS = 50`,
 * `START_ALLOWANCE_MS = 2000`, `SIGKILL`; AC-6.5).
 *
 * @param pack - Rule pack to validate.
 * @param opts - Optional probe timeout budget overrides.
 * @returns Frozen `LintResult` listing every failing `ruleId` and `reason`.
 */
export function lintRulePack(pack: RulePack, opts?: LintOptions): LintResult {
  if (!isPlainRecord(pack)) {
    throw new TypeError('Expected RulePack object for pack');
  }
  if (pack.schema !== 'inguard.rules/1') {
    throw new RangeError(`Unsupported rule pack schema: ${String(pack.schema)}`);
  }
  if (typeof pack.pack !== 'string' || !ID_RE.test(pack.pack)) {
    throw new RangeError(`Invalid rule pack name: ${String(pack.pack)}`);
  }
  if (typeof pack.lang !== 'string' || !LANG_SET.has(pack.lang)) {
    throw new RangeError(`Invalid rule pack lang: ${String(pack.lang)}`);
  }
  if (!Array.isArray(pack.rules)) {
    throw new TypeError('Expected pack.rules to be an array');
  }
  if (opts !== undefined && (opts === null || typeof opts !== 'object' || Array.isArray(opts))) {
    throw new TypeError('Expected LintOptions object for opts');
  }

  const probeMs = opts?.probeMs ?? REDOS_PROBE_MS;
  if (typeof probeMs !== 'number' || !Number.isFinite(probeMs) || probeMs <= 0) {
    throw new RangeError(`Expected positive finite number for probeMs, got ${String(probeMs)}`);
  }

  const startAllowanceMs = opts?.startAllowanceMs ?? START_ALLOWANCE_MS;
  if (
    typeof startAllowanceMs !== 'number' ||
    !Number.isFinite(startAllowanceMs) ||
    startAllowanceMs < 0
  ) {
    throw new RangeError(
      `Expected non-negative finite number for startAllowanceMs, got ${String(startAllowanceMs)}`,
    );
  }

  if (pack.rules.length === 0) {
    return Object.freeze({ ok: true, errors: Object.freeze([]) });
  }

  const lang = pack.lang as Lang;
  const errorByIndex = new Map<number, LintRuleError>();
  const toProbe: Array<{ readonly index: number; readonly input: ProbeRuleInput }> = [];
  const seenIds = new Set<string>();

  for (let i = 0; i < pack.rules.length; i += 1) {
    const rule = pack.rules[i];
    if (!isPlainRecord(rule)) {
      errorByIndex.set(i, Object.freeze({ ruleId: `<index:${i}>`, reason: 'invalid_rule_entry' }));
      continue;
    }
    const ruleId = typeof rule.id === 'string' && rule.id.length > 0 ? rule.id : `<index:${i}>`;
    if (typeof rule.id !== 'string' || !ID_RE.test(rule.id)) {
      errorByIndex.set(i, Object.freeze({ ruleId, reason: 'invalid_rule_id' }));
      continue;
    }
    if (seenIds.has(rule.id)) {
      errorByIndex.set(i, Object.freeze({ ruleId, reason: 'duplicate_rule_id' }));
      continue;
    }
    seenIds.add(rule.id);

    if (`rules:${pack.pack}/${rule.id}`.length > 128) {
      errorByIndex.set(i, Object.freeze({ ruleId, reason: 'source_too_long' }));
      continue;
    }
    if (typeof rule.family !== 'string' || !ID_RE.test(rule.family)) {
      errorByIndex.set(i, Object.freeze({ ruleId, reason: 'invalid_rule_family' }));
      continue;
    }
    if (typeof rule.pattern !== 'string' || rule.pattern.length === 0) {
      errorByIndex.set(i, Object.freeze({ ruleId, reason: 'empty_pattern' }));
      continue;
    }

    const expanded = expandBoundaryMacros(rule.pattern);
    const safety = checkRegexSafety(expanded, { lang });
    if (!safety.ok) {
      errorByIndex.set(
        i,
        Object.freeze({ ruleId, reason: safety.reason ?? 'invalid_syntax' }),
      );
      continue;
    }
    if (hasUnfoldableLiteral(rule.pattern, lang === 'en')) {
      errorByIndex.set(i, Object.freeze({ ruleId, reason: 'literal_not_in_folded_view' }));
      continue;
    }

    toProbe.push({
      index: i,
      input: {
        id: rule.id,
        pattern: expanded,
        extraChars: extractQuantifiedProbeChars(expanded),
        probes: buildPatternProbes(expanded),
      },
    });
  }

  if (toProbe.length > 0) {
    const singleTimeoutMs = Math.ceil(probeMs) + Math.ceil(startAllowanceMs);
    if (toProbe.length === 1) {
      const item = toProbe[0]!;
      const run = runProbeBatch([item.input], singleTimeoutMs);
      if (!run.ok) {
        errorByIndex.set(item.index, Object.freeze({ ruleId: item.input.id, reason: run.reason }));
      } else {
        const r = run.results[0];
        if (r === undefined || !r.ok) {
          errorByIndex.set(
            item.index,
            Object.freeze({ ruleId: item.input.id, reason: r?.error ?? 'redos_probe_error' }),
          );
        } else if (typeof r.ms === 'number' && r.ms > probeMs) {
          errorByIndex.set(
            item.index,
            Object.freeze({ ruleId: item.input.id, reason: 'redos_probe_exceeded' }),
          );
        }
      }
    } else {
      // Fast path: probe all statically valid rules in one isolated child process.
      // If the batch hangs or fails, isolate each rule individually to pinpoint offenders.
      const batchBudget = Math.min(Math.ceil(probeMs) * toProbe.length, 2000);
      const batchTimeoutMs = batchBudget + Math.ceil(startAllowanceMs);
      const batchRun = runProbeBatch(
        toProbe.map((t) => t.input),
        batchTimeoutMs,
      );
      if (batchRun.ok && batchRun.results.length === toProbe.length) {
        for (let k = 0; k < toProbe.length; k += 1) {
          const item = toProbe[k]!;
          const r = batchRun.results[k];
          if (r === undefined || !r.ok) {
            errorByIndex.set(
              item.index,
              Object.freeze({ ruleId: item.input.id, reason: r?.error ?? 'redos_probe_error' }),
            );
          } else if (typeof r.ms === 'number' && r.ms > probeMs) {
            errorByIndex.set(
              item.index,
              Object.freeze({ ruleId: item.input.id, reason: 'redos_probe_exceeded' }),
            );
          }
        }
      } else {
        for (const item of toProbe) {
          const single = runProbeBatch([item.input], singleTimeoutMs);
          if (!single.ok) {
            errorByIndex.set(
              item.index,
              Object.freeze({ ruleId: item.input.id, reason: single.reason }),
            );
          } else {
            const r = single.results[0];
            if (r === undefined || !r.ok) {
              errorByIndex.set(
                item.index,
                Object.freeze({ ruleId: item.input.id, reason: r?.error ?? 'redos_probe_error' }),
              );
            } else if (typeof r.ms === 'number' && r.ms > probeMs) {
              errorByIndex.set(
                item.index,
                Object.freeze({ ruleId: item.input.id, reason: 'redos_probe_exceeded' }),
              );
            }
          }
        }
      }
    }
  }

  const orderedErrors: LintRuleError[] = [];
  for (let i = 0; i < pack.rules.length; i += 1) {
    const err = errorByIndex.get(i);
    if (err !== undefined) {
      orderedErrors.push(err);
    }
  }

  return Object.freeze({
    ok: orderedErrors.length === 0,
    errors: Object.freeze(orderedErrors),
  });
}
