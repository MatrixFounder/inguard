/**
 * Test runner wrapper for `npm test`.
 *
 * Discovers `*.test.mjs` files under a directory (default `ts/test`), runs them with
 * `node --test` using the TAP reporter, and exits non-zero when the child fails, when zero
 * tests passed (glob mismatch, empty directory, files without tests, all tests skipped), or
 * when `*.test.{js,cjs,ts,mts,cts}` files exist that this runner does not execute.
 *
 * Usage: node ts/scripts/run-tests.mjs [testDir]
 */
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const testDir = path.resolve(process.argv[2] ?? path.join(scriptDir, '..', 'test'));

const UNSUPPORTED_TEST_FILE_RE = /\.test\.(?:js|cjs|ts|mts|cts)$/;

function collect(dir, out = [], unsupported = []) {
  if (!fs.existsSync(dir)) {
    return { files: out, unsupported };
  }
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      collect(full, out, unsupported);
    } else if (entry.name.endsWith('.test.mjs')) {
      out.push(full);
    } else if (UNSUPPORTED_TEST_FILE_RE.test(entry.name)) {
      unsupported.push(full);
    }
  }
  out.sort();
  unsupported.sort();
  return { files: out, unsupported };
}

const { files, unsupported } = collect(testDir);
if (unsupported.length > 0) {
  console.error(`run-tests: test files the runner does not execute: ${unsupported.join(', ')}`);
  process.exit(1);
}
if (files.length === 0) {
  console.error(`run-tests: no *.test.mjs files found under ${testDir}`);
  process.exit(1);
}
const fileSet = new Set(files);

const env = { ...process.env };
delete env.NODE_TEST_CONTEXT;

const child = spawn(
  process.execPath,
  ['--test', '--test-reporter=tap', '--test-reporter-destination=stdout', ...files],
  { env, stdio: ['ignore', 'pipe', 'inherit'] },
);

let output = '';
child.stdout.on('data', (chunk) => {
  output += chunk;
  process.stdout.write(chunk);
});

function lastCount(label) {
  const counts = [...output.matchAll(new RegExp(`^# ${label} (\\d+)\\s*$`, 'gm'))];
  return counts.length > 0 ? Number(counts[counts.length - 1][1]) : 0;
}

child.on('close', (code, signal) => {
  // A file that registers no test() is reported as one passing top-level result named by its
  // path; it must not count as an executed test.
  const placeholders = [...output.matchAll(/^ok \d+ - (.+?)\s*$/gm)].filter((m) =>
    fileSet.has(m[1]),
  ).length;
  const passed = lastCount('pass') - placeholders;
  if (passed <= 0) {
    console.error('run-tests: zero tests passed (no tests, all skipped, or empty files); failing');
    process.exit(1);
  }
  if (signal !== null) {
    console.error(`run-tests: child terminated by ${signal}`);
    process.exit(1);
  }
  process.exit(code ?? 1);
});
