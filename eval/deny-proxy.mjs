#!/usr/bin/env node
/**
 * Offline deny proxy (Task 001-25, AC-6.3). Node built-ins only.
 *
 * Listens on 127.0.0.1 and answers every HTTP request and CONNECT with 403 (malformed traffic
 * with 400); it never forwards. Each attempt is logged to stdout (and optionally `--log FILE`) as
 * one JSON line holding only method, target host and a promptfoo flag: never paths, queries,
 * headers or bodies. Use it as http://127.0.0.1:<port> (the `listening` event reports the port).
 *
 * Usage:
 *   node eval/deny-proxy.mjs [--port N] [--log FILE]   (port also via INGUARD_DENY_PROXY_PORT; 0 = ephemeral)
 *   node eval/deny-proxy.mjs --check-log FILE          (CI: judge a saved log)
 *
 * Exit codes (on SIGTERM/SIGINT, and for --check-log): 0 no request arrived; 1 at least one
 * request arrived (any external attempt fails: the stricter reading of AC-6.3); 2 at least one
 * *.promptfoo.app / *.promptfoo.dev attempt arrived. 64 usage / startup / unusable-log error.
 */
import fs from 'node:fs';
import http from 'node:http';

const PROMPTFOO_RE = /(^|\.)promptfoo\.(app|dev)$/i;
const HOSTNAME_RE = /^[a-z0-9_]([a-z0-9_-]*[a-z0-9_])?(\.[a-z0-9_]([a-z0-9_-]*[a-z0-9_])?)*$/;
const IPV6_RE = /^[0-9a-f:.]+$/;
const EX_USAGE = 64;

function usage(msg) {
  process.stderr.write(`deny-proxy: ${msg}\n`);
  process.exit(EX_USAGE);
}

function optionValue(argv, i, flag) {
  const v = argv[i + 1];
  if (v === undefined || v === '' || v.startsWith('--')) usage(`${flag} requires a value`);
  return v;
}

function parseArgs(argv) {
  const opts = { port: process.env.INGUARD_DENY_PROXY_PORT ?? '0', log: null, checkLog: null };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === '--port' || a === '--log' || a === '--check-log') {
      const v = optionValue(argv, i, a);
      i += 1;
      if (a === '--port') opts.port = v;
      else if (a === '--log') opts.log = v;
      else opts.checkLog = v;
    } else usage(`unknown argument: ${a}`);
  }
  if (!/^\d{1,5}$/.test(String(opts.port)) || Number(opts.port) > 65535) usage('invalid port');
  opts.port = Number(opts.port);
  return opts;
}

/** Normalise `host[:port]`: strip port/brackets, one trailing dot, lowercase; 'invalid' if not a host. */
function hostOf(raw) {
  if (!raw) return '';
  let host = raw.trim();
  if (host.startsWith('[')) {
    const end = host.indexOf(']');
    host = end > 0 ? host.slice(1, end).toLowerCase() : '';
    return host !== '' && host.includes(':') && IPV6_RE.test(host) ? host : 'invalid';
  }
  const colon = host.lastIndexOf(':');
  if (colon >= 0 && host.indexOf(':') === colon) host = host.slice(0, colon);
  host = host.toLowerCase();
  if (host.endsWith('.')) host = host.slice(0, -1);
  return HOSTNAME_RE.test(host) && host.length <= 253 ? host : 'invalid';
}

function targetHost(req) {
  if (req.method === 'CONNECT') return hostOf(req.url);
  if (/^[a-z][a-z0-9+.-]*:\/\//i.test(req.url ?? '')) {
    try {
      return hostOf(new URL(req.url).host);
    } catch {
      return 'invalid';
    }
  }
  return hostOf(req.headers.host);
}

function exitCodeFor(denied, promptfoo) {
  if (promptfoo > 0) return 2;
  return denied > 0 ? 1 : 0;
}

function checkLog(file) {
  let text;
  try {
    text = fs.readFileSync(file, 'utf8');
  } catch (err) {
    process.stderr.write(`deny-proxy: cannot read ${file}: ${err.code ?? 'error'}\n`);
    return EX_USAGE;
  }
  let listening = false;
  let denied = 0;
  let promptfoo = 0;
  for (const line of text.split('\n')) {
    if (!line.trim()) continue;
    let e;
    try {
      e = JSON.parse(line);
    } catch {
      continue;
    }
    if (e === null || typeof e !== 'object' || Array.isArray(e)) continue;
    if (e.event === 'listening') listening = true;
    else if (e.event === 'denied') {
      denied += 1;
      if (e.promptfoo === true || (typeof e.host === 'string' && PROMPTFOO_RE.test(e.host))) {
        promptfoo += 1;
      }
    }
  }
  if (!listening) {
    process.stderr.write(`deny-proxy: ${file} has no listening event (proxy never started?)\n`);
    return EX_USAGE;
  }
  const code = exitCodeFor(denied, promptfoo);
  process.stdout.write(`${JSON.stringify({ event: 'check_log', file, denied, exit: code })}\n`);
  return code;
}

function serve(opts) {
  let denied = 0;
  let promptfoo = 0;
  let logFd = null;
  if (opts.log) {
    try {
      logFd = fs.openSync(opts.log, 'a');
    } catch (err) {
      usage(`cannot open --log ${opts.log}: ${err.code ?? 'error'}`);
    }
  }

  function emit(entry) {
    const line = `${JSON.stringify(entry)}\n`;
    process.stdout.write(line);
    if (logFd !== null) {
      try {
        fs.writeSync(logFd, line);
      } catch {
        /* log file failure must not stop denying */
      }
    }
  }

  function record(method, host) {
    const entry = { event: 'denied', method, host, promptfoo: PROMPTFOO_RE.test(host) };
    denied += 1;
    if (entry.promptfoo) promptfoo += 1;
    emit(entry);
  }

  // Sockets that sent bytes but no complete header block yet. A partial request still open at
  // stop is an attempt too (AC-11.9): it is logged as one INVALID before the socket closes.
  // A connection that never sent a byte is not counted (a reset with no bytes is a clientError
  // and is counted once there: strict counting, AC-11.8).
  const partial = new Set();

  const server = http.createServer((req, res) => {
    // covers the window between `request` and the socket `close`
    partial.delete(req.socket);
    record(req.method, targetHost(req) || 'unknown');
    req.resume();
    res.writeHead(403, { 'Content-Type': 'text/plain', Connection: 'close' });
    res.end('forbidden: offline deny proxy\n');
  });
  server.on('connection', (socket) => {
    // prepend: this runs before the HTTP parser, whose request/connect/clientError events then clear it
    socket.prependListener('data', () => partial.add(socket));
    // keeps the set bounded and keeps a CRLF-only-then-close connection uncounted
    socket.once('close', () => partial.delete(socket));
  });
  server.on('connect', (req, socket) => {
    // load-bearing: a half-open client never fires `close` before stop, so it would be counted twice
    partial.delete(socket);
    record('CONNECT', targetHost(req) || 'unknown');
    socket.on('error', () => {});
    socket.end('HTTP/1.1 403 Forbidden\r\nConnection: close\r\nContent-Length: 0\r\n\r\n');
  });
  // Malformed traffic (control bytes, NUL headers, raw TLS) is still an attempt.
  server.on('clientError', (_err, socket) => {
    // load-bearing: same as `connect`, a half-open client keeps the socket in the set until stop
    partial.delete(socket);
    record('INVALID', 'unknown');
    socket.on('error', () => {});
    if (socket.writable) {
      socket.end('HTTP/1.1 400 Bad Request\r\nConnection: close\r\nContent-Length: 0\r\n\r\n');
    } else {
      socket.destroy();
    }
  });
  server.on('error', (err) => usage(`server error: ${err.code ?? 'error'}`));

  let stopping = false;
  function stop() {
    if (stopping) return;
    stopping = true;
    const finish = () => {
      const code = exitCodeFor(denied, promptfoo);
      emit({ event: 'stopped', denied, exit: code });
      if (logFd !== null) {
        fs.closeSync(logFd);
        logFd = null;
      }
      process.exit(code);
    };
    server.close(finish);
    for (let n = partial.size; n > 0; n -= 1) record('INVALID', 'unknown');
    partial.clear();
    server.closeAllConnections?.();
    setTimeout(finish, 1000).unref();
  }
  process.on('SIGTERM', stop);
  process.on('SIGINT', stop);

  server.listen(opts.port, '127.0.0.1', () => {
    const { address, port } = server.address();
    emit({ event: 'listening', host: address, address, port });
  });
}

const opts = parseArgs(process.argv.slice(2));
if (opts.checkLog !== null) process.exit(checkLog(opts.checkLog));
else serve(opts);
