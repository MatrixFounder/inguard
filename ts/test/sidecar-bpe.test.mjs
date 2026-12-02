// Live sidecar on a byte-level BPE fixture, TS clients (Task 002-22, R-10, AC-10.10, AC-10.12).
//
// A byte-level BPE tokenizer turns every non-ASCII code point into several byte tokens that share
// one `[cp, cp + 1]` offset pair; one merge (`¢` + `å`) makes a token whose pair spans 漢字 and overlaps
// its neighbours partially. `windows` and `sidecarTokenizer` must merge those tokens into
// atoms, so a cut never falls inside a code point's tokens. The fixture is
// `build_synthetic_model_dir(root, "bpe")`. CI (gate 5) builds it once and exports
// INGUARD_BPE_MODEL_DIR, INGUARD_BPE_MODEL_SHA256 and INGUARD_BPE_TOKENIZER_SHA256; with all three
// set the tests use that directory, with none set they build their own into a temp directory. A
// partial set is a configuration error, not a silent fallback.
//
// Python twin: python/tests/test_sidecar_bpe.py. Both read the text, the budgets and the expected
// chunk bounds from python/tests/synthetic/bpe_windows.json (one shared expected vector).
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

import { sidecarTokenizer, windows } from 'inguard/detectors';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const PY_DIR = path.join(ROOT, 'python');
const VECTOR = JSON.parse(fs.readFileSync(path.join(PY_DIR, 'tests', 'synthetic', 'bpe_windows.json'), 'utf8'));
const ENV_NAMES = ['INGUARD_BPE_MODEL_DIR', 'INGUARD_BPE_MODEL_SHA256', 'INGUARD_BPE_TOKENIZER_SHA256'];
const MODEL_REL_PATH = 'onnx/model_quantized.onnx';
const SAMPLE = 'ok 😀 ё 漢字 done';

function resolvePython() {
  const candidates = [
    process.env.INGUARD_PYTHON,
    path.join(ROOT, '.venv', 'bin', 'python'),
    path.join(ROOT, '.venv', 'Scripts', 'python.exe'),
  ].filter(Boolean);
  return candidates.find((p) => fs.existsSync(p));
}

const PYTHON = resolvePython();
if (!PYTHON && process.env.CI) {
  throw new Error('CI is set but no project venv python (.venv/bin/python or INGUARD_PYTHON) exists');
}
const SKIP = PYTHON ? false : 'no project venv python (.venv/bin/python or INGUARD_PYTHON); sidecar not runnable';

function freePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.once('error', reject);
    srv.listen(0, '127.0.0.1', () => {
      const { port } = srv.address();
      srv.close(() => resolve(port));
    });
  });
}

function buildBpeFixture(dir) {
  const code = [
    'import json, sys',
    'from pathlib import Path',
    'from synthetic.make_synthetic_onnx import build_synthetic_model_dir',
    'a = build_synthetic_model_dir(Path(sys.argv[1]), "bpe")',
    'print(json.dumps({"dir": str(a.model_dir), "file": a.model_rel_path,',
    ' "msha": a.model_sha256, "tsha": a.tokenizer_sha256}))',
  ].join('\n');
  const r = spawnSync(PYTHON, ['-c', code, dir], {
    cwd: path.join(PY_DIR, 'tests'),
    env: { ...process.env, PYTHONPATH: PY_DIR },
    encoding: 'utf8',
    timeout: 60000,
  });
  assert.equal(r.status, 0, `fixture build failed: ${r.stderr}`);
  return JSON.parse(r.stdout.trim().split('\n').pop());
}

/** `{ fx, source }`: the CI fixture when all three variables are set, else a fresh build into `work`. */
function resolveBpeFixture(environ, work) {
  const present = ENV_NAMES.filter((n) => environ[n]);
  if (present.length === 0) return { fx: buildBpeFixture(work), source: 'built' };
  if (present.length !== ENV_NAMES.length) {
    throw new Error(`BPE fixture override is partial, missing ${ENV_NAMES.filter((n) => !present.includes(n))}`);
  }
  return {
    fx: { dir: environ[ENV_NAMES[0]], file: MODEL_REL_PATH, msha: environ[ENV_NAMES[1]], tsha: environ[ENV_NAMES[2]] },
    source: 'env',
  };
}

/**
 * Readiness: `/healthz` counts only with status 200 AND a JSON object body of at most 4096 bytes
 * whose `model_sha256` equals the fixture model digest exactly, AND our own child's log holds
 * `Uvicorn running on <url>` (a second sidecar on the same deterministic fixture answers with the
 * right digest too). Each attempt is bounded by `AbortSignal.timeout`.
 */
async function waitReady(url, modelSha, { timeoutMs, failEarly, ownLine }) {
  if (typeof modelSha !== 'string' || !/^[0-9a-f]{64}$/.test(modelSha)) {
    throw new TypeError('expected model digest must be 64 lowercase hex characters');
  }
  const deadline = Date.now() + timeoutMs;
  for (;;) {
    const early = failEarly();
    if (early) throw new Error(early);
    if (ownLine()) {
      try {
        const r = await fetch(`${url}/healthz`, { signal: AbortSignal.timeout(2000) });
        if (r.status === 200) {
          const text = await r.text();
          const body = text.length <= 4096 ? JSON.parse(text) : null;
          if (body !== null && typeof body === 'object' && !Array.isArray(body) && body.model_sha256 === modelSha && !failEarly()) return;
        }
      } catch {
        // not listening yet, or not our JSON
      }
    }
    if (Date.now() > deadline) throw new Error(`sidecar not ready at ${url}`);
    await new Promise((r) => setTimeout(r, 100));
  }
}

async function startSidecar(fx) {
  let lastError;
  for (let attempt = 0; attempt < 5; attempt += 1) {
    try {
      return await startSidecarOnce(fx);
    } catch (e) {
      lastError = e;
      // Only an early exit (e.g. a lost free-port race) is retried; a live child that never became ready,
      // or a malformed digest, fails at once with its stderr.
      if (!String(e?.message).startsWith('sidecar exited early')) throw e;
    }
  }
  throw lastError;
}

async function startSidecarOnce(fx) {
  const port = await freePort();
  const child = spawn(PYTHON, ['-m', 'inguard.sidecar', '--port', String(port)], {
    cwd: ROOT,
    env: {
      ...process.env,
      INGUARD_MODEL_DIR: fx.dir,
      INGUARD_MODEL_FILE: fx.file,
      INGUARD_MODEL_SHA256: fx.msha,
      INGUARD_TOKENIZER_SHA256: fx.tsha,
      PYTHONPATH: PY_DIR,
    },
    stdio: ['ignore', 'ignore', 'pipe'],
  });
  let stderr = '';
  child.stderr.on('data', (d) => {
    stderr += d.toString();
    if (stderr.length > 20000) stderr = stderr.slice(-20000);
  });
  let exited = false;
  child.once('exit', () => {
    exited = true;
  });
  const url = `http://127.0.0.1:${port}`;
  const stop = async () => {
    if (!exited) {
      const done = new Promise((r) => child.once('exit', r));
      child.kill('SIGTERM'); // our own child, by its handle
      const t = setTimeout(() => child.kill('SIGKILL'), 10000);
      await done;
      clearTimeout(t);
    }
    child.stderr.destroy();
  };
  try {
    await waitReady(url, fx.msha, {
      timeoutMs: 60000,
      failEarly: () => (exited ? `sidecar exited early: ${stderr}` : null),
      ownLine: () => stderr.includes(`Uvicorn running on ${url}`),
    });
  } catch (e) {
    await stop();
    e.message = `${e.message}\nsidecar stderr:\n${stderr}`;
    throw e;
  }
  return { url, stop };
}

async function tokenizeOffsets(url, text) {
  const r = await fetch(`${url}/v1/tokenize`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ texts: [text], return_offsets: true }),
    signal: AbortSignal.timeout(30000),
  });
  assert.equal(r.status, 200);
  return (await r.json()).offsets[0];
}

const cps = (s) => [...s];
const cpSlice = (s, a, b) => cps(s).slice(a, b).join('');
const tokensWithin = (pairs, lo, hi) => pairs.filter(([a, b]) => a >= lo && b <= hi).length;

/** Structural rules of TC-E2E-02, judged from the full-text offsets (not from the client). */
function chunkProblems(text, bounds, pairs, maxTokens, overlap) {
  const n = cps(text).length;
  const out = [];
  if (bounds.length < 3) out.push(`fewer than 3 chunks: ${bounds.length}`);
  if (bounds.length === 0 || bounds[0][0] !== 0 || bounds[bounds.length - 1][1] !== n) out.push('chunks do not cover the text from 0 to the end');
  bounds.forEach(([a, b], k) => {
    if (!(Number.isInteger(a) && Number.isInteger(b) && a >= 0 && a < b && b <= n)) out.push(`chunk ${k} bounds ${[a, b]} not a code-point range of the text`);
    if (tokensWithin(pairs, a, b) > maxTokens) out.push(`chunk ${k} holds more than ${maxTokens} tokens`);
    for (const cut of [a, b]) {
      if (pairs.some(([f, t]) => f < cut && cut < t)) out.push(`chunk ${k} cut ${cut} falls inside a token span`);
    }
    if (k > 0) {
      const [pa, pb] = bounds[k - 1];
      if (!(pa < a && a <= pb && pb < b)) out.push(`chunk ${k} does not advance without a gap or a repeat: ${[a, b]}`);
      else if (tokensWithin(pairs, a, pb) > overlap) out.push(`chunk ${k} duplicates more than ${overlap} tokens`);
    }
  });
  return out;
}

async function chunkBounds(url, text) {
  const tok = sidecarTokenizer({ url, timeoutMs: 30000 });
  const ws = await windows(
    { channel: 'transcript', units: [{ i: 0, text }] },
    { tokenizer: tok, maxTokens: VECTOR.maxTokens, overlapTokens: VECTOR.overlapTokens },
  );
  return ws.map((w) => {
    assert.equal(w.unit_from, 0);
    assert.equal(w.unit_to, 0);
    assert.ok(Number.isInteger(w.sub_char_from) && Number.isInteger(w.sub_char_to));
    assert.ok(w.text.isWellFormed(), 'a window text holds a lone surrogate: the cut split a surrogate pair');
    assert.equal(w.text, cpSlice(text, w.sub_char_from, w.sub_char_to));
    assert.ok(w.token_count <= VECTOR.maxTokens);
    return [w.sub_char_from, w.sub_char_to];
  });
}

// ---------------------------------------------------------------------------- env override and fallback

test('env override and self-built fallback resolve as documented', { skip: SKIP, timeout: 120_000 }, () => {
  const work = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-bpe-res-'));
  try {
    const built = buildBpeFixture(path.join(work, 'ci'));
    const env = { [ENV_NAMES[0]]: built.dir, [ENV_NAMES[1]]: built.msha, [ENV_NAMES[2]]: built.tsha };
    const o = resolveBpeFixture(env, path.join(work, 'unused'));
    assert.equal(o.source, 'env');
    assert.equal(o.fx.dir, built.dir);
    assert.ok(!fs.existsSync(path.join(work, 'unused')), 'the override builds nothing');
    const f = resolveBpeFixture({}, path.join(work, 'own'));
    assert.equal(f.source, 'built');
    assert.ok(f.fx.dir.startsWith(path.join(work, 'own')));
    for (const name of ENV_NAMES) {
      const partial = { ...env };
      delete partial[name];
      assert.throws(() => resolveBpeFixture(partial, path.join(work, 'x')), /partial/);
    }
  } finally {
    fs.rmSync(work, { recursive: true, force: true });
  }
});

for (const source of ['env', 'built']) {
  test(`both fixture paths start a ready sidecar: ${source}`, { skip: SKIP, timeout: 120_000 }, async () => {
    const work = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-bpe-path-'));
    let sidecar;
    try {
      let environ = {};
      if (source === 'env') {
        const pre = buildBpeFixture(path.join(work, 'ci'));
        environ = { [ENV_NAMES[0]]: pre.dir, [ENV_NAMES[1]]: pre.msha, [ENV_NAMES[2]]: pre.tsha };
      }
      const { fx, source: got } = resolveBpeFixture(environ, path.join(work, 'own'));
      assert.equal(got, source);
      sidecar = await startSidecar(fx);
      const health = await (await fetch(`${sidecar.url}/healthz`, { signal: AbortSignal.timeout(10000) })).json();
      assert.equal(health.model_sha256, fx.msha);
      assert.deepEqual((await tokenizeOffsets(sidecar.url, 'ok'))[0], [0, 2]);
    } finally {
      if (sidecar) await sidecar.stop();
      fs.rmSync(work, { recursive: true, force: true });
    }
  });
}

// ---------------------------------------------------------------------------- live tests (CI fixture or own build)

test('live BPE sidecar: tokenize offsets and windows on multi-byte text', { skip: SKIP, timeout: 180_000 }, async (t) => {
  const work = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-bpe-live-'));
  let sidecar;
  try {
    const { fx } = resolveBpeFixture(process.env, work);
    sidecar = await startSidecar(fx);
    const { url } = sidecar;

    await t.test('TC-E2E-01 (AC-10.10): offsets are code-point pairs; none splits the emoji', async () => {
      const pairs = await tokenizeOffsets(url, SAMPLE);
      const n = cps(SAMPLE).length;
      assert.equal(n, 14);
      assert.ok(Buffer.byteLength(SAMPLE) > n && SAMPLE.length > n, 'bytes and UTF-16 units both exceed code points');
      assert.ok(pairs.length > 0 && pairs.every(([a, b]) => Number.isInteger(a) && Number.isInteger(b) && a >= 0 && a <= b && b <= n));
      const emoji = cps(SAMPLE).indexOf('😀');
      for (const [a, b] of pairs) assert.ok(!(a < emoji && emoji < b) && !(a < emoji + 1 && emoji + 1 < b), 'a pair splits the emoji');
      const onEmoji = pairs.filter(([a, b]) => a <= emoji && emoji < b);
      assert.deepEqual(onEmoji, Array(4).fill([emoji, emoji + 1])); // 4 UTF-8 bytes, one shared pair
      const i = cps(SAMPLE).indexOf('ё'); // byte tokens of one code point share a pair
      assert.deepEqual(pairs.filter(([a, b]) => a <= i && i < b), Array(2).fill([i, i + 1]));
      const h = cps(SAMPLE).indexOf('漢'); // partial overlap: the ('¢', 'å') token spans the last byte of 漢 and the first of 字
      assert.deepEqual(pairs.filter(([a, b]) => h <= a && b <= h + 2 && a < b), [[h, h + 1], [h, h + 1], [h, h + 2], [h + 1, h + 2], [h + 1, h + 2]]);
    });

    await t.test('TC-E2E-02 (AC-10.10): windows cut on code points, tile with overlap only, match the shared vector', async () => {
      const bounds = await chunkBounds(url, VECTOR.text);
      const pairs = await tokenizeOffsets(url, VECTOR.text);
      assert.deepEqual(chunkProblems(VECTOR.text, bounds, pairs, VECTOR.maxTokens, VECTOR.overlapTokens), []);
      assert.deepEqual(bounds, VECTOR.bounds);
    });
  } finally {
    if (sidecar) await sidecar.stop();
    fs.rmSync(work, { recursive: true, force: true });
  }
});
