#!/usr/bin/env node
/**
 * Unicode-version parity sweep for `normalize` / `matchView`.
 *
 * Runs every code point through NFKC, 1:1 simple lowercase (first code point of
 * `toLowerCase()`, `U+0130 -> 'i'`), the `Cf` / `M` / `Mn` category tests and the Latin diacritic
 * fold of rule C-15 step 4 (full NFD is one letter a..z plus `Mn` marks only), the `trim` column
 * (`White_Space` union `Cf`) and the `ws` column (JS `\s`) in this Node
 * runtime and in Python (`PYTHON` env var, else `.venv/bin/python`, else `python3`), then
 * compares the two tables.
 *
 * Usage:
 *   node ts/scripts/unicode-divergence.mjs --dump          # print this runtime's table
 *   node ts/scripts/unicode-divergence.mjs --check         # exit 1 on divergence not in the list
 *   node ts/scripts/unicode-divergence.mjs --write         # MERGE into assets/unicode/divergent-codepoints.json
 *   node ts/scripts/unicode-divergence.mjs --write --replace   # rebuild the list from scratch
 *   node ts/scripts/unicode-divergence.mjs --dump-python   # print the embedded Python sweep program
 *   node ts/scripts/unicode-divergence.mjs --write --extra dump1.txt [dump2.txt ...]
 *       also fold in tables from other interpreters. Reproduce a dump with, e.g.:
 *       python3.12 -I -c "$(node ts/scripts/unicode-divergence.mjs --dump-python)" > py312.txt
 *
 * When the PYTHON env var is set, only that interpreter is used and a failure to run it is fatal.
 */
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const REPO_ROOT = path.resolve(fileURLToPath(new URL('../..', import.meta.url)));
const LIST_PATH = path.join(REPO_ROOT, 'assets/unicode/divergent-codepoints.json');

const UNICODE_SETS_PATH = path.join(REPO_ROOT, 'python/inguard/_unicode_sets.py');

const PY_SWEEP_TEMPLATE = String.raw`
import sys, unicodedata, importlib.util
# Library sets, loaded by path (stdlib only; no inguard import). argv[1] overrides the default,
# the absolute path of the repository's file embedded when the program is printed.
_p = sys.argv[1] if len(sys.argv) > 1 else __SETS_PATH__
_spec = importlib.util.spec_from_file_location("_inguard_unicode_sets", _p)
_m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_m)
_ws = bytearray(0x110000)
for _lo, _hi in _m.WHITESPACE_EXACT_INTERVALS:
    for _c in range(_lo, _hi + 1):
        _ws[_c] = 1
out = ["#python %s unicode %s" % (sys.version.split()[0], unicodedata.unidata_version)]
for cp in range(0x110000):
    if 0xD800 <= cp <= 0xDFFF:
        continue
    ch = chr(cp)
    n = unicodedata.normalize("NFKC", ch)
    lo = "i" if cp == 0x130 else ch.lower()[0]
    cat = unicodedata.category(ch)
    d = unicodedata.normalize("NFD", ch)
    fold = d[0] if (len(d) > 1 and "a" <= d[0] <= "z" and all(unicodedata.category(m) == "Mn" for m in d[1:])) else ""
    flags = ("f" if cat == "Cf" else "") + ("m" if cat.startswith("M") else "") + ("n" if cat == "Mn" else "")
    trim = "t" if _m.is_trimmable(ch) else ""
    ws = "s" if _ws[cp] else ""
    if n != ch or lo != ch or flags or fold or trim or ws:
        out.append("%X:%s:%X:%s:%s:%s:%s" % (cp, n.encode("utf-8").hex(), ord(lo), flags, fold, trim, ws))
sys.stdout.write("\n".join(out))
`;
const PY_SWEEP = PY_SWEEP_TEMPLATE.replace('__SETS_PATH__', () => JSON.stringify(UNICODE_SETS_PATH));

export function dumpNode() {
  const reCf = /^\p{Cf}$/u;
  const reM = /^\p{M}$/u;
  const reMn = /^\p{Mn}$/u;
  const reTrim = /^[\p{White_Space}\p{Cf}]$/u;
  const reWs = /^\s$/u;
  const out = [`#node ${process.version} unicode ${process.versions.unicode}`];
  for (let cp = 0; cp < 0x110000; cp += 1) {
    if (cp >= 0xd800 && cp <= 0xdfff) continue;
    const ch = String.fromCodePoint(cp);
    const n = ch.normalize('NFKC');
    const lo = cp === 0x130 ? 'i' : String.fromCodePoint(ch.toLowerCase().codePointAt(0));
    const flags =
      (reCf.test(ch) ? 'f' : '') + (reM.test(ch) ? 'm' : '') + (reMn.test(ch) ? 'n' : '');
    const d = Array.from(ch.normalize('NFD'));
    const fold =
      d.length > 1 && d[0] >= 'a' && d[0] <= 'z' && d.slice(1).every((m) => reMn.test(m)) ? d[0] : '';
    const trim = reTrim.test(ch) ? 't' : '';
    const ws = reWs.test(ch) ? 's' : '';
    if (n !== ch || lo !== ch || flags !== '' || fold !== '' || trim !== '' || ws !== '') {
      out.push(
        `${cp.toString(16).toUpperCase()}:${Buffer.from(n, 'utf8').toString('hex')}:` +
          `${lo.codePointAt(0).toString(16).toUpperCase()}:${flags}:${fold}:${trim}:${ws}`,
      );
    }
  }
  return out.join('\n');
}

export function dumpPython() {
  const forced = process.env.PYTHON;
  const candidates = forced ? [forced] : [path.join(REPO_ROOT, '.venv/bin/python'), 'python3'];
  let lastErr;
  for (const exe of candidates) {
    try {
      return execFileSync(exe, ['-I', '-c', PY_SWEEP, UNICODE_SETS_PATH], { encoding: 'utf8', maxBuffer: 1 << 28 });
    } catch (err) {
      if (forced) {
        throw new Error(`PYTHON=${forced} could not be run: ${err.message}`);
      }
      lastErr = err;
    }
  }
  throw new Error(`No usable Python interpreter found (set PYTHON): ${lastErr?.message ?? ''}`);
}

// Columns of a dump row after the code point.
export const COLUMNS = ['nfkc', 'lower', 'flags', 'fold', 'trim', 'ws'];

export function parseDump(text) {
  const map = new Map();
  let width = COLUMNS.length;
  for (const line of text.split('\n')) {
    if (line === '') continue;
    if (line.startsWith('#')) {
      map.header = line.slice(1);
      continue;
    }
    const parts = line.split(':');
    // A dump from before a column was added has fewer fields; the table then carries no such
    // column and is compared on the columns it has (4 fields: no fold; 5: no trim / ws).
    width = Math.min(width, parts.length - 1);
    map.set(Number.parseInt(parts[0], 16), parts.slice(1).join(':'));
  }
  map.width = width;
  return map;
}

function tableWidth(t) {
  if (typeof t.width === 'number') return t.width;
  const first = t.values().next().value;
  return first === undefined ? COLUMNS.length : first.split(':').length;
}

// Per code point: the names of the columns that differ among the tables that have the column.
export function divergenceDetails(tables) {
  const all = new Set();
  for (const t of tables) for (const cp of t.keys()) all.add(cp);
  const widths = tables.map(tableWidth);
  const out = [];
  for (const cp of [...all].sort((a, b) => a - b)) {
    const identity = [Buffer.from(String.fromCodePoint(cp), 'utf8').toString('hex'), cp.toString(16).toUpperCase()];
    const rows = tables.map((t) => {
      const v = t.get(cp);
      return v === undefined ? identity : v.split(':');
    });
    const columns = [];
    for (let k = 0; k < COLUMNS.length; k += 1) {
      const seen = new Set();
      for (let i = 0; i < tables.length; i += 1) {
        if (widths[i] > k) seen.add(rows[i][k] ?? '');
      }
      if (seen.size > 1) columns.push(COLUMNS[k]);
    }
    if (columns.length > 0) out.push({ cp, columns });
  }
  return out;
}

export function divergentFrom(tables) {
  return divergenceDetails(tables).map((d) => d.cp);
}

export function toRanges(cps) {
  const ranges = [];
  for (const cp of cps) {
    const last = ranges[ranges.length - 1];
    if (last !== undefined && last[1] + 1 === cp) last[1] = cp;
    else ranges.push([cp, cp]);
  }
  return ranges;
}

export function loadList() {
  const doc = JSON.parse(fs.readFileSync(LIST_PATH, 'utf8'));
  return listFromDoc(doc);
}

function listFromDoc(doc) {
  const set = new Set();
  for (const [lo, hi] of doc.ranges) {
    for (let cp = Number.parseInt(lo, 16); cp <= Number.parseInt(hi, 16); cp += 1) set.add(cp);
  }
  return set;
}

function hex(cp) {
  return cp.toString(16).toUpperCase().padStart(4, '0');
}

const args = process.argv.slice(2);
if (process.argv[1] === fileURLToPath(import.meta.url)) {
  if (args.includes('--dump')) {
    process.stdout.write(dumpNode());
  } else if (args.includes('--dump-python')) {
    process.stdout.write(PY_SWEEP);
  } else if (args.includes('--check') || args.includes('--write')) {
    const nodeTable = parseDump(dumpNode());
    const pyTable = parseDump(dumpPython());
    const tables = [nodeTable, pyTable];
    const extraIdx = args.indexOf('--extra');
    if (extraIdx >= 0) {
      for (const f of args.slice(extraIdx + 1)) tables.push(parseDump(fs.readFileSync(f, 'utf8')));
    }
    for (const [name, t] of [['node', nodeTable], ['python', pyTable]]) {
      if (t.width !== COLUMNS.length) {
        process.stderr.write(`the live ${name} table has ${t.width} columns, expected ${COLUMNS.length}\n`);
        process.exit(1);
      }
    }
    const checked = tables.map((t) => String(t.header ?? 'unknown'));
    process.stdout.write(`checked: ${checked.join('; ')}\n`);
    const details = divergenceDetails(tables);
    // AD-10: the list is read by normalize / matchView only. TRIM_RE, BLANK_RE, the Python trim table
    // and regex `\s` do not read it, so a `trim` / `ws` divergence can never be listed: it is
    // reported separately and fails the run in both modes.
    const isListCol = (c) => c !== 'trim' && c !== 'ws';
    const listable = details
      .filter((d) => d.columns.some(isListCol))
      .map((d) => ({ cp: d.cp, columns: d.columns.filter(isListCol) }));
    const nonListable = details.filter((d) => d.columns.some((c) => !isListCol(c)));
    const bad = listable.map((d) => d.cp);
    const fmt = (d) => `U+${hex(d.cp)} (${d.columns.join(',')})`;
    const reportNonListable = (verb) => {
      process.stderr.write(
        `trim / ws divergences ${verb}: ${nonListable.map(fmt).join(' ')}\n` +
          'trim / ws divergences cannot be listed (needs a literal fix in both runtimes or an architect decision):\n',
      );
      for (const d of nonListable) {
        const cf = tables.some((t) => (t.get(d.cp) ?? '').split(':')[2]?.includes('f'));
        const why = d.columns.includes('ws')
          ? 'Zs / JS \\s class: architect decision'
          : cf
            ? 'Cf: architect decision'
            : 'White_Space: use the shared literal in TS TRIM_RE / BLANK_RE instead of \\p{White_Space}';
        process.stderr.write(`  U+${hex(d.cp)}: ${why}\n`);
      }
    };
    if (args.includes('--write')) {
      let existing = { covers: [], cps: new Set() };
      if (!args.includes('--replace') && fs.existsSync(LIST_PATH)) {
        const old = JSON.parse(fs.readFileSync(LIST_PATH, 'utf8'));
        existing = { covers: Array.isArray(old.covers) ? old.covers : [], cps: listFromDoc(old) };
      }
      const merged = [...new Set([...existing.cps, ...bad])].sort((a, b) => a - b);
      const covers = [...new Set([...existing.covers, ...checked])];
      const doc = {
        schema: 'inguard.unicode_divergence/1',
        description:
          'Code points whose NFKC, 1:1 simple lowercase, Cf/M/Mn category, or the Latin diacritic fold (rule C-15 step 4) differ between the ' +
          'supported runtimes (the White_Space-or-Cf trim set and the JS `\\s` class are swept too but never listed: a difference there fails the check). ' +
          'normalize() and matchView() pass them through unchanged in TS and ' +
          'Python (divergent marks are therefore not stripped). Regenerate (merging) with: ' +
          'node ts/scripts/unicode-divergence.mjs --write [--extra dump...]',
        covers,
        count: merged.length,
        ranges: toRanges(merged).map(([lo, hi]) => [hex(lo), hex(hi)]),
      };
      const text = JSON.stringify(doc, null, 2)
        .replace(/\[\s+"([0-9A-F]+)",\s+"([0-9A-F]+)"\s+\]/g, '["$1", "$2"]')
        .replace(/"covers": \[([^\]]*)\]/, (_m, body) => `"covers": [${body.replace(/\s*\n\s*/g, ' ').trim()}]`);
      fs.writeFileSync(LIST_PATH, `${text}\n`);
      process.stdout.write(`wrote ${merged.length} code points\n`);
      if (nonListable.length > 0) {
        reportNonListable('NOT written');
        process.exit(1);
      }
    } else {
      const listed = loadList();
      const missing = listable.filter((d) => !listed.has(d.cp));
      if (missing.length > 0) {
        process.stderr.write(`unlisted divergences: ${missing.map(fmt).join(' ')}\n`);
      }
      if (nonListable.length > 0) reportNonListable('found');
      if (missing.length > 0 || nonListable.length > 0) process.exit(1);
      process.stdout.write(`ok: ${bad.length} divergent, all listed\n`);
    }
  } else {
    process.stderr.write('usage: --dump | --dump-python | --check | --write [--replace] [--extra files...]\n');
    process.exit(2);
  }
}
