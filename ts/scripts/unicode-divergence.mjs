#!/usr/bin/env node
/**
 * Unicode-version parity sweep for `normalize` / `matchView`.
 *
 * Runs every code point through NFKC, 1:1 simple lowercase (first code point of
 * `toLowerCase()`, `U+0130 -> 'i'`), the `Cf` / `M` / `Mn` category tests and the Latin diacritic
 * fold of rule C-15 step 4 (full NFD is one letter a..z plus `Mn` marks only) in this Node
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

const PY_SWEEP = String.raw`
import sys, unicodedata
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
    if n != ch or lo != ch or flags or fold:
        out.append("%X:%s:%X:%s:%s" % (cp, n.encode("utf-8").hex(), ord(lo), flags, fold))
sys.stdout.write("\n".join(out))
`;

export function dumpNode() {
  const reCf = /^\p{Cf}$/u;
  const reM = /^\p{M}$/u;
  const reMn = /^\p{Mn}$/u;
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
    if (n !== ch || lo !== ch || flags !== '' || fold !== '') {
      out.push(
        `${cp.toString(16).toUpperCase()}:${Buffer.from(n, 'utf8').toString('hex')}:` +
          `${lo.codePointAt(0).toString(16).toUpperCase()}:${flags}:${fold}`,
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
      return execFileSync(exe, ['-I', '-c', PY_SWEEP], { encoding: 'utf8', maxBuffer: 1 << 28 });
    } catch (err) {
      if (forced) {
        throw new Error(`PYTHON=${forced} could not be run: ${err.message}`);
      }
      lastErr = err;
    }
  }
  throw new Error(`No usable Python interpreter found (set PYTHON): ${lastErr?.message ?? ''}`);
}

export function parseDump(text) {
  const map = new Map();
  for (const line of text.split('\n')) {
    if (line === '') continue;
    if (line.startsWith('#')) {
      map.header = line.slice(1);
      continue;
    }
    const parts = line.split(':');
    const [cp, n, lo, flags] = parts;
    // A dump from before the step 4 column has 4 fields; the table then carries no fold column.
    if (parts.length < 5) map.noFold = true;
    map.set(Number.parseInt(cp, 16), `${n}:${lo}:${flags ?? ''}:${parts[4] ?? ''}`);
  }
  return map;
}

export function divergentFrom(tables) {
  const all = new Set();
  for (const t of tables) for (const cp of t.keys()) all.add(cp);
  const bad = [];
  for (const cp of [...all].sort((a, b) => a - b)) {
    const ch = String.fromCodePoint(cp);
    const identity = `${Buffer.from(ch, 'utf8').toString('hex')}:${cp.toString(16).toUpperCase()}::`;
    // A table without the fold column is compared on the first three fields; when any table
    // lacks the column, only the tables that have it are compared on all four.
    const anyOld = tables.some((t) => t.noFold);
    const cut = (v) => v.slice(0, v.lastIndexOf(':'));
    const vals = new Set(tables.map((t) => (anyOld ? cut(t.get(cp) ?? identity) : (t.get(cp) ?? identity))));
    if (anyOld && new Set(tables.filter((t) => !t.noFold).map((t) => t.get(cp) ?? identity)).size > 1) {
      bad.push(cp);
      continue;
    }
    if (vals.size > 1) bad.push(cp);
  }
  return bad;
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
    const checked = tables.map((t) => String(t.header ?? 'unknown'));
    process.stdout.write(`checked: ${checked.join('; ')}\n`);
    const bad = divergentFrom(tables);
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
          'supported runtimes. normalize() and matchView() pass them through unchanged in TS and ' +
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
    } else {
      const listed = loadList();
      const missing = bad.filter((cp) => !listed.has(cp));
      if (missing.length > 0) {
        process.stderr.write(`unlisted divergences: ${missing.map(hex).join(' ')}\n`);
        process.exit(1);
      }
      process.stdout.write(`ok: ${bad.length} divergent, all listed\n`);
    }
  } else {
    process.stderr.write('usage: --dump | --dump-python | --check | --write [--replace] [--extra files...]\n');
    process.exit(2);
  }
}
