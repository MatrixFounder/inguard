// Live loopback integration (Task 001-23): TS clients against `python -m inguard.sidecar`
// on the synthetic ONNX fixture with bearer auth and a small body cap.
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

import { httpDetector, sidecarTokenizer, windows } from 'inguard/detectors';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const PY_DIR = path.join(ROOT, 'python');
const TOKEN = 's3cret-token-value-0123456789abcdef';
const LIMIT = 65536;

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

function buildFixture(dir) {
  const code = [
    'import json, sys',
    'from pathlib import Path',
    'from synthetic.make_synthetic_onnx import build_synthetic_model_dir',
    'a = build_synthetic_model_dir(Path(sys.argv[1]))',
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

async function startSidecar(fx, extraEnv) {
  let lastError;
  for (let attempt = 0; attempt < 5; attempt += 1) {
    try {
      return await startSidecarOnce(fx, extraEnv);
    } catch (e) {
      lastError = e; // e.g. lost the free-port race: the child exited early; pick a new port
    }
  }
  throw lastError;
}

async function startSidecarOnce(fx, extraEnv) {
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
      ...extraEnv,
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
      child.kill('SIGTERM');
      const t = setTimeout(() => child.kill('SIGKILL'), 10000);
      await done;
      clearTimeout(t);
    }
    child.stderr.destroy();
  };
  try {
    const deadline = Date.now() + 60000;
    for (;;) {
      if (exited) throw new Error(`sidecar exited early: ${stderr}`);
      try {
        const r = await fetch(`${url}/healthz`, { signal: AbortSignal.timeout(2000) });
        if (r.status === 200 && !exited) break; // our child is alive and answering
      } catch {
        // not listening yet
      }
      if (Date.now() > deadline) throw new Error(`sidecar not ready: ${stderr}`);
      await new Promise((r) => setTimeout(r, 100));
    }
  } catch (e) {
    await stop();
    throw e;
  }
  return { url, stop };
}

/**
 * POST `total` bytes with `Transfer-Encoding: chunked` (no Content-Length).
 *
 * Uses a keep-alive agent: `agent: false` makes Node send `Connection: close`, and the server
 * then closes right after its early `413` while the body is still being written (`EPIPE`). The
 * product clients (undici / httpx) keep the connection alive, so this mirrors them.
 */
function chunkedPost(url, route, total, chunk = 4096) {
  const agent = new http.Agent({ keepAlive: true, maxSockets: 1 });
  return new Promise((resolve, reject) => {
    const req = http.request(
      url + route,
      {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${TOKEN}`,
          'Content-Type': 'application/json',
          'Transfer-Encoding': 'chunked',
        },
        agent,
      },
      (res) => {
        const parts = [];
        res.on('data', (c) => parts.push(c));
        res.on('end', () => resolve({ status: res.statusCode, body: Buffer.concat(parts).toString() }));
      },
    );
    req.setTimeout(30000, () => req.destroy(new Error('chunkedPost timeout')));
    req.on('error', reject);
    let sent = 0;
    const pump = () => {
      while (sent < total) {
        const n = Math.min(chunk, total - sent);
        sent += n;
        if (!req.write(Buffer.alloc(n, 0x61))) {
          req.once('drain', pump);
          return;
        }
      }
      req.end();
    };
    pump();
  }).finally(() => agent.destroy());
}

function giantDoc() {
  return { channel: 'transcript', units: [{ i: 0, text: 'hello world '.repeat(1250) }] };
}

test('sidecar live integration: auth, 413, and split-unit round-trip', { skip: SKIP, timeout: 120_000 }, async () => {
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), 'inguard-sidecar-'));
  let sidecar;
  try {
    const fx = buildFixture(tmp);
    sidecar = await startSidecar(fx, {
      INGUARD_AUTH_TOKEN: TOKEN,
      INGUARD_MAX_BODY_BYTES: String(LIMIT),
    });
    const { url } = sidecar;
    const good = { url, timeoutMs: 30000, authToken: TOKEN };

    await t_match(url, good);
    await t_unauthorized(url);
    await t_413(url, good);
    await t_http_matrix(url);
    await t_multi_mib_413(url, good);
  } finally {
    if (sidecar) await sidecar.stop();
    fs.rmSync(tmp, { recursive: true, force: true });
  }
});

async function t_match(url, good) {
  // TC-E2E-01: matching token, 2,500-token unit -> every window accepted with 200.
  const tok = sidecarTokenizer(good);
  const ws = await windows(giantDoc(), { tokenizer: tok, maxTokens: 1024, overlapTokens: 8 });
  assert.ok(ws.length >= 3, `expected >= 3 windows, got ${ws.length}`);
  assert.ok(ws.every((w) => w.token_count <= 1024));
  const det = httpDetector({ ...good, model: 'synthetic', maxBatch: 2 });
  const res = await det.run(ws);
  assert.deepEqual(res.errors, []);
  assert.equal(res.windowMeta.length, ws.length);
  assert.match(res.modelSha256, /^[0-9a-f]{64}$/);
}

async function t_unauthorized(url) {
  const probe = [{ id: 'x', text: 'hello', idx: 0, unit_from: 0, unit_to: 0, token_count: 3 }];
  for (const authToken of ['wrong', undefined]) {
    const opts = { url, timeoutMs: 30000, ...(authToken ? { authToken } : {}) };
    await assert.rejects(
      () => sidecarTokenizer(opts).countTokensBatch(['hello world']),
      (e) => e.name === 'TokenizerError' && e.code === 'sidecar_401',
    );
    const res = await httpDetector({ ...opts, model: 'synthetic' }).run(probe);
    assert.deepEqual(
      res.errors.map((e) => e.code),
      ['sidecar_401'],
    );
  }
}

async function t_413(url, good) {
  const huge = 'hello '.repeat(LIMIT / 4);
  await assert.rejects(
    () => sidecarTokenizer(good).countTokensBatch([huge]),
    (e) => e.name === 'TokenizerError' && e.code === 'sidecar_413',
  );
  const w = [{ idx: 0, unit_from: 0, unit_to: 0, token_count: 1, text: huge }];
  const res = await httpDetector({ ...good, model: 'synthetic' }).run(w);
  assert.deepEqual(
    res.errors.map((e) => e.code),
    ['sidecar_413'],
  );
  for (const route of ['/v1/tokenize', '/v1/score']) {
    const fixed = await fetch(url + route, {
      method: 'POST',
      headers: { Authorization: `Bearer ${TOKEN}`, 'Content-Type': 'application/json' },
      body: Buffer.alloc(LIMIT + 1, 0x61),
      signal: AbortSignal.timeout(30000),
    });
    assert.equal(fixed.status, 413, `fixed ${route}`);
    assert.deepEqual(await fixed.json(), { error: 'payload_too_large' });
    const chunked = await chunkedPost(url, route, LIMIT + 1);
    assert.equal(chunked.status, 413, `chunked ${route}`);
    assert.deepEqual(JSON.parse(chunked.body), { error: 'payload_too_large' });
  }
}

async function t_http_matrix(url) {
  const auth = { Authorization: `Bearer ${TOKEN}`, 'Content-Type': 'application/json' };
  assert.equal(
    (await fetch(`${url}/healthz`, { signal: AbortSignal.timeout(30000) })).status,
    200,
  );
  const bodies = {
    '/v1/tokenize': { texts: ['hello world'] },
    '/v1/score': { windows: ['hello world'] },
  };
  for (const [route, body] of Object.entries(bodies)) {
    const post = (headers) =>
      fetch(url + route, {
        method: 'POST',
        headers,
        body: JSON.stringify(body),
        signal: AbortSignal.timeout(30000),
      });
    assert.equal((await post(auth)).status, 200, `valid ${route}`);
    assert.equal((await post({ 'Content-Type': 'application/json' })).status, 401);
    assert.equal(
      (await post({ ...auth, Authorization: `Basic ${TOKEN}` })).status,
      401,
    );
    const r = await post({ ...auth, Authorization: 'Bearer nope' });
    assert.equal(r.status, 401);
    assert.deepEqual(await r.json(), { error: 'unauthorized' });
  }
}

async function t_multi_mib_413(url, good) {
  // Bodies several MiB over the cap must still produce a readable 413 (no connection reset).
  const huge = 'hello '.repeat((5 * 1024 * 1024) / 6);
  for (let i = 0; i < 3; i += 1) {
    await assert.rejects(
      () => sidecarTokenizer(good).countTokensBatch([huge]),
      (e) => e.name === 'TokenizerError' && e.code === 'sidecar_413',
    );
    const w = [{ idx: 0, unit_from: 0, unit_to: 0, token_count: 1, text: huge }];
    const res = await httpDetector({ ...good, model: 'synthetic' }).run(w);
    assert.deepEqual(
      res.errors.map((e) => e.code),
      ['sidecar_413'],
    );
  }
  for (const route of ['/v1/tokenize', '/v1/score']) {
    const chunked = await chunkedPost(url, route, 5 * 1024 * 1024, 65536);
    assert.equal(chunked.status, 413, `chunked ${route}`);
  }
}
