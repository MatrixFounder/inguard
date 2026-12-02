/**
 * Tests for eval/deny-proxy.mjs (Task 001-25, AC-6.3): every proxied request is refused with 403
 * (malformed traffic with 400), the attempted host is logged, and the process exits with an exact
 * code on stop: 0 clean, 1 external, 2 promptfoo, 64 usage.
 */
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

const proxyPath = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  '..',
  '..',
  'eval',
  'deny-proxy.mjs',
);
const HARD_TIMEOUT_MS = 15_000;
const T = { timeout: 30_000 };

function startProxy(extraArgs = []) {
  const child = spawn(process.execPath, [proxyPath, '--port', '0', ...extraArgs], {
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  let buf = '';
  const events = [];
  const exited = new Promise((resolve) => child.on('close', (code, signal) => resolve({ code, signal })));
  const killer = setTimeout(() => child.kill('SIGKILL'), HARD_TIMEOUT_MS);
  killer.unref();
  const ready = new Promise((resolve, reject) => {
    const t = setTimeout(() => reject(new Error('proxy did not report its port')), HARD_TIMEOUT_MS);
    t.unref();
    child.stdout.on('data', (chunk) => {
      buf += chunk;
      let idx;
      while ((idx = buf.indexOf('\n')) >= 0) {
        const line = buf.slice(0, idx);
        buf = buf.slice(idx + 1);
        try {
          const parsed = JSON.parse(line);
          events.push(parsed);
          if (parsed.event === 'listening') {
            clearTimeout(t);
            resolve(parsed);
          }
        } catch {
          /* non-JSON line ignored */
        }
      }
    });
    child.on('error', reject);
  });
  return {
    child,
    ready,
    events,
    exited: exited.then((r) => {
      clearTimeout(killer);
      return r;
    }),
  };
}

function viaProxy(port, options) {
  return new Promise((resolve, reject) => {
    const req = http.request({ host: '127.0.0.1', port, timeout: 5000, ...options });
    req.on('response', (res) => {
      res.resume();
      res.on('end', () => resolve(res.statusCode));
    });
    req.on('connect', (res, socket) => {
      socket.destroy();
      resolve(res.statusCode);
    });
    req.on('timeout', () => req.destroy(new Error('request timed out')));
    req.on('error', reject);
    req.end();
  });
}

/** Send raw bytes; resolve with the response status line (or '' if closed without one). */
function rawBytes(port, bytes) {
  return new Promise((resolve, reject) => {
    const s = net.connect({ host: '127.0.0.1', port });
    let got = '';
    const t = setTimeout(() => {
      s.destroy();
      reject(new Error('raw request timed out'));
    }, 5000);
    s.on('connect', () => s.write(bytes));
    s.on('data', (d) => {
      got += d.toString('latin1');
    });
    s.on('error', () => {});
    s.on('close', () => {
      clearTimeout(t);
      resolve(got.split('\r\n')[0]);
    });
  });
}

const deniedOf = (events) => events.filter((e) => e.event === 'denied');

async function stopAndExit(proxy, signal = 'SIGTERM') {
  proxy.child.kill(signal);
  return proxy.exited;
}

test('clean run with zero requests exits 0 and listens on 127.0.0.1', T, async () => {
  const proxy = startProxy();
  const listening = await proxy.ready;
  assert.equal(listening.address, '127.0.0.1');
  assert.ok(listening.port > 0);
  const { code, signal } = await stopAndExit(proxy);
  assert.equal(signal, null);
  assert.equal(code, 0);
});

test('promptfoo HTTP and CONNECT attempts: 403, logged without query/body, exit 2', T, async () => {
  const proxy = startProxy();
  const { port } = await proxy.ready;
  const httpStatus = await viaProxy(port, {
    method: 'GET',
    path: 'http://telemetry.promptfoo.app/v1/telemetry?secret=body-not-logged',
    headers: { Host: 'telemetry.promptfoo.app' },
  });
  const connectStatus = await viaProxy(port, { method: 'CONNECT', path: 'api.promptfoo.dev:443' });
  assert.equal(httpStatus, 403);
  assert.equal(connectStatus, 403);
  const { code, signal } = await stopAndExit(proxy);
  assert.equal(signal, null);
  assert.equal(code, 2);
  const denied = deniedOf(proxy.events);
  assert.deepEqual(
    denied.map((e) => e.host),
    ['telemetry.promptfoo.app', 'api.promptfoo.dev'],
  );
  assert.ok(denied.every((e) => e.promptfoo === true));
  assert.ok(!JSON.stringify(proxy.events).includes('body-not-logged'));
});

test('non-promptfoo external attempt exits 1 (strict reading)', T, async () => {
  const proxy = startProxy();
  const { port } = await proxy.ready;
  const status = await viaProxy(port, {
    method: 'GET',
    path: 'http://example.com/',
    headers: { Host: 'example.com' },
  });
  assert.equal(status, 403);
  const { code, signal } = await stopAndExit(proxy, 'SIGINT');
  assert.equal(signal, null);
  assert.equal(code, 1);
  assert.deepEqual(
    deniedOf(proxy.events).map((e) => [e.host, e.promptfoo]),
    [['example.com', false]],
  );
});

test('uppercase hosts and one trailing dot still flag promptfoo', T, async () => {
  const proxy = startProxy();
  const { port } = await proxy.ready;
  await viaProxy(port, { method: 'CONNECT', path: 'API.PromptFoo.DEV.:443' });
  await viaProxy(port, {
    method: 'GET',
    path: 'http://Telemetry.PROMPTFOO.app./x',
    headers: { Host: 'x' },
  });
  const { code } = await stopAndExit(proxy);
  assert.equal(code, 2);
  assert.deepEqual(
    deniedOf(proxy.events).map((e) => e.host),
    ['api.promptfoo.dev', 'telemetry.promptfoo.app'],
  );
});

test('IPv6 literal CONNECT target is logged without brackets or port', T, async () => {
  const proxy = startProxy();
  const { port } = await proxy.ready;
  assert.equal(await viaProxy(port, { method: 'CONNECT', path: '[2001:db8::1]:443' }), 403);
  const { code } = await stopAndExit(proxy);
  assert.equal(code, 1);
  assert.deepEqual(
    deniedOf(proxy.events).map((e) => e.host),
    ['2001:db8::1'],
  );
});

test('garbage Host header is logged as "invalid"', T, async () => {
  const proxy = startProxy();
  const { port } = await proxy.ready;
  const status = await rawBytes(port, 'GET / HTTP/1.1\r\nHost: bad host!{}\r\n\r\n');
  assert.match(status, /403/);
  const { code } = await stopAndExit(proxy);
  assert.equal(code, 1);
  assert.deepEqual(
    deniedOf(proxy.events).map((e) => e.host),
    ['invalid'],
  );
});

for (const [name, bytes] of [
  ['control bytes', Buffer.from('\x01\x02\x03 garbage\r\n\r\n', 'latin1')],
  ['NUL in header', Buffer.from('GET / HTTP/1.1\r\nHost: a\x00b\r\n\r\n', 'latin1')],
  [
    'raw TLS ClientHello',
    Buffer.from('1603010200010001fc0303' + '00'.repeat(32) + '2000', 'hex'),
  ],
]) {
  test(`clientError (${name}) is recorded as an INVALID attempt, answered 400, exit 1`, T, async () => {
    const proxy = startProxy();
    const { port } = await proxy.ready;
    const status = await rawBytes(port, bytes);
    assert.match(status, /^HTTP\/1\.1 400/);
    const { code, signal } = await stopAndExit(proxy);
    assert.equal(signal, null);
    assert.equal(code, 1);
    assert.deepEqual(deniedOf(proxy.events), [
      { event: 'denied', method: 'INVALID', host: 'unknown', promptfoo: false },
    ]);
  });
}

test('option values are required: missing, empty or flag-like exit 64', T, () => {
  for (const args of [
    ['--check-log'],
    ['--check-log', ''],
    ['--check-log', '--port'],
    ['--log'],
    ['--log', '--port', '0'],
    ['--port'],
    ['--port', 'abc'],
    ['--port', '70000'],
    ['--bogus'],
  ]) {
    const r = spawnSync(process.execPath, [proxyPath, ...args], { timeout: HARD_TIMEOUT_MS });
    assert.equal(r.status, 64, `args ${JSON.stringify(args)} exited ${r.status}/${r.signal}`);
  }
});

test('unwritable --log exits 64', T, () => {
  const r = spawnSync(
    process.execPath,
    [proxyPath, '--port', '0', '--log', '/nonexistent-dir-inguard/x.log'],
    { timeout: HARD_TIMEOUT_MS },
  );
  assert.equal(r.status, 64);
});

test('listen failure (port in use) exits 64', T, async () => {
  const blocker = net.createServer();
  await new Promise((r) => blocker.listen(0, '127.0.0.1', r));
  try {
    const { port } = blocker.address();
    const r = spawnSync(process.execPath, [proxyPath, '--port', String(port)], {
      timeout: HARD_TIMEOUT_MS,
    });
    assert.equal(r.status, 64);
  } finally {
    blocker.close();
  }
});

test('--log file receives the same JSON lines', T, async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'deny-proxy-'));
  try {
    const log = path.join(dir, 'p.jsonl');
    const proxy = startProxy(['--log', log]);
    const { port } = await proxy.ready;
    await viaProxy(port, { method: 'CONNECT', path: 'example.org:443' });
    const { code } = await stopAndExit(proxy);
    assert.equal(code, 1);
    const events = fs.readFileSync(log, 'utf8').trim().split('\n').map((l) => JSON.parse(l));
    assert.deepEqual(
      events.map((e) => e.event),
      ['listening', 'denied', 'stopped'],
    );
    const check = spawnSync(process.execPath, [proxyPath, '--check-log', log], {
      timeout: HARD_TIMEOUT_MS,
    });
    assert.equal(check.status, 1);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('--check-log edge cases', T, () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'deny-proxy-'));
  try {
    const run = (content) => {
      const file = path.join(dir, `l${Math.random().toString(36).slice(2)}.jsonl`);
      if (content !== null) fs.writeFileSync(file, content);
      return spawnSync(process.execPath, [proxyPath, '--check-log', file], {
        timeout: HARD_TIMEOUT_MS,
      }).status;
    };
    const L = '{"event":"listening","port":1}\n';
    assert.equal(run(L), 0);
    assert.equal(run(`${L}{"event":"denied","host":"example.com","promptfoo":false}\n`), 1);
    assert.equal(run(`${L}{"event":"denied","host":"api.promptfoo.app","promptfoo":true}\n`), 2);
    // flag missing but host matches: still promptfoo
    assert.equal(run(`${L}{"event":"denied","host":"x.promptfoo.dev"}\n`), 2);
    // non-object JSON lines and garbage are ignored
    assert.equal(run(`${L}null\n42\n"s"\n[1]\nnot json\n\n`), 0);
    // no listening event => unusable log
    assert.equal(run(''), 64);
    assert.equal(run('{"event":"denied","host":"example.com"}\n'), 64);
    // missing file
    assert.equal(run(null), 64);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

/** Open a socket, send `bytes`, and resolve once the socket is connected and written. */
function openAndSend(port, bytes) {
  return new Promise((resolve, reject) => {
    const s = net.connect({ host: '127.0.0.1', port });
    s.on('error', () => {});
    s.once('error', reject);
    s.on('connect', () => {
      if (bytes === null) resolve(s);
      else s.write(bytes, () => resolve(s));
    });
  });
}

/** Bounded poll: resolve once `pred()` is true, reject after `ms` (a hang guard, not a budget). */
async function waitFor(pred, what, ms = HARD_TIMEOUT_MS) {
  const end = Date.now() + ms;
  while (!pred()) {
    if (Date.now() > end) throw new Error(`timed out waiting for ${what}`);
    await new Promise((r) => setTimeout(r, 20));
  }
}

test('TC-UNIT-01 (AC-11.9): a partial request open at stop is logged as one INVALID attempt', T, async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'deny-proxy-'));
  try {
    const log = path.join(dir, 'p.jsonl');
    const proxy = startProxy(['--log', log]);
    const { port } = await proxy.ready;
    const sock = await openAndSend(port, 'GET http://x'); // no line end: no complete header block
    // a second, idle connection that never sent a byte must not be counted
    const idle = await openAndSend(port, null);
    // a second partial connection: counting is per connection, not "any partial exists"
    const sock2 = await openAndSend(port, 'POST http://y');
    // Round trip through the proxy on a third connection: the partial bytes above were sent
    // first on loopback, so the proxy has read them once this denial is logged (no sleep).
    assert.equal(await viaProxy(port, { method: 'CONNECT', path: 'example.org:443' }), 403);
    await waitFor(() => deniedOf(proxy.events).length >= 1, 'the marker request');
    const { code, signal } = await stopAndExit(proxy);
    sock.destroy();
    sock2.destroy();
    idle.destroy();
    assert.equal(signal, null);
    assert.equal(code, 1);
    const invalid = (e) => e.method === 'INVALID';
    const one = { event: 'denied', method: 'INVALID', host: 'unknown', promptfoo: false };
    const expected = [one, one];
    assert.deepEqual(deniedOf(proxy.events).filter(invalid), expected);
    const fromFile = fs.readFileSync(log, 'utf8').trim().split('\n').map((l) => JSON.parse(l));
    assert.deepEqual(deniedOf(fromFile).filter(invalid), expected);
    assert.deepEqual(
      fromFile.map((e) => e.event),
      ['listening', 'denied', 'denied', 'denied', 'stopped'],
    );
    assert.equal(fromFile.at(-1).denied, 3);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('a completed request is not flushed again at stop (no double count)', T, async () => {
  const proxy = startProxy();
  const { port } = await proxy.ready;
  assert.equal(await viaProxy(port, { method: 'CONNECT', path: 'example.org:443' }), 403);
  assert.match(await rawBytes(port, 'GET / HTTP/1.1\r\nHost: example.com\r\n\r\n'), /403/);
  await stopAndExit(proxy);
  assert.equal(deniedOf(proxy.events).length, 2);
});

test('TC-UNIT-02 (AC-11.8): a reset with no bytes sent is one INVALID attempt (strict counting)', T, async () => {
  const proxy = startProxy();
  const { port } = await proxy.ready;
  const sock = await openAndSend(port, null);
  sock.resetAndDestroy(); // RST, no bytes ever sent
  await waitFor(() => deniedOf(proxy.events).length >= 1, 'the reset to be counted');
  const { code, signal } = await stopAndExit(proxy);
  assert.equal(signal, null);
  assert.equal(code, 1);
  assert.deepEqual(deniedOf(proxy.events), [
    { event: 'denied', method: 'INVALID', host: 'unknown', promptfoo: false },
  ]);
});

test('TC-UNIT-03 (AC-11.10): bracketed IPv6 CONNECT is a valid target; unbracketed is invalid', T, async () => {
  const proxy = startProxy();
  const { port } = await proxy.ready;
  assert.match(await rawBytes(port, 'CONNECT [::1]:443 HTTP/1.1\r\nHost: [::1]:443\r\n\r\n'), /403/);
  assert.match(await rawBytes(port, 'CONNECT ::1:443 HTTP/1.1\r\nHost: x\r\n\r\n'), /403/);
  const { code } = await stopAndExit(proxy);
  assert.equal(code, 1);
  assert.deepEqual(
    deniedOf(proxy.events).map((e) => [e.method, e.host]),
    [
      ['CONNECT', '::1'],
      ['CONNECT', 'invalid'],
    ],
  );
});

test('half-open clients kept open until stop are counted exactly once (no double count)', T, async () => {
  const proxy = startProxy();
  const { port } = await proxy.ready;
  const half = (bytes) =>
    new Promise((resolve, reject) => {
      const s = net.connect({ host: '127.0.0.1', port, allowHalfOpen: true });
      let got = '';
      s.on('error', () => {});
      s.once('error', reject);
      s.on('data', (d) => {
        got += d.toString('latin1');
        if (got.includes('\r\n\r\n')) resolve({ s, status: got.split('\r\n')[0] });
      });
      s.on('connect', () => s.write(bytes));
    });
  // A: malformed bytes -> clientError, 400; B: CONNECT -> 403. Neither client ends its half.
  const a = await half(Buffer.from('\x01\x02 garbage\r\n\r\n', 'latin1'));
  const b = await half('CONNECT example.org:443 HTTP/1.1\r\n\r\n');
  assert.match(a.status, /^HTTP\/1\.1 400/);
  assert.match(b.status, /^HTTP\/1\.1 403/);
  const { code, signal } = await stopAndExit(proxy);
  a.s.destroy();
  b.s.destroy();
  assert.equal(signal, null);
  assert.equal(code, 1);
  assert.deepEqual(
    deniedOf(proxy.events).map((e) => [e.method, e.host]),
    [
      ['INVALID', 'unknown'],
      ['CONNECT', 'example.org'],
    ],
  );
  assert.equal(proxy.events.find((e) => e.event === 'stopped').denied, 2);
});
