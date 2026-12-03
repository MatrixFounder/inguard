#!/usr/bin/env node
// Task 003-01 (AC-4.4, AC-4.6, AC-4.8): TS verdicts of `checkRegexSafety` for the ReDoS sweep
// tool (`scripts/redos_sweep.py`). Node built-ins only. No CI job runs it.
//
// stdin : JSON lines {"id", "pattern"}
// stdout: one JSON line {"id", "ok", "reason", "check_ms"} per input line, in input order.
//         `reason` is null when ok; `check_ms` is the time of the first call of the pattern in
//         this process (the checker is warmed with one unrelated pattern before the first line).
// CLI   : node scripts/redos-verdicts.mjs [--dist DIR]   (DIR default: `dist` of this checkout;
//         the base build of AC-4.8 passes the `dist` of a `0efbcf9` worktree)
import { createInterface } from 'node:readline';
import { existsSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { performance } from 'node:perf_hooks';
import { fileURLToPath, pathToFileURL } from 'node:url';

function parseArgs(argv) {
  let dist = join(dirname(fileURLToPath(import.meta.url)), '..', 'dist');
  for (let i = 0; i < argv.length; i += 1) {
    if (argv[i] === '--dist' && i + 1 < argv.length) {
      dist = argv[i + 1];
      i += 1;
    } else {
      process.stderr.write(`redos-verdicts: unknown argument ${argv[i]}\n`);
      process.exit(2);
    }
  }
  return resolve(dist);
}

const dist = parseArgs(process.argv.slice(2));
const modPath = join(dist, 'esm', '_redos.js');
if (!existsSync(modPath)) {
  process.stderr.write(`redos-verdicts: ${modPath} not found (run npm run build)\n`);
  process.exit(2);
}
const { checkRegexSafety } = await import(pathToFileURL(modPath).href);

// Warm-up with an unrelated pattern, so the first measured pattern does not pay JIT start.
checkRegexSafety('(?:warm|up)+[0-9]{2}x$');

const out = [];
let pending = 0;
function flush() {
  if (out.length > 0) {
    process.stdout.write(out.join(''));
    out.length = 0;
  }
  pending = 0;
}

const rl = createInterface({ input: process.stdin, crlfDelay: Infinity });
for await (const line of rl) {
  if (line.trim() === '') continue;
  let rec;
  try {
    rec = JSON.parse(line);
  } catch {
    rec = null;
  }
  if (rec === null || typeof rec !== 'object' || typeof rec.pattern !== 'string') {
    out.push(`${JSON.stringify({ id: rec?.id ?? null, ok: false, reason: 'bad_input', check_ms: 0 })}\n`);
  } else {
    const t0 = performance.now();
    const res = checkRegexSafety(rec.pattern);
    const ms = performance.now() - t0;
    out.push(
      `${JSON.stringify({ id: rec.id ?? null, ok: res.ok, reason: res.ok ? null : (res.reason ?? null), check_ms: ms })}\n`,
    );
  }
  pending += 1;
  if (pending >= 512) flush();
}
flush();
