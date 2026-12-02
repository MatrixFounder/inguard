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

/**
 * Readiness rule (AC-11.11): `/healthz` counts only with status 200 AND a JSON object body of at
 * most 4096 bytes whose `model_sha256` equals the fixture model digest exactly, so a foreign
 * server that took the port is never mistaken for our sidecar. `failEarly()` returns an error
 * text when the child is already gone; `ownLine()` (optional) must be true before an answer
 * counts: our child's own log holds `Uvicorn running on <url>` (a second sidecar on the same
 * deterministic fixture answers with the right digest too). Each attempt is bounded in total by
 * `AbortSignal.timeout`; the wait rejects after `timeoutMs` (a hang guard, not a latency budget).
 */
async function waitReady(url, modelSha, { timeoutMs, failEarly = () => null, ownLine = () => true }) {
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
          if (
            body !== null &&
            typeof body === 'object' &&
            !Array.isArray(body) &&
            body.model_sha256 === modelSha &&
            !failEarly()
          ) {
            return;
          }
        }
      } catch {
        // not listening yet, or not our JSON
      }
    }
    if (Date.now() > deadline) throw new Error(`sidecar not ready at ${url}`);
    await new Promise((r) => setTimeout(r, 100));
  }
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

// `test` is test-internal: a fixed `port`, a stand-in `command`/`args` child and a shorter
// `timeoutMs`, used to pin that the twin defence is wired into this harness.
async function startSidecarOnce(fx, extraEnv, test = {}) {
  const port = test.port ?? (await freePort());
  const child = spawn(test.command ?? PYTHON, test.args ?? ['-m', 'inguard.sidecar', '--port', String(port)], {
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
    await waitReady(url, fx.msha, {
      timeoutMs: test.timeoutMs ?? 60000,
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

function foreignServer(handler) {
  const srv = http.createServer(handler);
  return new Promise((r) => srv.listen(0, '127.0.0.1', () => r(srv))).then(() => ({
    url: `http://127.0.0.1:${srv.address().port}`,
    close: async () => {
      srv.closeAllConnections();
      await new Promise((r) => srv.close(r));
    },
  }));
}

test('TC-UNIT-04 (AC-11.11): a foreign server answering on /healthz is not ready', { timeout: 120_000 }, async () => {
  const good = 'a'.repeat(64);
  const flipped = `${'a'.repeat(63)}b`;
  const cases = [
    ['empty object', 200, '{}'],
    ['wrong digest', 200, JSON.stringify({ model_sha256: 'b'.repeat(64) })],
    ['not json', 200, 'not json'],
    ['array', 200, '[]'],
    ['null', 200, 'null'],
    ['503 with the right digest', 503, JSON.stringify({ model_sha256: good })],
    ['last hex char changed', 200, JSON.stringify({ model_sha256: flipped })],
    ['uppercase digest', 200, JSON.stringify({ model_sha256: good.toUpperCase() })],
    ['8-char prefix only', 200, JSON.stringify({ model_sha256: good.slice(0, 8) })],
    ['oversized body', 200, JSON.stringify({ model_sha256: good, pad: 'x'.repeat(8192) })],
  ];
  for (const [name, status, body] of cases) {
    const f = await foreignServer((req, res) => {
      res.writeHead(status, { 'Content-Type': 'application/json' });
      res.end(body);
    });
    try {
      await assert.rejects(() => waitReady(f.url, good, { timeoutMs: 600 }), /not ready/, name);
    } finally {
      await f.close();
    }
  }
  // the right answer is accepted
  const ours = await foreignServer((req, res) => {
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ status: 'ok', model_sha256: good }));
  });
  try {
    await waitReady(ours.url, good, { timeoutMs: 30_000 });
  } finally {
    await ours.close();
  }
});

test('waitReady rejects a missing or malformed expected digest', async () => {
  for (const bad of [undefined, null, '', 'ab', 'A'.repeat(64), 'g'.repeat(64)]) {
    await assert.rejects(() => waitReady('http://127.0.0.1:1', bad, { timeoutMs: 100 }), TypeError);
  }
});

test('waitReady is bounded against a server that drips its body', { timeout: 60_000 }, async () => {
  const good = 'a'.repeat(64);
  const f = await foreignServer((req, res) => {
    res.writeHead(200, { 'Content-Type': 'application/json' });
    const body = JSON.stringify({ model_sha256: good, pad: 'x'.repeat(400) });
    let i = 0;
    const t = setInterval(() => {
      if (i >= body.length || res.destroyed) {
        clearInterval(t);
        res.end();
      } else res.write(body[i++]);
    }, 300);
    res.on('close', () => clearInterval(t));
  });
  try {
    await assert.rejects(() => waitReady(f.url, good, { timeoutMs: 1000 }), /not ready/);
  } finally {
    await f.close();
  }
});

test('waitReady needs our own child log line, a twin with the right digest is not enough', { timeout: 60_000 }, async () => {
  const good = 'a'.repeat(64);
  const twin = await foreignServer((req, res) => {
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ status: 'ok', model_sha256: good }));
  });
  try {
    let log = 'INFO: Waiting for application startup.\n';
    const ownLine = () => log.includes(`Uvicorn running on ${twin.url}`);
    await assert.rejects(() => waitReady(twin.url, good, { timeoutMs: 600, ownLine }), /not ready/);
    log = 'INFO: Uvicorn running on http://127.0.0.1:1 (Press CTRL+C to quit)\n';
    await assert.rejects(() => waitReady(twin.url, good, { timeoutMs: 600, ownLine }), /not ready/);
    log = `INFO: Uvicorn running on ${twin.url} (Press CTRL+C to quit)\n`;
    await waitReady(twin.url, good, { timeoutMs: 30_000, ownLine });
  } finally {
    await twin.close();
  }
});

test('startSidecarOnce does not accept a twin on its port: our child never logged the listen line', { timeout: 60_000 }, async () => {
  // A twin answers the right digest on the port; the stand-in child is alive but never binds.
  const msha = 'c'.repeat(64);
  const twin = await foreignServer((req, res) => {
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ status: 'ok', model_sha256: msha }));
  });
  try {
    const port = Number(new URL(twin.url).port);
    const standIn = { port, command: process.execPath, args: ['-e', 'setTimeout(()=>{},2000)'], timeoutMs: 5000 };
    let started;
    try {
      started = await startSidecarOnce({ dir: '.', file: 'x', msha, tsha: 'd'.repeat(64) }, {}, standIn);
    } catch (e) {
      assert.match(e.message, /sidecar (exited early|not ready)/);
      return;
    }
    await started.stop();
    assert.fail('the twin was accepted as our sidecar');
  } finally {
    await twin.close();
  }
});

for (const phase of ['headers', 'body']) {
  test(`waitReady is bounded against a server that drips its ${phase} (raw socket)`, { timeout: 60_000 }, async () => {
    const good = 'a'.repeat(64);
    const body = JSON.stringify({ model_sha256: good, pad: 'x'.repeat(200) });
    const head = `HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: ${body.length}\r\nX-Pad: ${'x'.repeat(200)}\r\n\r\n`;
    const timers = new Set();
    const srv = net.createServer((sock) => {
      sock.on('error', () => {});
      sock.once('data', () => {
        // one byte per 300 ms of the head (then the body at once), or of the body (head at once)
        const dripped = phase === 'headers' ? head : body;
        if (phase === 'body') sock.write(head);
        let i = 0;
        const t = setInterval(() => {
          if (sock.destroyed || i >= dripped.length) {
            clearInterval(t);
            if (!sock.destroyed) sock.end(phase === 'headers' ? body : undefined);
            return;
          }
          sock.write(dripped[i]);
          i += 1;
        }, 300);
        timers.add(t);
        sock.on('close', () => clearInterval(t));
      });
    });
    await new Promise((r) => srv.listen(0, '127.0.0.1', r));
    try {
      const url = `http://127.0.0.1:${srv.address().port}`;
      await assert.rejects(() => waitReady(url, good, { timeoutMs: 1000 }), /not ready/);
    } finally {
      for (const t of timers) clearInterval(t);
      srv.closeAllConnections?.();
      await new Promise((r) => srv.close(r));
    }
  });
}
