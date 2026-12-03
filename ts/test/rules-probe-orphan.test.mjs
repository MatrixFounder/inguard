// P-4: a ReDoS probe child must end on its own (kernel RLIMIT_CPU) when its parent is SIGKILLed.
//
// A parent process runs `lintRulePack` on a catastrophic pattern. The test waits until the probe
// child has burned >= 0.3 s of CPU (proof that it read its whole stdin and the regex is running),
// SIGKILLs the parent, asserts the child is still alive, then samples the child's CPU time until it
// is gone. Verdict: gone with last CPU >= N - 1 s = pass; CPU > N + 2 s = fail (limit too high or
// absent); wall guard expiry = fail "starved, no verdict". No wall-clock assertion on the lint itself.
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import test from 'node:test';

const require = createRequire(import.meta.url);
const RULES_URL = new URL('../../dist/esm/rules/index.js', import.meta.url).href;
const POSIX = process.platform !== 'win32';

// Passes the static checks, catastrophic in the probe (see rules.test.mjs for the n=3 sibling).
const PATTERN = 'a{0,32}a{0,32}bc'.repeat(5) + 'z';
const START_ALLOWANCE_MS = 3000; // parent timeout T = 50 + 3000 = 3050 ms
const CPU_LIMIT_S = 2 * Math.ceil(3050 / 1000) + 1; // N = 9, mirrors runProbeBatch
const WALL_GUARD_MS = 300000;

let CLK_TCK = 100;
if (process.platform === 'linux') CLK_TCK = Number(spawnSync('getconf', ['CLK_TCK'], { encoding: 'utf8' }).stdout) || 100;

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function lintSrc(probeMs, allowanceMs) {
  return `
import { lintRulePack } from ${JSON.stringify(RULES_URL)};
const r = lintRulePack({ schema: 'inguard.rules/1', pack: 'p', lang: 'en', version: '1.0.0',
  rules: [{ id: 'x', family: 't', pattern: ${JSON.stringify(PATTERN)} }] },
  { probeMs: ${probeMs}, startAllowanceMs: ${allowanceMs} });
process.stdout.write(JSON.stringify(r.errors));
`;
}

function ps(args) {
  return spawnSync('ps', args, { encoding: 'utf8' }).stdout ?? '';
}
function childrenOf(pid) {
  return (spawnSync('pgrep', ['-P', String(pid)], { encoding: 'utf8' }).stdout ?? '').split('\n').filter(Boolean).map(Number);
}
function groupMembers(pgid) {
  return (spawnSync('pgrep', ['-g', String(pgid)], { encoding: 'utf8' }).stdout ?? '').split('\n').filter(Boolean).map(Number);
}
function startTime(pid) {
  return ps(['-o', 'lstart=', '-p', String(pid)]).trim();
}
// A zombie counts as gone (it already ended; only the reaping is pending).
function alive(pid) {
  const st = ps(['-o', 'stat=', '-p', String(pid)]).trim();
  return st !== '' && !st.startsWith('Z');
}
// CPU seconds (user + system) of a process, or null when it cannot be read.
function cpuSeconds(pid) {
  if (process.platform === 'linux') {
    try {
      const f = fs.readFileSync(`/proc/${pid}/stat`, 'utf8');
      const rest = f.slice(f.lastIndexOf(')') + 2).split(' ');
      return (Number(rest[11]) + Number(rest[12])) / CLK_TCK;
    } catch {
      return null;
    }
  }
  const t = ps(['-o', 'time=', '-p', String(pid)]).trim(); // [[H:]M:]SS[.cc]
  if (t === '') return null;
  return t.split(':').reduce((acc, x) => acc * 60 + Number(x), 0);
}

// Records pid + start time; the `finally` kills only a process whose start time still matches.
function makeRecorder() {
  const rec = new Map();
  return {
    add(pid) {
      rec.set(pid, startTime(pid));
    },
    killAll() {
      for (const [pid, st] of rec) {
        if (alive(pid) && startTime(pid) === st) {
          try {
            process.kill(pid, 'SIGKILL');
          } catch {
            /* already gone */
          }
        }
      }
    },
  };
}

async function orphanRun() {
  const src = lintSrc(50, START_ALLOWANCE_MS);
  const parent = spawn(process.execPath, ['--input-type=module', '-e', src], { stdio: 'ignore' });
  const rec = makeRecorder();
  rec.add(parent.pid);
  try {
    let child;
    for (let i = 0; i < 600 && child === undefined; i++) {
      await sleep(50);
      child = childrenOf(parent.pid)[0];
    }
    assert.ok(child, 'probe child found under the parent');
    rec.add(child);
    let cpu = 0;
    for (let i = 0; i < 600 && cpu < 0.3; i++) {
      assert.ok(alive(child), 'probe child must still run before the parent is killed');
      await sleep(50);
      // CPU time only grows; a reading of an already-ended (zombie) child is 0, so keep the maximum.
      cpu = Math.max(cpu, cpuSeconds(child) ?? 0);
    }
    assert.ok(cpu >= 0.3, `probe child never reached 0.3 CPU-s (${cpu})`);
    process.kill(parent.pid, 'SIGKILL');
    await new Promise((r) => parent.once('exit', r));
    assert.ok(alive(child), 'probe child must outlive the killed parent (else the test proves nothing)');

    let last = cpu;
    const t0 = Date.now();
    for (;;) {
      if (!alive(child)) break;
      const c = cpuSeconds(child);
      // Max, not last: the child can end between alive() and this read, and a zombie reads 0 CPU-s (Q-16).
      if (c !== null) last = Math.max(last, c);
      assert.ok(last <= CPU_LIMIT_S + 2, `orphan used ${last} CPU-s, limit N = ${CPU_LIMIT_S}: the child-side limit is missing or too high`);
      assert.ok(Date.now() - t0 < WALL_GUARD_MS, `starved, no verdict: orphan at ${last} CPU-s after ${WALL_GUARD_MS} ms`);
      await sleep(200);
    }
    assert.ok(last >= CPU_LIMIT_S - 1, `orphan ended at ${last} CPU-s, before N - 1 = ${CPU_LIMIT_S - 1}: limit too low or worker died early`);
  } finally {
    rec.killAll();
  }
}

// Node resets inherited signal dispositions at startup (and libuv resets the mask in spawned
// children), so a SIGXCPU-ignored variant cannot differ here; the Python test is the J-1 guard.
test('P-4: the probe child ends on its own at N CPU-s after its parent is SIGKILLed', { skip: !POSIX, timeout: 420_000 }, async () => {
  await orphanRun();
});

test('P-4: `exec` keeps node as the process the timeout kills (no orphan left in the process group)', { skip: !POSIX, timeout: 60_000 }, async () => {
  // Own process group (detached). The parent's 1.55 s timeout SIGKILLs the probe; with `exec` that
  // is node itself, without it only `sh` dies and node lives on in the group.
  const parent = spawn(process.execPath, ['--input-type=module', '-e', lintSrc(50, 1500)], { detached: true, stdio: ['ignore', 'pipe', 'ignore'] });
  const pgid = parent.pid;
  const rec = makeRecorder();
  rec.add(parent.pid);
  let out = '';
  parent.stdout.on('data', (d) => (out += d));
  try {
    await new Promise((r) => parent.once('exit', r));
    assert.match(out, /redos_probe_timeout|redos_probe_exceeded/, 'lint reported the probe failure');
    await sleep(300);
    const left = groupMembers(pgid);
    for (const pid of left) rec.add(pid);
    assert.deepEqual(left, [], `process group ${pgid} must be empty once lintRulePack returned`);
  } finally {
    rec.killAll();
  }
});

test('P-4: without an executable /bin/sh the worker is spawned directly (gap, parent-only timeout)', { skip: !POSIX }, () => {
  const cp = require('node:child_process');
  const mod = require('inguard/rules');
  const pack = {
    schema: 'inguard.rules/1',
    pack: 'p',
    lang: 'en',
    version: '1.0.0',
    rules: [{ id: 'fine', family: 't', pattern: 'hello[ \\t]+world' }],
  };
  const realSpawn = cp.spawnSync;
  const realAccess = fs.accessSync;
  const cmds = [];
  cp.spawnSync = (cmd, ...rest) => {
    cmds.push(cmd);
    return realSpawn(cmd, ...rest);
  };
  try {
    assert.deepEqual(mod.lintRulePack(pack), { ok: true, errors: [] });
    assert.equal(cmds[0], '/bin/sh', 'normal path goes through /bin/sh');
    cmds.length = 0;
    fs.accessSync = (p, ...rest) => {
      if (p === '/bin/sh') throw Object.assign(new Error('forced'), { code: 'ENOENT' });
      return realAccess(p, ...rest);
    };
    assert.deepEqual(mod.lintRulePack(pack), { ok: true, errors: [] });
    assert.equal(cmds[0], process.execPath, 'fallback spawns node directly');
  } finally {
    cp.spawnSync = realSpawn;
    fs.accessSync = realAccess;
  }
});
