import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { checkRuntimeVersions } from '../../scripts/parity-env.mjs';

const REPO_ROOT = path.resolve(fileURLToPath(new URL('../..', import.meta.url)));
const SCRIPT = path.join(REPO_ROOT, 'scripts/run-parity.mjs');
const PYTHON = path.resolve(REPO_ROOT, process.env.INGUARD_PYTHON ?? '.venv/bin/python');
const IN_CI = Boolean(process.env.CI);

/** Skips (with a reason) when the interpreter is missing locally; fails when CI is set. */
function requirePython(t) {
  if (fs.existsSync(PYTHON)) return true;
  const why = `Python interpreter ${PYTHON} not found (create .venv or set INGUARD_PYTHON)`;
  if (IN_CI) assert.fail(`${why}; the parity gate must not be skipped in CI`);
  t.skip(why);
  return false;
}

// run-parity runs up to three sequential child phases, each capped by INGUARD_PARITY_TIMEOUT_MS;
// the outer spawnSync timeout must outlive all of them so the script (not this test) reports a hang.
const CHILD_TIMEOUT_MS = 120_000;
const OUTER_TIMEOUT_MS = CHILD_TIMEOUT_MS * 5;

function runParity(env = {}, args = []) {
  return spawnSync(process.execPath, [SCRIPT, ...args], {
    cwd: REPO_ROOT,
    env: { ...process.env, INGUARD_PARITY_TIMEOUT_MS: String(CHILD_TIMEOUT_MS), ...env },
    encoding: 'utf8',
    timeout: OUTER_TIMEOUT_MS,
    killSignal: 'SIGKILL',
    maxBuffer: 64 * 1024 * 1024,
  });
}

test('TC-E2E-01: scripts/run-parity.mjs exits 0 with zero TS/Python diffs over all fourteen corpus files + smoke_dataset', (t) => {
  if (!requirePython(t)) return;
  const r = runParity();
  assert.equal(r.signal, null, `signal ${r.signal}`);
  assert.equal(r.status, 0, `exit ${r.status}\n${r.stderr.slice(-3000)}`);
  // exact pins: 1466 corpus items (4 restricted to one runtime) + 17 runner-generated entries
  assert.match(r.stderr, /TOTAL\s+files=15 compared=1479 diffs=0/);
  assert.match(r.stderr, /expected: corpus-items=1466 \(runtime-restricted: 4\) runner-generated=17/);
  assert.match(r.stderr, /AC-1\.6: 122 \(runtime x vector\) AuditRecord\[\] scanned/);
  assert.match(r.stderr, /windows: clean \(plus 4 generated-entry pairs, 16 fixed probe nonces among the needles\)/);
  assert.match(r.stderr, /lintRulePack \(ts\): en-core\.yaml=ok ru-core\.yaml=ok/);
  assert.match(r.stderr, /lintRulePack \(python\): en-core\.yaml=ok ru-core\.yaml=ok/);
  assert.match(r.stderr, /unicode-divergence --check: ok/);
  // runtimes-restricted vectors are skipped only for the runtime that cannot express them, and announced
  assert.match(r.stderr, /skipped 4 tool_policy vector\(s\) restricted to the other runtime/);
  // telemetry: stdout is exactly the JSON document; no sidecar entry without INGUARD_SIDECAR_URL
  const tel = JSON.parse(r.stdout);
  const nums = [];
  (function walk(v) {
    if (typeof v === 'number') nums.push(v);
    else if (v && typeof v === 'object') Object.values(v).forEach(walk);
  })(tel);
  assert.ok(nums.length >= 20);
  assert.ok(nums.every((n) => Number.isFinite(n) && n >= 0));
  assert.equal(tel.sidecar, undefined);
  assert.ok(tel.library_overhead_ms.ts >= 0 && tel.library_overhead_ms.python >= 0);
});

test('run-parity exits 2 with a clear message when the Python interpreter is missing (no skip, also with CI)', () => {
  for (const ci of ['', '1']) {
    const r = runParity({ INGUARD_PYTHON: '/nonexistent/python', CI: ci });
    assert.equal(r.status, 2, r.stderr);
    assert.match(r.stderr, /Python interpreter not found at \/nonexistent\/python/);
  }
});

test('run-parity reports a planted Python-side diff with the vector id and exits 1', (t) => {
  if (process.platform === 'win32') return t.skip('POSIX shell wrapper');
  if (!requirePython(t)) return;
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-parity-'));
  try {
    const wrap = path.join(dir, 'py.sh');
    // Flip one tool_policy verdict inside the Python runner's canonical document only.
    fs.writeFileSync(
      wrap,
      `#!/bin/sh\n"${PYTHON}" "$@" | sed -e 's/\\\\"verdict\\\\":\\\\"deny\\\\"/\\\\"verdict\\\\":\\\\"allow\\\\"/'\n`,
      { mode: 0o755 },
    );
    const r = runParity({ INGUARD_PYTHON: wrap }, ['--max-diffs', '5']);
    assert.equal(r.status, 1, r.stderr.slice(-1500));
    assert.match(r.stderr, /DIFFS \(first/);
    assert.match(r.stderr, /\[tool_policy\] \S+: \.verdict ts="deny" py="allow"/);
    assert.match(r.stderr, /TS\/Python parity diff/);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('run-parity rejects an invalid INGUARD_PARITY_TIMEOUT_MS with exit 2', () => {
  for (const bad of ['0', '-5', 'abc', '1.5', '']) {
    const r = runParity({ INGUARD_PARITY_TIMEOUT_MS: bad });
    assert.equal(r.status, 2, `${JSON.stringify(bad)}: ${r.stderr}`);
    assert.match(r.stderr, /INGUARD_PARITY_TIMEOUT_MS must be a positive integer/);
  }
});

/** Runs parity with the Python runner's stdout piped through a sed script (POSIX only). */
function runWithPythonSed(t, sedExpr) {
  if (process.platform === 'win32') return t.skip('POSIX shell wrapper') ?? null;
  if (!requirePython(t)) return null;
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-parity-'));
  try {
    const wrap = path.join(dir, 'py.sh');
    fs.writeFileSync(wrap, `#!/bin/sh\n"${PYTHON}" "$@" | sed -e '${sedExpr}'\n`, { mode: 0o755 });
    return runParity({ INGUARD_PYTHON: wrap }, ['--max-diffs', '10']);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
}

test('run-parity fails when a runner silently does not evaluate an expected corpus vector', (t) => {
  const r = runWithPythonSed(t, 's/\\\\"check:missing_policy_null\\\\"/\\\\"check:renamed_by_plant\\\\"/');
  if (r === null) return;
  assert.equal(r.status, 1, r.stderr.slice(-1500));
  assert.match(r.stderr, /check:missing_policy_null: expected vector not evaluated by python/);
  assert.match(r.stderr, /check:renamed_by_plant: python produced an id that is not expected/);
});

test('run-parity fails when a runner self-declares a skip for a vector its runtimes field does not exclude', (t) => {
  const r = runWithPythonSed(t, 's/"skipped": {}/"skipped": {"span": [{"id": "single_unit_basic_ru", "reason": "planted"}]}/');
  if (r === null) return;
  assert.equal(r.status, 1, r.stderr.slice(-1500));
  assert.match(r.stderr, /single_unit_basic_ru: python skipped a vector that its "runtimes" field does not exclude/);
});

// ---------------------------------------------------------------------------------------------
// TC-UNIT-02 / R-14: every row of the ARCHITECTURE §2.1 Owner Asset Porting Map has adapted tests.
// Explicit table, no heuristics: each entry names the test files and literal needles that must
// occur at or after the first registered test in that file; optional corpus vector ids must exist.
// ---------------------------------------------------------------------------------------------
const TS = (f) => `ts/test/${f}`;
const PY = (f) => `python/tests/${f}`;

const PORTING_MAP = [
  {
    row: ['`normalize`', '`whip-insight/skills/default/call-analysis/lib/normalize.js:59-156@416f7b39`', 'offset map, NFKC, `foldWord`, `foldHyphenated`'],
    files: [
      [TS('normalize.test.mjs'), ['mapNormSpanToRaw', 'matchView', 'NFKC']],
      [PY('test_normalize.py'), ['map_norm_span_to_raw', 'match_view', 'NFKC']],
      [TS('span.test.mjs'), ['hyphen variants join']],
    ],
    corpus: ['corpus/normalize.json', ['nfkc_ligature_fi', 'interior_nfkc_end_boundaries', 'guarded_homoglyph_and_hyphen_boundaries']],
  },
  {
    row: ['`normalize`', '`agentic-development/.agent/skills/security-audit/scripts/audit/helpers.py:63-89@134f7ea6`', '`Cc`/`Cf`/`Zl`/`Zp` category strip'],
    files: [
      [TS('normalize.test.mjs'), ['corpus/normalize.json', 'Default_Ignorable']],
      [PY('test_normalize.py'), ['corpus/normalize.json', 'default_ignorable']],
    ],
    corpus: ['corpus/normalize.json', ['zl_zp_line_separators', 'cc_cf_tags_and_variation_selectors', 'default_ignorable_invisibles']],
  },
  {
    row: ['`rules` / `_redos`', '`whip-insight/skills/default/call-analysis/lib/redos.js:10-60@416f7b39`', '`\\b` ban, backreference ban, ReDoS child probe'],
    files: [
      [TS('canonical-redos.test.mjs'), ['checkRegexSafety', 'backreference']],
      [PY('test_canonical_redos.py'), ['check_regex_safety', 'backreference']],
      [TS('rules.test.mjs'), ['redos_probe_exceeded', 'lint_redos_probe_rules']],
      [PY('test_rules.py'), ['redos_probe_exceeded', 'lint_redos_probe_rules']],
    ],
    corpus: ['corpus/rules.json', ['static-bypass-poly-a']],
  },
  {
    row: ['`rules`', '`obsidian-llm-wiki/scripts/wiki_skills/_common.py:206-261@2c34fffa`', 'EN injection canary families'],
    files: [
      [TS('rules.test.mjs'), ['canary_positives_en']],
      [PY('test_rules.py'), ['canary_positives_en']],
    ],
  },
  {
    row: ['`rules` / `eval-kit`', '`obsidian-llm-wiki/tests/test_h6_injection_canary.py:47-116@2c34fffa`', 'positives, residuals, negatives CI pattern'],
    files: [
      [TS('rules.test.mjs'), ['canary_accepted_residuals_en', 'canary_negatives']],
      [PY('test_rules.py'), ['canary_accepted_residuals_en', 'canary_negatives']],
      [TS('eval-kit.test.mjs'), ['caughtPositives', 'cleanNegatives']],
      [PY('test_eval_kit.py'), ['caught_positives', 'clean_negatives']],
    ],
  },
  {
    row: ['`secrets`', '`agentic-development/.agent/skills/run-feedback/scripts/feedback_lib/body.py:47-105@134f7ea6`', '17 `CREDENTIAL_PATTERNS`, `_is_masked` guard'],
    files: [
      [TS('secrets.test.mjs'), ['redact_vectors', 'CUSTOM_MASK_TOKEN_']],
      [PY('test_secrets.py'), ['redact_vectors', 'CUSTOM_MASK_TOKEN_']],
    ],
    corpus: ['corpus/secrets.json', ['kind_sk']],
  },
  {
    row: ['`secrets`', '`whip-insight/env-test/skills-executor/llm-log.js:86-175@416f7b39`', '`secretsOf` encoding variants, `SHAPES`'],
    files: [
      [TS('secrets.test.mjs'), ['encodeVariants', 'variant_vectors']],
      [PY('test_secrets.py'), ['encode_variants', 'variant_vectors']],
    ],
  },
  {
    row: ['`span`', '`whip-insight/skills/default/call-analysis/lib/grounding.js:15-100@416f7b39`', 'folded-token run matching extended to `max_units`'],
    files: [
      [TS('span.test.mjs'), ['maxUnits', 'corpus/span.json']],
      [PY('test_span.py'), ['max_units', 'corpus/span.json']],
    ],
  },
  {
    row: ['`span` / `core`', '`whip-insight/skills/default/call-analysis/lib/protocol-check.js:149-217@416f7b39`', 'per-finding drop codes and retry feedback semantics'],
    files: [
      [TS('span.test.mjs'), ['no_quote', 'not_found', 'outside_window']],
      [PY('test_span.py'), ['no_quote', 'not_found', 'outside_window']],
      [TS('run-guard.test.mjs'), ['retry']],
      [PY('test_run_guard.py'), ['retry']],
    ],
  },
  {
    row: ['`core`', '`obsidian-llm-wiki/scripts/wiki_skills/wiki_verify_multi.py:69-74@2c34fffa`', 'code-driven severity ordering and `decide`'],
    files: [
      [TS('core-policy-audit.test.mjs'), ['severityOf', 'decide']],
      [PY('test_core_policy_audit.py'), ['severity_of', 'decide']],
    ],
  },
  {
    row: ['`fence`', '`whip-insight/skills/default/call-analysis/test/protocol-assets.test.js:239-341@416f7b39`', '`sha256` asset pin test pattern'],
    files: [
      [TS('fence.test.mjs'), ['verifyAssetPins', 'asset_pin_mismatch']],
      [PY('test_fence.py'), ['verify_asset_pins', 'asset_pin_mismatch']],
      [TS('assets.test.mjs'), ['sha256']],
      [PY('test_assets.py'), ['sha256']],
    ],
  },
  {
    row: ['`output`', '`obsidian-llm-wiki/scripts/wiki_skills/_common.py:73-102@2c34fffa`', '`sanitize_markdown_text` plain-prose escaper'],
    files: [
      [TS('output.test.mjs'), ['sanitizeMarkdownText', 'sanitize_vectors']],
      [PY('test_output.py'), ['sanitize_markdown_text', 'sanitize_vectors']],
    ],
    corpus: ['corpus/output.json', ['html_tags_and_entities']],
  },
];


/** Splits source into test bodies (from one `test(` / `def test_` start to the next), comments removed. */
function testBodies(text, isPython) {
  const lines = text.split('\n').filter((l) => {
    const t = l.trim();
    return isPython ? !t.startsWith('#') : !(t.startsWith('//') || t.startsWith('*') || t.startsWith('/*'));
  });
  const start = isPython ? /^\s*(?:async\s+)?def test_/ : /^\s*test\(/;
  const bodies = [];
  for (const line of lines) {
    if (start.test(line)) bodies.push([]);
    if (bodies.length > 0) bodies[bodies.length - 1].push(line);
  }
  return bodies.map((b) => b.join('\n'));
}

test('TC-UNIT-02 R-14: all 12 Owner Asset Porting Map capabilities have named test files with a referencing test body', () => {
  // The table must stay in lock-step with ARCHITECTURE.md §2.1: same 12 rows, same cell text, same order.
  const arch = fs.readFileSync(path.join(REPO_ROOT, 'docs/ARCHITECTURE.md'), 'utf8');
  const section = arch.slice(arch.indexOf('#### Owner Asset Porting Map (R-14)'));
  const dataRows = [];
  for (const line of section.split('\n').slice(1)) {
    if (line.startsWith('## ')) break;
    if (line.startsWith('|') && !line.startsWith('| ---') && !line.startsWith('| Target')) {
      dataRows.push(line.trim().replace(/^\|\s*/, '').replace(/\s*\|$/, '').split(' | ').map((c) => c.trim()));
    }
  }
  assert.equal(dataRows.length, 12, 'ARCHITECTURE Owner Asset Porting Map must list exactly 12 ported capabilities');
  assert.equal(PORTING_MAP.length, 12, 'the explicit mapping table must cover all 12 rows');
  assert.deepEqual(PORTING_MAP.map((m) => m.row), dataRows, 'mapping rows must equal the ARCHITECTURE table text');

  for (const entry of PORTING_MAP) {
    const label = entry.row[2];
    assert.ok(entry.files.some(([f]) => f.startsWith('ts/')) && entry.files.some(([f]) => f.startsWith('python/')), `${label}: a test file per runtime`);
    for (const [rel, needles] of entry.files) {
      const abs = path.join(REPO_ROOT, rel);
      assert.ok(fs.existsSync(abs), `${label}: missing test file ${rel}`);
      const bodies = testBodies(fs.readFileSync(abs, 'utf8'), rel.endsWith('.py'));
      assert.ok(bodies.length > 0, `${label}: ${rel} registers no test`);
      for (const needle of needles) {
        assert.ok(bodies.some((b) => b.includes(needle)), `${label}: no test body in ${rel} references ${JSON.stringify(needle)}`);
      }
    }
    if (entry.corpus) {
      const [corpusFile, ids] = entry.corpus;
      const raw = fs.readFileSync(path.join(REPO_ROOT, corpusFile), 'utf8');
      for (const id of ids) assert.ok(raw.includes(`"${id}"`), `${label}: corpus ${corpusFile} lacks vector ${id}`);
    }
  }
});

// ---------------------------------------------------------------------------------------------
// Task 002-20 (Q-8 residuals): nonce-leak detection, version floor, no process left behind.
// ---------------------------------------------------------------------------------------------
const PROBE_NONCE = 'ab'.repeat(16);

/** sed that appends a probe nonce to the action of the first audit row of the generated run_guard entry. */
const plantSed = (key, nonce) =>
  String.raw`s/\(${key}:[a-z_0-9]*\\":{\\"audit\\":\[{\\"action\\":\\"mark\)/\1${nonce}/`;

test('TC-UNIT-01 (AC-10.1): a probe nonce planted in the Python audit row of a generated:* entry fails the gate and names the leak', (t) => {
  for (const key of ['generated:clock_ms', 'generated:judge_rng_ab']) {
    const r = runWithPythonSed(t, plantSed(key, PROBE_NONCE));
    if (r === null) return;
    assert.equal(r.status, 1, r.stderr.slice(-1500));
    assert.match(r.stderr, new RegExp(`AC-1\\.6: python run_guard ${key}:\\S+ AuditRecord\\[\\] contains \\d+ raw-input/nonce window`), r.stderr.slice(-2500));
    // MINOR-1: the summary line must not claim "clean" after a leak
    assert.match(r.stderr, /windows: FAILED \(\d+ problem\(s\)\) \(plus 4 generated-entry pairs/, r.stderr.slice(-2500));
    assert.doesNotMatch(r.stderr, /windows: clean/);
  }
});

test('TC-UNIT-01 (AC-10.1): a later probe nonce (0xb5) is a needle too', (t) => {
  const r = runWithPythonSed(t, plantSed('generated:judge_rng_ab', 'b5'.repeat(16)));
  if (r === null) return;
  assert.equal(r.status, 1, r.stderr.slice(-1500));
  assert.match(r.stderr, /AC-1\.6: python run_guard generated:judge_rng_ab:\S+ AuditRecord\[\] contains/);
});

test('TC-UNIT-01 (AC-10.1): a probe nonce planted in the TS runner output of a generated:* entry fails the gate', (t) => {
  if (process.platform === 'win32') return t.skip('POSIX');
  if (!requirePython(t)) return;
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-parity-'));
  try {
    const pre = path.join(dir, 'plant.mjs');
    // Preloaded into every node child; acts only inside the TS parity runner.
    fs.writeFileSync(
      pre,
      `if (String(process.argv[1]).endsWith('parity-runner.mjs')) {
  const w = process.stdout.write.bind(process.stdout);
  const re = /(generated:judge_rng_ab:[a-z_0-9]*\\\\":\\{\\\\"audit\\\\":\\[\\{\\\\"action\\\\":\\\\"mark)/;
  process.stdout.write = (c, ...a) => w(typeof c === 'string' ? c.replace(re, '$1${PROBE_NONCE}') : c, ...a);
}\n`,
    );
    const r = runParity({ NODE_OPTIONS: `--import=${pre}` }, ['--max-diffs', '10']);
    assert.equal(r.status, 1, r.stderr.slice(-1500));
    assert.match(r.stderr, /AC-1\.6: ts run_guard generated:judge_rng_ab:\S+ AuditRecord\[\] contains/, r.stderr.slice(-2500));
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('TC-UNIT-03 (AC-10.3): checkRuntimeVersions', () => {
  assert.match(checkRuntimeVersions({ node: '20.11.0', python: '3.14' }), /Node >= 22 is required \(found "20\.11\.0"\)/);
  assert.match(checkRuntimeVersions({ node: '24.0.0', python: '3.11' }), /Python >= 3\.12 is required \(found "3\.11"\)/);
  assert.equal(checkRuntimeVersions({ node: '22.0.0', python: '3.12' }), null);
  assert.equal(checkRuntimeVersions({ node: '24.1.2', python: '3.14' }), null);
  assert.equal(checkRuntimeVersions({ node: '21.9.9', python: '3.12' }) !== null, true);
  assert.equal(checkRuntimeVersions({ node: '22.0.0', python: '3.9' }) !== null, true);
  assert.equal(checkRuntimeVersions({ node: '22.0.0', python: '2.7' }) !== null, true);
  assert.match(checkRuntimeVersions({ node: '19.0.0', python: '3.8' }), /Node.*; Python/);
  assert.match(checkRuntimeVersions({ node: '22.0.0', python: '' }), /Python/);
});

test('TC-UNIT-03 (AC-10.3): a Python interpreter that reports 3.11 makes run-parity exit 2 with the message, before any runner starts', (t) => {
  if (process.platform === 'win32') return t.skip('POSIX shell wrapper');
  if (!requirePython(t)) return;
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-parity-'));
  try {
    const wrap = path.join(dir, 'py.sh');
    const marker = path.join(dir, 'runner-started');
    fs.writeFileSync(
      wrap,
      `#!/bin/sh\ncase "$*" in *version_info*) echo 3.11;; *) : > "${marker}"; exec "${PYTHON}" "$@";; esac\n`,
      { mode: 0o755 },
    );
    const r = runParity({ INGUARD_PYTHON: wrap });
    assert.equal(r.status, 2, r.stderr.slice(-1500));
    assert.match(r.stderr, /run-parity: .*Python >= 3\.12 is required \(found "3\.11"\)/);
    assert.equal(fs.existsSync(marker), false, 'a runner started although the version check failed');
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

function pidGone(pid) {
  try {
    process.kill(pid, 0);
    return false;
  } catch (e) {
    return e.code === 'ESRCH';
  }
}

for (const ignoreTerm of [false, true]) {
  test(`TC-UNIT-04 (AC-10.5): a timed-out runner and its grandchild are gone${ignoreTerm ? ' (SIGTERM ignored)' : ''}`, (t) => {
    if (process.platform === 'win32') return t.skip('POSIX only (AD-10)');
    if (!requirePython(t)) return;
    const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-parity-'));
    const pidFile = path.join(dir, 'grandchild.pid');
    let pids = [];
    try {
      const wrap = path.join(dir, 'py.sh');
      // Real interpreter for the version probe; for the runner: a grandchild `sleep 300` (pid written to a
      // file), then the wrapper itself blocks on it.
      fs.writeFileSync(
        wrap,
        `#!/bin/sh\ncase "$*" in *version_info*) exec "${PYTHON}" "$@";; esac\n${ignoreTerm ? 'trap "" TERM\n' : ''}sleep 300 >/dev/null 2>&1 &\necho $! >> "${pidFile}"\nwait\n`,
        { mode: 0o755 },
      );
      const r = runParity({ INGUARD_PYTHON: wrap, INGUARD_PARITY_TIMEOUT_MS: '2000' });
      pids = readPids(pidFile);
      assert.ok(pids.length > 0, 'grandchild pid file missing');
      assert.equal(r.status, 1, r.stderr.slice(-1500));
      assert.match(r.stderr, /(?:ts|python) runner timed out after 2000 ms/);
      // SIGKILL is delivered before run-parity exits; allow the kernel a bounded number of polls to reap.
      for (const pid of pids) {
        let gone = pidGone(pid);
        for (let i = 0; i < 200 && !gone; i += 1) {
          spawnSync('sleep', ['0.05']);
          gone = pidGone(pid);
        }
        assert.equal(gone, true, `grandchild ${pid} survived the runner timeout`);
      }
    } finally {
      // the wrapper may run more than once (one pid line per call): kill every survivor, not only the last
      for (const pid of readPids(pidFile)) if (!pidGone(pid)) process.kill(pid, 'SIGKILL');
      fs.rmSync(dir, { recursive: true, force: true });
    }
  });
}

// ---------------------------------------------------------------------------------------------
// Task 002-20 review round: cleanup on normal exit, on signals, and for the version probe.
// ---------------------------------------------------------------------------------------------
/** Wrapper that forks `sleep 300` (pid appended to `pidFile`, one line per call) in the version probe or in the runner call, then execs the real interpreter. */
function forkingWrapper(dir, where, pidFile) {
  const wrap = path.join(dir, `py-${where}.sh`);
  const real = `exec "${PYTHON}" "$@"`;
  const forkLines = ['sleep 300 >/dev/null 2>&1 &', `echo $! >> "${pidFile}"`];
  const lines = ['#!/bin/sh', 'case "$*" in', '*version_info*)'];
  if (where === 'probe') lines.push(...forkLines);
  lines.push(`${real};;`, 'esac');
  if (where === 'runner') lines.push(...forkLines);
  lines.push(real, '');
  fs.writeFileSync(wrap, lines.join('\n'), { mode: 0o755 });
  return wrap;
}

/** Every pid the wrapper recorded (one per line; the wrapper may run several times per test). */
function readPids(file) {
  let text;
  try {
    text = fs.readFileSync(file, 'utf8');
  } catch {
    return [];
  }
  return text
    .split('\n')
    .filter((l) => l !== '')
    .map(Number)
    .filter((n) => Number.isInteger(n) && n > 1);
}

/** True when every recorded pid is gone (bounded poll). */
async function allGone(pids) {
  for (const pid of pids) if (!(await waitGone(pid))) return false;
  return true;
}

async function waitGone(pid) {
  for (let i = 0; i < 200 && !pidGone(pid); i += 1) await new Promise((r) => setTimeout(r, 50));
  return pidGone(pid);
}

function withTmp(fn) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-parity-'));
  const pidFile = path.join(dir, 'gc.pid');
  return (async () => {
    try {
      await fn(dir, pidFile);
    } finally {
      for (const pid of readPids(pidFile)) if (!pidGone(pid)) process.kill(pid, 'SIGKILL');
      fs.rmSync(dir, { recursive: true, force: true });
    }
  })();
}

test('cleanup (a): a grandchild forked by a runner that exits normally is gone after an exit-0 run', async (t) => {
  if (process.platform === 'win32') return t.skip('POSIX only (AD-10)');
  if (!requirePython(t)) return;
  await withTmp(async (dir, pidFile) => {
    const r = runParity({ INGUARD_PYTHON: forkingWrapper(dir, 'runner', pidFile) });
    assert.equal(r.status, 0, r.stderr.slice(-1500));
    const pids = readPids(pidFile);
    assert.ok(pids.length > 0, 'grandchild pid file missing');
    assert.equal(await allGone(pids), true, `a grandchild of ${pids.join(', ')} survived an exit-0 run`);
  });
});

test('cleanup (b): SIGTERM to run-parity exits 143 and kills the runner groups', async (t) => {
  if (process.platform === 'win32') return t.skip('POSIX only (AD-10)');
  if (!requirePython(t)) return;
  await withTmp(async (dir, pidFile) => {
    const child = spawn(process.execPath, [SCRIPT], {
      cwd: REPO_ROOT,
      env: { ...process.env, INGUARD_PYTHON: forkingWrapper(dir, 'runner', pidFile), INGUARD_PARITY_TIMEOUT_MS: String(CHILD_TIMEOUT_MS) },
      stdio: ['ignore', 'ignore', 'ignore'],
    });
    const exited = new Promise((resolve) => child.on('exit', (code, signal) => resolve({ code, signal })));
    try {
      for (let i = 0; i < 400 && readPids(pidFile).length === 0; i += 1) await new Promise((r) => setTimeout(r, 25));
      assert.ok(readPids(pidFile).length > 0, 'grandchild pid file never appeared');
      child.kill('SIGTERM');
      const res = await exited;
      assert.deepEqual(res, { code: 143, signal: null });
      const pids = readPids(pidFile);
      assert.equal(await allGone(pids), true, `a grandchild of ${pids.join(', ')} survived SIGTERM of run-parity`);
    } finally {
      if (child.exitCode === null && child.signalCode === null) child.kill('SIGKILL');
    }
  });
});

test('cleanup (c): a grandchild forked during the version probe is gone after the run', async (t) => {
  if (process.platform === 'win32') return t.skip('POSIX only (AD-10)');
  if (!requirePython(t)) return;
  await withTmp(async (dir, pidFile) => {
    const r = runParity({ INGUARD_PYTHON: forkingWrapper(dir, 'probe', pidFile) });
    assert.equal(r.status, 0, r.stderr.slice(-1500));
    const pids = readPids(pidFile);
    assert.ok(pids.length > 0, 'probe grandchild pid file missing');
    assert.equal(await allGone(pids), true, `a probe grandchild of ${pids.join(', ')} survived`);
  });
});
