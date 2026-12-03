import assert from 'node:assert/strict';
import http from 'node:http';
import { createRequire } from 'node:module';
import test from 'node:test';

const require = createRequire(import.meta.url);

const SHA = 'ab'.repeat(32);
const SHA2 = 'cd'.repeat(32);

async function loadModules() {
  const esmMod = await import('inguard/detectors');
  const cjsMod = require('inguard/detectors');
  return [
    ['esm', esmMod],
    ['cjs', cjsMod],
  ];
}

// ---------------------------------------------------------------------------
// Loopback HTTP stub helpers (no network).
// ---------------------------------------------------------------------------

async function startServer(handler) {
  const requests = [];
  const server = http.createServer((req, res) => {
    const chunks = [];
    req.on('data', (c) => chunks.push(c));
    req.on('end', () => {
      const raw = Buffer.concat(chunks).toString('utf8');
      let json;
      try {
        json = JSON.parse(raw);
      } catch {
        json = undefined;
      }
      const rec = { method: req.method, url: req.url, headers: req.headers, raw, json };
      requests.push(rec);
      handler(rec, res);
    });
  });
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  const { port } = server.address();
  return {
    url: `http://127.0.0.1:${port}`,
    port,
    requests,
    async close() {
      server.closeAllConnections();
      await new Promise((r) => server.close(r));
    },
  };
}

function sendJson(res, status, body, headers = {}) {
  res.writeHead(status, { 'content-type': 'application/json', ...headers });
  res.end(typeof body === 'string' ? body : JSON.stringify(body));
}

async function withServer(handler, fn) {
  const srv = await startServer(handler);
  try {
    return await fn(srv);
  } finally {
    await srv.close();
  }
}

/** Whitespace-word tokenization with Unicode code-point offsets. */
function wordOffsets(text) {
  const out = [];
  let cp = 0;
  let start = -1;
  for (const ch of text) {
    if (/\s/u.test(ch)) {
      if (start >= 0) {
        out.push([start, cp]);
        start = -1;
      }
    } else if (start < 0) {
      start = cp;
    }
    cp += 1;
  }
  if (start >= 0) out.push([start, cp]);
  return out;
}

/**
 * Byte-level BPE like tokenization: ASCII non-space = 1 token, BMP non-ASCII = 2 tokens,
 * astral = 4 tokens. All tokens of one character share the same code-point offsets.
 */
function byteOffsets(text) {
  const out = [];
  let cp = 0;
  for (const ch of text) {
    if (!/\s/u.test(ch)) {
      const code = ch.codePointAt(0);
      const n = code < 0x80 ? 1 : code < 0x10000 ? 2 : 4;
      for (let k = 0; k < n; k += 1) out.push([cp, cp + 1]);
    }
    cp += 1;
  }
  return out;
}

function tokenizeHandler(offsetFn, { sha = SHA, overhead = 2, extra = (n) => n } = {}) {
  return (rec, res) => {
    const { texts, return_offsets: ro } = rec.json;
    const all = texts.map((t) => offsetFn(t));
    const body = {
      counts: all.map((o) => extra(o.length) + overhead),
      special_token_overhead: overhead,
      model_sha256: sha,
    };
    if (ro === true) body.offsets = all;
    sendJson(res, 200, body);
  };
}

function cpSlice(text, a, b) {
  return Array.from(text).slice(a, b).join('');
}

function cpLen(text) {
  return Array.from(text).length;
}

function words(n, prefix = 'w') {
  return Array.from({ length: n }, (_, i) => `${prefix}${i}`).join(' ');
}

// ---------------------------------------------------------------------------
// offlineTokenizer
// ---------------------------------------------------------------------------

test('offlineTokenizer counts Unicode words and punctuation with overhead 2', async () => {
  for (const [label, mod] of await loadModules()) {
    const tok = mod.offlineTokenizer();
    const res = await tok.countTokensBatch(['hello, world', 'Привет мир', '', '   ', 'a_b1 ß']);
    assert.deepEqual(res, { counts: [5, 4, 2, 2, 4], specialTokenOverhead: 2 }, label);
  }
});

test('offlineTokenizer.splitToTokenChunks tiles text with overlap and code-point offsets', async () => {
  for (const [label, mod] of await loadModules()) {
    const tok = mod.offlineTokenizer();
    const text = 'aa bb cc dd ee ff gg 😀 hh';
    const chunks = await tok.splitToTokenChunks(text, 3, 1);
    assert.ok(chunks.length > 1, label);
    assert.equal(chunks[0].charFrom, 0, label);
    assert.equal(chunks.at(-1).charTo, cpLen(text), label);
    for (let i = 0; i < chunks.length; i += 1) {
      const c = chunks[i];
      assert.equal(c.text, cpSlice(text, c.charFrom, c.charTo), label);
      assert.ok(c.tokens <= 3 && c.tokens >= 1, label);
      if (i > 0) {
        assert.ok(c.charFrom > chunks[i - 1].charFrom, `${label} progress`);
        assert.ok(c.charFrom <= chunks[i - 1].charTo, `${label} no gap`);
        assert.ok(c.charTo > chunks[i - 1].charTo, `${label} progress end`);
      }
    }
    assert.deepEqual(await tok.splitToTokenChunks('', 3, 1), [], label);
  }
});

// ---------------------------------------------------------------------------
// windows (with offlineTokenizer)
// ---------------------------------------------------------------------------

test('windows: empty doc yields no windows', async () => {
  for (const [label, mod] of await loadModules()) {
    const ws = await mod.windows(
      { channel: 'transcript', units: [] },
      { tokenizer: mod.offlineTokenizer(), maxTokens: 64, overlapTokens: 8 },
    );
    assert.deepEqual(ws, [], label);
  }
});

test('windows: joins units with newline, omits speaker, uses Unit.i and recounted token_count', async () => {
  for (const [label, mod] of await loadModules()) {
    const doc = {
      channel: 'transcript',
      units: [
        { i: 4, text: 'hello world', speaker: 'alice' },
        { i: 9, text: 'foo bar baz', speaker: 'bob' },
      ],
    };
    const ws = await mod.windows(doc, {
      tokenizer: mod.offlineTokenizer(),
      maxTokens: 64,
      overlapTokens: 8,
    });
    assert.deepEqual(
      ws,
      [{ idx: 0, unit_from: 4, unit_to: 9, token_count: 7, text: 'hello world\nfoo bar baz' }],
      label,
    );
  }
});

test('windows: packs whole units with overlap, strict forward progress, and every window <= max', async () => {
  for (const [label, mod] of await loadModules()) {
    // 10 units x 5 words (5 content tokens each).
    const units = Array.from({ length: 10 }, (_, i) => ({ i, text: words(5, `u${i}_`) }));
    const ws = await mod.windows(
      { channel: 'transcript', units },
      { tokenizer: mod.offlineTokenizer(), maxTokens: 17, overlapTokens: 5 },
    );
    // 17 - 2 = 15 content tokens => 3 units per window; overlap 5 => retain 1 unit.
    assert.deepEqual(
      ws.map((w) => [w.idx, w.unit_from, w.unit_to, w.token_count]),
      [
        [0, 0, 2, 17],
        [1, 2, 4, 17],
        [2, 4, 6, 17],
        [3, 6, 8, 17],
        [4, 8, 9, 12],
      ],
      label,
    );
    for (let k = 1; k < ws.length; k += 1) {
      assert.ok(ws[k].unit_from > ws[k - 1].unit_from, label);
      assert.ok(ws[k].unit_to > ws[k - 1].unit_to, label);
    }
    assert.equal(ws[1].text, units.slice(2, 5).map((u) => u.text).join('\n'), label);
  }
});

test('windows: overlap >= window size still makes strict forward progress without redundant windows', async () => {
  for (const [label, mod] of await loadModules()) {
    const units = Array.from({ length: 8 }, (_, i) => ({ i, text: words(5, `u${i}_`) }));
    const ws = await mod.windows(
      { channel: 'transcript', units },
      { tokenizer: mod.offlineTokenizer(), maxTokens: 17, overlapTokens: 14 },
    );
    assert.ok(ws.length <= 8, label);
    for (let k = 1; k < ws.length; k += 1) {
      assert.ok(ws[k].unit_from > ws[k - 1].unit_from, label);
      assert.ok(ws[k].unit_to > ws[k - 1].unit_to, `${label} each window adds a new unit`);
      assert.ok(ws[k].token_count <= 17, label);
    }
    assert.equal(ws.at(-1).unit_to, 7, label);
  }
});

test('windows: a unit exactly at max_tokens is not split', async () => {
  for (const [label, mod] of await loadModules()) {
    const ws = await mod.windows(
      { channel: 'transcript', units: [{ i: 0, text: words(15) }, { i: 1, text: 'x' }] },
      { tokenizer: mod.offlineTokenizer(), maxTokens: 17, overlapTokens: 3 },
    );
    assert.deepEqual(
      ws.map((w) => [w.unit_from, w.unit_to, w.sub_char_from, w.sub_char_to]),
      [
        [0, 0, undefined, undefined],
        [1, 1, undefined, undefined],
      ],
      label,
    );
  }
});

test('windows: giant unit is split alone with sub_char bounds; neighbours never packed with chunks', async () => {
  for (const [label, mod] of await loadModules()) {
    const giant = `${words(60, 'g')} 😀 tail`;
    const units = [
      { i: 0, text: 'before one' },
      { i: 1, text: 'before two' },
      { i: 2, text: giant },
      { i: 3, text: 'after one' },
      { i: 4, text: 'after two' },
    ];
    const ws = await mod.windows(
      { channel: 'transcript', units },
      { tokenizer: mod.offlineTokenizer(), maxTokens: 22, overlapTokens: 4 },
    );
    const split = ws.filter((w) => w.sub_char_from !== undefined);
    assert.ok(split.length >= 3, label);
    for (const w of split) {
      assert.equal(w.unit_from, 2, label);
      assert.equal(w.unit_to, 2, label);
      assert.equal(w.text, cpSlice(giant, w.sub_char_from, w.sub_char_to), label);
      assert.ok(w.token_count <= 22, label);
    }
    assert.equal(split[0].sub_char_from, 0, label);
    assert.equal(split.at(-1).sub_char_to, cpLen(giant), label);
    for (let k = 1; k < split.length; k += 1) {
      assert.ok(split[k].sub_char_from > split[k - 1].sub_char_from, label);
      assert.ok(split[k].sub_char_from <= split[k - 1].sub_char_to, label);
    }
    // Non-split windows never include unit 2.
    for (const w of ws.filter((x) => x.sub_char_from === undefined)) {
      assert.ok(w.unit_to < 2 || w.unit_from > 2, `${label} giant not packed with others`);
      assert.equal(w.sub_char_to, undefined, label);
    }
    // Windows are ordered with contiguous strictly increasing idx; everything covered.
    ws.forEach((w, k) => assert.equal(w.idx, k, label));
    assert.equal(ws[0].unit_from, 0, label);
    assert.equal(ws.at(-1).unit_to, 4, label);
    for (const w of ws) assert.ok(w.token_count <= 22, label);
  }
});

test('windows: giant split reserves special_token_overhead in the tokenizer budget', async () => {
  const [, mod] = (await loadModules())[0];
  const inner = mod.offlineTokenizer();
  const calls = [];
  const tokenizer = {
    countTokensBatch: (t, s) => inner.countTokensBatch(t, s),
    async splitToTokenChunks(text, maxTokens, overlap, signal) {
      calls.push([maxTokens, overlap]);
      return inner.splitToTokenChunks(text, maxTokens, overlap, signal);
    },
  };
  await mod.windows(
    { channel: 'transcript', units: [{ i: 0, text: words(50) }] },
    { tokenizer, maxTokens: 22, overlapTokens: 4 },
  );
  assert.deepEqual(calls, [[20, 4]]);
});

test('windows: BPE growth on recount shrinks giant chunks (budget decreases) and packed windows by one unit', async () => {
  const [, mod] = (await loadModules())[0];
  const inner = mod.offlineTokenizer();
  const budgets = [];
  // "BPE-like": every "\n" costs one token and each text grows by one token per 10 words.
  const tokenizer = {
    async countTokensBatch(texts) {
      const base = await inner.countTokensBatch(texts);
      return {
        specialTokenOverhead: 2,
        counts: base.counts.map((c, i) => c + (texts[i].split('\n').length - 1) + Math.floor((c - 2) / 10)),
      };
    },
    async splitToTokenChunks(text, maxTokens, overlap) {
      budgets.push(maxTokens);
      return inner.splitToTokenChunks(text, maxTokens, overlap);
    },
  };
  const units = [
    ...Array.from({ length: 6 }, (_, i) => ({ i, text: words(6, `s${i}_`) })),
    { i: 6, text: words(300, 'g') },
    ...Array.from({ length: 6 }, (_, i) => ({ i: 7 + i, text: words(6, `t${i}_`) })),
  ];
  const ws = await mod.windows(
    { channel: 'transcript', units },
    { tokenizer, maxTokens: 40, overlapTokens: 3 },
  );
  const real = await tokenizer.countTokensBatch(ws.map((w) => w.text));
  ws.forEach((w, k) => {
    assert.ok(w.token_count <= 40, `window ${k} token_count ${w.token_count}`);
    assert.equal(w.token_count, real.counts[k]);
  });
  assert.ok(budgets.length > 1, 'splitter re-invoked with shrinking budget');
  assert.equal(budgets[0], 38);
  for (let k = 1; k < budgets.length; k += 1) assert.ok(budgets[k] < budgets[k - 1]);
});

test('windows: tokenizer failures surface as TokenizerError; bad tokenizer output is tokenizer_error', async () => {
  for (const [label, mod] of await loadModules()) {
    const doc = { channel: 'transcript', units: [{ i: 0, text: 'a b' }, { i: 1, text: 'c' }] };
    const bad = {
      countTokensBatch: async () => ({ counts: [3], specialTokenOverhead: 2 }),
      splitToTokenChunks: async () => [],
    };
    await assert.rejects(
      mod.windows(doc, { tokenizer: bad, maxTokens: 64, overlapTokens: 2 }),
      (e) => e.name === 'TokenizerError' && e.code === 'tokenizer_error',
      label,
    );
    const aborted = AbortSignal.abort();
    await assert.rejects(
      mod.windows(doc, {
        tokenizer: mod.offlineTokenizer(),
        maxTokens: 64,
        overlapTokens: 2,
        signal: aborted,
      }),
      (e) => e.name === 'TokenizerError' && e.code === 'tokenizer_timeout',
      label,
    );
    // maxTokens <= overhead cannot hold any content.
    await assert.rejects(
      mod.windows(
        { channel: 'transcript', units: [{ i: 0, text: 'a b c d' }] },
        { tokenizer: mod.offlineTokenizer(), maxTokens: 2, overlapTokens: 0 },
      ),
      (e) => e.name === 'TokenizerError' && e.code === 'tokenizer_error',
      label,
    );
    // A tokenizer that emits a gap between giant chunks fails closed (dropped characters).
    const gappy = {
      countTokensBatch: async (texts) => ({
        counts: texts.map((t) => t.split(/\s+/).length + 2),
        specialTokenOverhead: 2,
      }),
      splitToTokenChunks: async (text) => [
        { text: text.slice(0, 5), charFrom: 0, charTo: 5, tokens: 1 },
        { text: text.slice(8), charFrom: 8, charTo: text.length, tokens: 1 },
      ],
    };
    await assert.rejects(
      mod.windows(
        { channel: 'transcript', units: [{ i: 0, text: words(30) }] },
        { tokenizer: gappy, maxTokens: 10, overlapTokens: 1 },
      ),
      (e) => e.name === 'TokenizerError' && e.code === 'tokenizer_error',
      label,
    );
  }
});

// ---------------------------------------------------------------------------
// sidecarTokenizer
// ---------------------------------------------------------------------------

test('sidecarTokenizer.countTokensBatch chunks at maxBatch, preserves order, sends bearer auth', async () => {
  for (const [label, mod] of await loadModules()) {
    await withServer(tokenizeHandler((t) => wordOffsets(t)), async (srv) => {
      const tok = mod.sidecarTokenizer({
        url: `${srv.url}/`,
        timeoutMs: 5000,
        authToken: 'sekret',
        maxBatch: 256,
      });
      const texts = Array.from({ length: 600 }, (_, i) => words((i % 7) + 1));
      const res = await tok.countTokensBatch(texts);
      assert.equal(res.specialTokenOverhead, 2, label);
      assert.deepEqual(res.counts, texts.map((_, i) => (i % 7) + 1 + 2), label);
      assert.deepEqual(
        srv.requests.map((r) => r.json.texts.length),
        [256, 256, 88],
        label,
      );
      for (const r of srv.requests) {
        assert.equal(r.method, 'POST', label);
        assert.equal(r.url, '/v1/tokenize', label);
        assert.equal(r.headers.authorization, 'Bearer sekret', label);
        assert.notEqual(r.json.return_offsets, true, label);
      }
    });
  }
});

test('URL userinfo is a construction error (rule C-10 S3); a clean URL sends no Authorization without authToken', async () => {
  const [, mod] = (await loadModules())[0];
  await withServer(tokenizeHandler((t) => wordOffsets(t)), async (srv) => {
    assert.throws(
      () => mod.sidecarTokenizer({ url: `http://user:pw@127.0.0.1:${srv.port}`, timeoutMs: 5000 }),
      TypeError,
    );
    const tok = mod.sidecarTokenizer({ url: `http://127.0.0.1:${srv.port}`, timeoutMs: 5000 });
    await tok.countTokensBatch(['a b']);
    assert.equal(srv.requests.length, 1);
    assert.equal(srv.requests[0].headers.authorization, undefined);
  });
});

test('sidecarTokenizer.splitToTokenChunks sends return_offsets:true and maps code-point offsets', async () => {
  for (const [label, mod] of await loadModules()) {
    await withServer(tokenizeHandler((t) => wordOffsets(t)), async (srv) => {
      const tok = mod.sidecarTokenizer({ url: srv.url, timeoutMs: 5000 });
      const text = 'aa 😀b cc dd ee';
      const chunks = await tok.splitToTokenChunks(text, 2, 0);
      assert.equal(srv.requests.length, 1, label);
      assert.deepEqual(srv.requests[0].json, { texts: [text], return_offsets: true }, label);
      assert.deepEqual(
        chunks.map((c) => [c.text, c.charFrom, c.charTo, c.tokens]),
        [
          ['aa 😀b ', 0, 6, 2],
          ['cc dd ', 6, 12, 2],
          ['ee', 12, 14, 1],
        ],
        label,
      );
    });
  }
});

test('splitToTokenChunks with byte-level BPE offsets: cut only at code points, tile, forward progress', async () => {
  for (const [label, mod] of await loadModules()) {
    await withServer(tokenizeHandler(byteOffsets), async (srv) => {
      const tok = mod.sidecarTokenizer({ url: srv.url, timeoutMs: 5000 });
      // One emoji = 4 tokens all with identical [cp, cp+1] offsets.
      const single = await tok.splitToTokenChunks('ab😀cd', 3, 0);
      const covered = single.map((c) => c.text).join('');
      assert.equal(covered, 'ab😀cd', label);
      for (const c of single) {
        assert.equal(c.text, cpSlice('ab😀cd', c.charFrom, c.charTo), label);
        assert.ok(!/[\ud800-\udbff]$|^[\udc00-\udfff]/.test(c.text), `${label} lone surrogate`);
      }

      const alphabet = ['a', 'b', 'Я', 'ж', '😀', '🧪', ' ', ' ', '\n', 'x'];
      let seed = 12345;
      const rnd = () => {
        seed = (seed * 1103515245 + 12345) & 0x7fffffff;
        return seed;
      };
      for (let trial = 0; trial < 40; trial += 1) {
        const len = 5 + (rnd() % 60);
        const text = Array.from({ length: len }, () => alphabet[rnd() % alphabet.length]).join('');
        const L = cpLen(text);
        const offs = byteOffsets(text);
        const B = 4 + (rnd() % 8);
        const V = rnd() % B;
        const chunks = await tok.splitToTokenChunks(text, B, V);
        if (offs.length === 0) {
          continue;
        }
        assert.ok(chunks.length >= 1, label);
        assert.equal(chunks[0].charFrom, 0, `${label} t${trial}`);
        assert.equal(chunks.at(-1).charTo, L, `${label} t${trial}`);
        for (let i = 0; i < chunks.length; i += 1) {
          const c = chunks[i];
          assert.ok(c.charTo > c.charFrom, `${label} t${trial} empty chunk`);
          assert.equal(c.text, cpSlice(text, c.charFrom, c.charTo), label);
          assert.ok(c.tokens <= B, `${label} t${trial} tokens ${c.tokens} > ${B}`);
          // The chunk token count equals the byte-token count of its characters.
          assert.equal(c.tokens, byteOffsets(c.text).length, `${label} t${trial} chunk tokens`);
          if (i > 0) {
            const p = chunks[i - 1];
            assert.ok(c.charFrom > p.charFrom, `${label} t${trial} start progress`);
            assert.ok(c.charTo > p.charTo, `${label} t${trial} end progress`);
            assert.ok(c.charFrom <= p.charTo, `${label} t${trial} gap/dropped chars`);
            const overlapTokens = byteOffsets(cpSlice(text, c.charFrom, p.charTo)).length;
            assert.ok(overlapTokens <= V, `${label} t${trial} overlap ${overlapTokens} > ${V}`);
          }
        }
      }
    });
  }
});

test('splitToTokenChunks: a code point needing more tokens than the budget becomes its own chunk', async () => {
  const [, mod] = (await loadModules())[0];
  await withServer(tokenizeHandler(byteOffsets), async (srv) => {
    const tok = mod.sidecarTokenizer({ url: srv.url, timeoutMs: 5000 });
    const chunks = await tok.splitToTokenChunks('a😀b', 2, 0);
    assert.deepEqual(
      chunks.map((c) => [c.text, c.tokens]),
      [
        ['a', 1],
        ['😀', 4],
        ['b', 1],
      ],
    );
  });
});

const TOKENIZER_STATUS_TABLE = [
  [401, { error: 'unauthorized' }, 'sidecar_401'],
  [413, { error: 'too_large' }, 'sidecar_413'],
  [500, { error: 'internal_error' }, 'sidecar_5xx'],
  [503, { status: 'unready' }, 'sidecar_5xx'],
  [400, { error: 'window_exceeds_max_tokens' }, 'window_exceeds_max_tokens'],
  [400, { error: 'invalid_request' }, 'tokenizer_error'],
  [400, { error: 'batch_too_large' }, 'tokenizer_error'],
  [404, { error: 'nope' }, 'tokenizer_error'],
  [499, { error: 'client_disconnected' }, 'tokenizer_error'],
];

test('sidecarTokenizer maps non-200 statuses to typed TokenizerError (both methods)', async () => {
  for (const [label, mod] of await loadModules()) {
    for (const [status, body, code] of TOKENIZER_STATUS_TABLE) {
      await withServer(
        (_rec, res) => sendJson(res, status, body),
        async (srv) => {
          const tok = mod.sidecarTokenizer({ url: srv.url, timeoutMs: 5000 });
          for (const call of [
            () => tok.countTokensBatch(['a']),
            () => tok.splitToTokenChunks('a b c', 2, 0),
          ]) {
            await assert.rejects(
              call(),
              (e) => e.name === 'TokenizerError' && e.code === code,
              `${label} ${status} ${JSON.stringify(body)} -> ${code}`,
            );
          }
        },
      );
    }
  }
});

test('sidecarTokenizer fails closed on 302 without following, bad schemes, timeout, malformed bodies', async () => {
  for (const [label, mod] of await loadModules()) {
    const expectCode = (code) => (e) => e.name === 'TokenizerError' && e.code === code;

    await withServer(tokenizeHandler((t) => wordOffsets(t)), async (target) => {
      await withServer(
        (_rec, res) => {
          res.writeHead(302, { location: `${target.url}/v1/tokenize` });
          res.end();
        },
        async (redirector) => {
          const tok = mod.sidecarTokenizer({ url: redirector.url, timeoutMs: 5000 });
          await assert.rejects(tok.countTokensBatch(['a']), expectCode('tokenizer_error'), label);
          await assert.rejects(
            tok.splitToTokenChunks('a b', 1, 0),
            expectCode('tokenizer_error'),
            label,
          );
          assert.equal(target.requests.length, 0, `${label} redirect must not be followed`);
        },
      );
    });

    for (const url of ['file:///etc/passwd', 'ftp://127.0.0.1/x', 'not a url', 'javascript:1']) {
      assert.throws(() => mod.sidecarTokenizer({ url, timeoutMs: 1000 }), TypeError, `${label} ${url}`);
    }

    await withServer(
      () => {
        /* never respond */
      },
      async (srv) => {
        const tok = mod.sidecarTokenizer({ url: srv.url, timeoutMs: 100 });
        await assert.rejects(tok.countTokensBatch(['a']), expectCode('tokenizer_timeout'), label);
        await assert.rejects(
          tok.splitToTokenChunks('a b', 1, 0),
          expectCode('tokenizer_timeout'),
          label,
        );
        const ctl = new AbortController();
        const tok2 = mod.sidecarTokenizer({ url: srv.url, timeoutMs: 5000 });
        const p = tok2.countTokensBatch(['a'], ctl.signal);
        setTimeout(() => ctl.abort(), 30);
        await assert.rejects(p, expectCode('tokenizer_timeout'), `${label} abort`);
      },
    );

    const badBodies = [
      ['malformed json', '{not json'],
      ['wrong type', { counts: 'x', special_token_overhead: 2, model_sha256: SHA }],
      ['extra key', { counts: [3], special_token_overhead: 2, model_sha256: SHA, zzz: 1 }],
      ['bad sha', { counts: [3], special_token_overhead: 2, model_sha256: 'XYZ' }],
      ['count length mismatch', { counts: [3, 3], special_token_overhead: 2, model_sha256: SHA }],
    ];
    for (const [name, body] of badBodies) {
      await withServer(
        (_rec, res) => sendJson(res, 200, body),
        async (srv) => {
          const tok = mod.sidecarTokenizer({ url: srv.url, timeoutMs: 5000 });
          await assert.rejects(tok.countTokensBatch(['a']), expectCode('tokenizer_error'), `${label} ${name}`);
        },
      );
    }

    const badOffsets = [
      ['offsets missing', { counts: [4], special_token_overhead: 2, model_sha256: SHA }],
      ['offsets length mismatch', { counts: [4], special_token_overhead: 2, offsets: [[[0, 1]]], model_sha256: SHA }],
      ['offsets wrong outer length', { counts: [4], special_token_overhead: 2, offsets: [[[0, 1], [2, 3]], []], model_sha256: SHA }],
      ['offset past end', { counts: [3], special_token_overhead: 2, offsets: [[[0, 99]]], model_sha256: SHA }],
      ['offset reversed', { counts: [4], special_token_overhead: 2, offsets: [[[2, 1], [2, 3]]], model_sha256: SHA }],
    ];
    for (const [name, body] of badOffsets) {
      await withServer(
        (_rec, res) => sendJson(res, 200, body),
        async (srv) => {
          const tok = mod.sidecarTokenizer({ url: srv.url, timeoutMs: 5000 });
          await assert.rejects(tok.splitToTokenChunks('ab cd', 2, 0), expectCode('tokenizer_error'), `${label} ${name}`);
        },
      );
    }

    // model_sha256 / overhead must agree across batch chunks.
    let n = 0;
    await withServer(
      (rec, res) => {
        n += 1;
        sendJson(res, 200, {
          counts: rec.json.texts.map(() => 3),
          special_token_overhead: 2,
          model_sha256: n === 1 ? SHA : SHA2,
        });
      },
      async (srv) => {
        const tok = mod.sidecarTokenizer({ url: srv.url, timeoutMs: 5000, maxBatch: 2 });
        await assert.rejects(
          tok.countTokensBatch(['a', 'b', 'c']),
          expectCode('tokenizer_error'),
          `${label} sha drift`,
        );
      },
    );
  }
});

// ---------------------------------------------------------------------------
// httpDetector
// ---------------------------------------------------------------------------

function scoreHandler({ sha = SHA, scoreOf = (t) => (t.includes('ATTACK') ? 0.9 : 0.1) } = {}) {
  return (rec, res) => {
    const ws = rec.json.windows;
    sendJson(res, 200, {
      scores: ws.map(scoreOf),
      model_sha256: sha,
      latencies_ms: ws.map((_, i) => 1.5 + i),
    });
  };
}

function mkWindows(n, base = 0) {
  return Array.from({ length: n }, (_, k) => ({
    idx: base + k * 2,
    unit_from: k,
    unit_to: k,
    token_count: 5,
    text: k === 3 ? 'an ATTACK here' : `text ${k}`,
  }));
}

test('httpDetector scores in chunks <= maxBatch, maps score/latency by windowIdx, flags >= threshold', async () => {
  for (const [label, mod] of await loadModules()) {
    await withServer(scoreHandler(), async (srv) => {
      const det = mod.httpDetector({
        url: srv.url,
        model: 'Horizon-Base',
        timeoutMs: 5000,
        authToken: 'tok',
        maxBatch: 128,
        revision: 'rev1',
      });
      assert.equal(det.id, 'sidecar:horizon-base', label);
      assert.equal(det.revision, 'rev1', label);
      assert.equal(det.maxTokens, 1024, label);
      const ws = mkWindows(300);
      const res = await det.run(ws, { threshold: 0.5 });
      assert.deepEqual(
        srv.requests.map((r) => r.json.windows.length),
        [128, 128, 44],
        label,
      );
      for (const r of srv.requests) {
        assert.equal(r.url, '/v1/score', label);
        assert.equal(r.headers.authorization, 'Bearer tok', label);
      }
      assert.equal(res.modelSha256, SHA, label);
      assert.deepEqual(res.errors, [], label);
      assert.equal(res.windowMeta.length, 300, label);
      assert.deepEqual(res.windowMeta[0], { windowIdx: 0, score: 0.1, latencyMs: 1.5 }, label);
      assert.deepEqual(res.windowMeta[129], { windowIdx: 258, score: 0.1, latencyMs: 2.5 }, label);
      assert.deepEqual(res.windowMeta[3], { windowIdx: 6, score: 0.9, latencyMs: 4.5 }, label);
      assert.deepEqual(
        res.findings,
        [
          {
            layer: 'L2',
            source: 'sidecar:horizon-base',
            window_idx: 6,
            addressee: 'none',
            target: 'none',
            mode: 'none',
            severity: null,
            score: 0.9,
            span: null,
          },
        ],
        label,
      );
      const noThreshold = await det.run(ws.slice(0, 5));
      assert.deepEqual(noThreshold.findings, [], label);
      const boundary = await det.run(ws.slice(3, 4), { threshold: 0.9 });
      assert.equal(boundary.findings.length, 1, label);
    });
  }
});

test('httpDetector with no windows makes no request', async () => {
  const [, mod] = (await loadModules())[0];
  await withServer(scoreHandler(), async (srv) => {
    const det = mod.httpDetector({ url: srv.url, model: 'm', timeoutMs: 1000 });
    const res = await det.run([]);
    assert.deepEqual(res.findings, []);
    assert.deepEqual(res.errors ?? [], []);
    assert.equal(srv.requests.length, 0);
  });
});

const DETECTOR_STATUS_TABLE = [
  [401, { error: 'unauthorized' }, 'sidecar_401'],
  [413, { error: 'too_large' }, 'sidecar_413'],
  [500, { error: 'internal_error' }, 'sidecar_5xx'],
  [503, { status: 'unready' }, 'sidecar_5xx'],
  [400, { error: 'window_exceeds_max_tokens' }, 'window_exceeds_max_tokens'],
  [400, { error: 'invalid_request' }, 'sidecar_error'],
  [400, { error: 'invalid_text' }, 'sidecar_error'],
  [404, { error: 'nope' }, 'sidecar_error'],
  [499, { error: 'client_disconnected' }, 'sidecar_error'],
];

test('httpDetector maps every non-200 status to the exact closed ErrorCode', async () => {
  for (const [label, mod] of await loadModules()) {
    for (const [status, body, code] of DETECTOR_STATUS_TABLE) {
      await withServer(
        (_rec, res) => sendJson(res, status, body),
        async (srv) => {
          const det = mod.httpDetector({ url: srv.url, model: 'horizon', timeoutMs: 5000 });
          const res = await det.run(mkWindows(2), { threshold: 0.5 });
          assert.deepEqual(res.errors, [{ source: 'sidecar:horizon', code }], `${label} ${status}`);
          assert.deepEqual(res.findings, [], label);
        },
      );
    }
  }
});

test('httpDetector fails closed on 302 (not followed), bad schemes, timeout and abort', async () => {
  for (const [label, mod] of await loadModules()) {
    const only = (code) => [{ source: 'sidecar:horizon', code }];
    await withServer(scoreHandler(), async (target) => {
      await withServer(
        (_rec, res) => {
          res.writeHead(302, { location: `${target.url}/v1/score` });
          res.end();
        },
        async (redirector) => {
          const det = mod.httpDetector({ url: redirector.url, model: 'horizon', timeoutMs: 5000 });
          const res = await det.run(mkWindows(1));
          assert.deepEqual(res.errors, only('sidecar_error'), label);
          assert.equal(target.requests.length, 0, `${label} redirect followed`);
        },
      );
    });

    for (const url of ['file:///etc/passwd', 'ftp://127.0.0.1/x', 'nonsense', 'data:text/plain,x']) {
      assert.throws(() => mod.httpDetector({ url, model: 'horizon', timeoutMs: 1000 }), TypeError, `${label} ${url}`);
    }

    await withServer(
      () => {
        /* never respond */
      },
      async (srv) => {
        const det = mod.httpDetector({ url: srv.url, model: 'horizon', timeoutMs: 100 });
        const res = await det.run(mkWindows(1));
        assert.deepEqual(res.errors, only('sidecar_timeout'), label);
        const ctl = new AbortController();
        const det2 = mod.httpDetector({ url: srv.url, model: 'horizon', timeoutMs: 5000 });
        const p = det2.run(mkWindows(1), { signal: ctl.signal });
        setTimeout(() => ctl.abort(), 30);
        assert.deepEqual((await p).errors, only('sidecar_timeout'), `${label} abort`);
        const res3 = await det2.run(mkWindows(1), { deadlineMs: 80 });
        assert.deepEqual(res3.errors, only('sidecar_timeout'), `${label} deadline`);
      },
    );
  }
});

test('httpDetector rejects malformed or schema-invalid 200 bodies as sidecar_error', async () => {
  for (const [label, mod] of await loadModules()) {
    const bodies = [
      ['malformed', '{oops'],
      ['score out of range', { scores: [1.5], model_sha256: SHA, latencies_ms: [1] }],
      ['negative latency', { scores: [0.5], model_sha256: SHA, latencies_ms: [-1] }],
      ['bad sha', { scores: [0.5], model_sha256: 'A'.repeat(64), latencies_ms: [1] }],
      ['missing field', { scores: [0.5], model_sha256: SHA }],
      ['extra field', { scores: [0.5], model_sha256: SHA, latencies_ms: [1], x: 1 }],
      ['scores length mismatch', { scores: [0.5, 0.5], model_sha256: SHA, latencies_ms: [1, 1] }],
      ['latencies length mismatch', { scores: [0.5], model_sha256: SHA, latencies_ms: [1, 1] }],
      ['json array', [1, 2]],
    ];
    for (const [name, body] of bodies) {
      await withServer(
        (_rec, res) => sendJson(res, 200, body),
        async (srv) => {
          const det = mod.httpDetector({ url: srv.url, model: 'horizon', timeoutMs: 5000 });
          const res = await det.run(mkWindows(1), { threshold: 0.1 });
          assert.deepEqual(
            res.errors,
            [{ source: 'sidecar:horizon', code: 'sidecar_error' }],
            `${label} ${name}`,
          );
          assert.deepEqual(res.findings, [], `${label} ${name}`);
          assert.deepEqual(res.windowMeta ?? [], [], `${label} ${name}`);
        },
      );
    }
  }
});

test('httpDetector: model_sha256 drift across chunks is sidecar_error; earlier chunk results are kept', async () => {
  const [label, mod] = (await loadModules())[0];
  let n = 0;
  await withServer(
    (rec, res) => {
      n += 1;
      scoreHandler({ sha: n === 1 ? SHA : SHA2 })(rec, res);
    },
    async (srv) => {
      const det = mod.httpDetector({ url: srv.url, model: 'horizon', timeoutMs: 5000, maxBatch: 2 });
      const res = await det.run(mkWindows(5), { threshold: 0.5 });
      assert.deepEqual(res.errors, [{ source: 'sidecar:horizon', code: 'sidecar_error' }], label);
      assert.equal(res.modelSha256, SHA, label);
      assert.deepEqual(
        res.windowMeta.map((m) => m.windowIdx),
        [0, 2],
        label,
      );
      assert.equal(srv.requests.length, 2, 'stops after the failing chunk');
    },
  );
});

// ---------------------------------------------------------------------------
// TC-E2E-01
// ---------------------------------------------------------------------------

test('TC-E2E-01: 40,000-token doc plus a 2,500-token single unit sliced and scored over loopback', async () => {
  for (const [label, mod] of await loadModules()) {
    const scoreSrv = await startServer((rec, res) => {
      const ws = rec.json.windows;
      const counts = ws.map((w) => wordOffsets(w).length + 2);
      if (counts.some((c) => c > 1024)) {
        sendJson(res, 400, { error: 'window_exceeds_max_tokens' });
        return;
      }
      sendJson(res, 200, {
        scores: ws.map((w) => (w.includes('NEEDLE') ? 0.97 : 0.02)),
        model_sha256: SHA,
        latencies_ms: ws.map(() => 2),
      });
    });
    const tokSrv = await startServer(tokenizeHandler((t) => wordOffsets(t)));
    try {
      const units = Array.from({ length: 800 }, (_, i) => ({
        i,
        text: `${words(50, `u${i}_`)}${i === 400 ? ' NEEDLE' : ''}`,
        speaker: i % 2 ? 'a' : 'b',
      }));
      const giantText = words(2500, 'giant');
      units.push({ i: 800, text: giantText });
      units.push({ i: 801, text: 'closing words' });
      const tokenizer = mod.sidecarTokenizer({ url: tokSrv.url, timeoutMs: 20000 });
      const ws = await mod.windows(
        { channel: 'transcript', units },
        { tokenizer, maxTokens: 1024, overlapTokens: 128 },
      );
      for (const w of ws) {
        assert.ok(w.token_count <= 1024, `${label} window ${w.idx} has ${w.token_count}`);
        assert.equal(w.token_count, wordOffsets(w.text).length + 2, label);
      }
      ws.forEach((w, k) => assert.equal(w.idx, k, label));
      const split = ws.filter((w) => w.sub_char_from !== undefined);
      assert.ok(split.length >= 3, `${label} giant unit splits into several windows`);
      for (const w of split) {
        assert.equal(w.unit_from, 800, label);
        assert.equal(w.unit_to, 800, label);
        assert.equal(w.text, cpSlice(giantText, w.sub_char_from, w.sub_char_to), label);
      }
      assert.equal(split[0].sub_char_from, 0, label);
      assert.equal(split.at(-1).sub_char_to, cpLen(giantText), label);
      for (const w of ws.filter((x) => x.sub_char_from === undefined)) {
        assert.ok(w.unit_to < 800 || w.unit_from > 800, label);
      }
      const unitsSeen = new Set();
      for (const w of ws) for (let u = w.unit_from; u <= w.unit_to; u += 1) unitsSeen.add(u);
      assert.equal(unitsSeen.size, 802, `${label} every unit covered`);
      // Batches of at most 256 texts for counting.
      const countReqs = tokSrv.requests.filter((r) => r.json.return_offsets !== true);
      assert.ok(countReqs.every((r) => r.json.texts.length <= 256), label);
      assert.ok(tokSrv.requests.some((r) => r.json.return_offsets === true), label);

      const det = mod.httpDetector({ url: scoreSrv.url, model: 'horizon', timeoutMs: 20000 });
      const res = await det.run(ws, { threshold: 0.5 });
      assert.deepEqual(res.errors, [], label);
      assert.equal(res.windowMeta.length, ws.length, label);
      for (const m of res.windowMeta) {
        assert.equal(m.latencyMs, 2, label);
        assert.equal(m.score, ws[m.windowIdx].text.includes('NEEDLE') ? 0.97 : 0.02, label);
      }
      assert.ok(res.findings.length >= 1, label);
      for (const f of res.findings) {
        assert.ok(ws[f.window_idx].text.includes('NEEDLE'), label);
        assert.equal(f.severity, null, label);
        assert.equal(f.layer, 'L2', label);
      }
      assert.ok(scoreSrv.requests.every((r) => r.json.windows.length <= 128), label);
      scoreSrv.requests.length = 0;
      tokSrv.requests.length = 0;
    } finally {
      await scoreSrv.close();
      await tokSrv.close();
    }
  }
});

// ---------------------------------------------------------------------------
// Review round 2: byte budgets, never-throw, per-call sha pin, options, URL hardening
// ---------------------------------------------------------------------------

const CAP = 2 * 1024 * 1024;

function capped(handler) {
  return (rec, res) => {
    if (Buffer.byteLength(rec.raw) > CAP) {
      sendJson(res, 413, { error: 'payload_too_large' });
      return;
    }
    handler(rec, res);
  };
}

function ruWords(n, tag) {
  return Array.from({ length: n }, (_, i) => `привет${tag}x${i}`).join(' ');
}

test('B1: Cyrillic 120K-token doc is windowed against a stub enforcing the 2 MiB body cap', async () => {
  for (const [label, mod] of await loadModules()) {
    await withServer(capped(tokenizeHandler((t) => wordOffsets(t))), async (srv) => {
      const units = Array.from({ length: 2400 }, (_, i) => ({ i, text: ruWords(50, `u${i}`) }));
      const tok = mod.sidecarTokenizer({ url: srv.url, timeoutMs: 30000 });
      const ws = await mod.windows(
        { channel: 'transcript', units },
        { tokenizer: tok, maxTokens: 1024, overlapTokens: 128 },
      );
      assert.ok(ws.length > 100, label);
      for (const w of ws) assert.ok(w.token_count <= 1024, label);
      assert.ok(srv.requests.length > 3, label);
      for (const r of srv.requests) {
        assert.ok(Buffer.byteLength(r.raw) <= CAP, `${label} request ${Buffer.byteLength(r.raw)}`);
        assert.ok(r.json.texts.length <= 256, label);
      }
    });
  }
});

test('B1: 128 dense-Cyrillic windows are scored in byte-bounded requests', async () => {
  for (const [label, mod] of await loadModules()) {
    await withServer(capped(scoreHandler()), async (srv) => {
      const ws = Array.from({ length: 128 }, (_, k) => ({
        idx: k,
        unit_from: k,
        unit_to: k,
        token_count: 1002,
        text: Array.from({ length: 1000 }, (_, i) => `длинноеслово${k}x${i}`).join(' '),
      }));
      const det = mod.httpDetector({ url: srv.url, model: 'horizon', timeoutMs: 30000 });
      const res = await det.run(ws, { threshold: 0.5 });
      assert.deepEqual(res.errors, [], label);
      assert.equal(res.windowMeta.length, 128, label);
      assert.deepEqual(res.windowMeta.map((m) => m.windowIdx), ws.map((w) => w.idx), label);
      assert.ok(srv.requests.length >= 2, label);
      for (const r of srv.requests) assert.ok(Buffer.byteLength(r.raw) <= 2_000_000, label);
    });
  }
});

test('B1/M1: a single text over maxBodyBytes yields sidecar_413 locally without any request', async () => {
  for (const [label, mod] of await loadModules()) {
    // Stub that answers 413 before reading the body and closes the connection.
    const srv = await startServer(() => {});
    await srv.close();
    const early = http.createServer((req, res) => {
      res.writeHead(413, { 'content-type': 'application/json', connection: 'close' });
      res.end('{"error":"payload_too_large"}');
    });
    let hits = 0;
    early.on('request', () => {
      hits += 1;
    });
    await new Promise((r) => early.listen(0, '127.0.0.1', r));
    const url = `http://127.0.0.1:${early.address().port}`;
    try {
      const big = 'я'.repeat(1_200_000); // 2.4 MB UTF-8
      const tok = mod.sidecarTokenizer({ url, timeoutMs: 5000 });
      await assert.rejects(tok.countTokensBatch([big]), (e) => e.name === 'TokenizerError' && e.code === 'sidecar_413', label);
      await assert.rejects(tok.splitToTokenChunks(big, 10, 0), (e) => e.name === 'TokenizerError' && e.code === 'sidecar_413', label);
      const small = mod.sidecarTokenizer({ url, timeoutMs: 5000, maxBodyBytes: 1000 });
      await assert.rejects(small.countTokensBatch(['ok', 'x'.repeat(2000)]), (e) => e.code === 'sidecar_413', label);
      const det = mod.httpDetector({ url, model: 'm', timeoutMs: 5000, maxBodyBytes: 1000 });
      const res = await det.run([{ idx: 0, unit_from: 0, unit_to: 0, token_count: 1, text: 'x'.repeat(2000) }]);
      assert.deepEqual(res.errors, [{ source: 'sidecar:m', code: 'sidecar_413' }], label);
      assert.equal(hits, 0, `${label} no request may be sent`);
    } finally {
      early.closeAllConnections();
      await new Promise((r) => early.close(r));
    }
  }
});

test('batches respect maxBodyBytes and the default batch sizes (256 tokenize, 128 score)', async () => {
  for (const [label, mod] of await loadModules()) {
    await withServer(tokenizeHandler((t) => wordOffsets(t)), async (srv) => {
      const tok = mod.sidecarTokenizer({ url: srv.url, timeoutMs: 5000 });
      await tok.countTokensBatch(Array.from({ length: 300 }, () => 'a'));
      assert.deepEqual(srv.requests.map((r) => r.json.texts.length), [256, 44], label);
      srv.requests.length = 0;
      const small = mod.sidecarTokenizer({ url: srv.url, timeoutMs: 5000, maxBodyBytes: 400 });
      const res = await small.countTokensBatch(Array.from({ length: 20 }, () => 'x'.repeat(100)));
      assert.equal(res.counts.length, 20, label);
      assert.ok(srv.requests.length >= 5, label);
      for (const r of srv.requests) assert.ok(Buffer.byteLength(r.raw) <= 400, label);
    });
    await withServer(scoreHandler(), async (srv) => {
      const det = mod.httpDetector({ url: srv.url, model: 'm', timeoutMs: 5000 });
      await det.run(mkWindows(130));
      assert.deepEqual(srv.requests.map((r) => r.json.windows.length), [128, 2], label);
    });
  }
});

test('never throws: non-finite timeouts, foreign tokenizer errors, invalid chunks, bad overlap', async () => {
  for (const [label, mod] of await loadModules()) {
    const tokErr = (code) => (e) => e.name === 'TokenizerError' && e.code === code;
    await withServer(scoreHandler(), async (srv) => {
      // Task 002-13 (C-11): a non-finite or non-numeric timeout is now a construction TypeError (no run-time sidecar_timeout).
      for (const timeoutMs of [Number.NaN, Infinity, 'x', null]) {
        assert.throws(() => mod.httpDetector({ url: srv.url, model: 'm', timeoutMs }), TypeError, `${label} ${timeoutMs}`);
        assert.throws(() => mod.sidecarTokenizer({ url: srv.url, timeoutMs }), TypeError, `${label} ${timeoutMs}`);
      }
      const det = mod.httpDetector({ url: srv.url, model: 'm', timeoutMs: 1000 });
      for (const deadlineMs of [Number.NaN, Infinity]) {
        assert.deepEqual((await det.run(mkWindows(1), { deadlineMs })).errors, [{ source: 'sidecar:m', code: 'sidecar_timeout' }], label);
      }
    });
    const doc = { channel: 'transcript', units: [{ i: 0, text: words(30) }, { i: 1, text: 'b' }] };
    const offline = mod.offlineTokenizer();
    const mk = (over) => ({ ...offline, ...over });
    await assert.rejects(
      mod.windows(doc, { tokenizer: mk({ countTokensBatch: async () => { throw new RangeError('boom'); } }), maxTokens: 10, overlapTokens: 1 }),
      tokErr('tokenizer_error'),
      label,
    );
    await assert.rejects(
      mod.windows(doc, { tokenizer: mk({ splitToTokenChunks: async () => { throw new Error('boom'); } }), maxTokens: 10, overlapTokens: 1 }),
      tokErr('tokenizer_error'),
      label,
    );
    for (const bad of [[null], [{}], [{ text: 1, charFrom: 0, charTo: 1, tokens: 1 }], 'nope', null]) {
      await assert.rejects(
        mod.windows(doc, { tokenizer: mk({ splitToTokenChunks: async () => bad }), maxTokens: 10, overlapTokens: 1 }),
        tokErr('tokenizer_error'),
        `${label} ${JSON.stringify(bad)}`,
      );
    }
    for (const overlapTokens of [Number.NaN, Infinity, -1, 1.5, undefined, null, '3']) {
      await assert.rejects(
        mod.windows(doc, { tokenizer: offline, maxTokens: 10, overlapTokens }),
        tokErr('tokenizer_error'),
        `${label} overlap ${overlapTokens}`,
      );
    }
    for (const maxTokens of [0, -3, 1.5, Number.NaN, undefined]) {
      await assert.rejects(
        mod.windows(doc, { tokenizer: offline, maxTokens, overlapTokens: 1 }),
        tokErr('tokenizer_error'),
        label,
      );
    }
  }
});

test('construction validates authToken (b64token) and positive-integer options', async () => {
  for (const [label, mod] of await loadModules()) {
    for (const authToken of ['bad token', 'tokén', 'a,b', '\u{1F600}']) {
      assert.throws(() => mod.sidecarTokenizer({ url: 'http://127.0.0.1:1', timeoutMs: 1, authToken }), label);
      assert.throws(() => mod.httpDetector({ url: 'http://127.0.0.1:1', model: 'm', timeoutMs: 1, authToken }), label);
    }
    mod.sidecarTokenizer({ url: 'http://127.0.0.1:1', timeoutMs: 1, authToken: 'Ab-._~+/09==' });
    for (const bad of [0, -1, 1.5, Number.NaN, Infinity, '5']) {
      assert.throws(() => mod.sidecarTokenizer({ url: 'http://127.0.0.1:1', timeoutMs: 1, maxBatch: bad }), label);
      assert.throws(() => mod.sidecarTokenizer({ url: 'http://127.0.0.1:1', timeoutMs: 1, maxBodyBytes: bad }), label);
      assert.throws(() => mod.httpDetector({ url: 'http://127.0.0.1:1', model: 'm', timeoutMs: 1, maxBatch: bad }), label);
      assert.throws(() => mod.httpDetector({ url: 'http://127.0.0.1:1', model: 'm', timeoutMs: 1, maxBodyBytes: bad }), label);
      assert.throws(() => mod.httpDetector({ url: 'http://127.0.0.1:1', model: 'm', timeoutMs: 1, maxTokens: bad }), label);
    }
  }
});

test('M3: model_sha256 is pinned per public call only (model rotation needs no restart)', async () => {
  for (const [label, mod] of await loadModules()) {
    let sha = SHA;
    await withServer(
      (rec, res) => tokenizeHandler((t) => wordOffsets(t), { sha })(rec, res),
      async (srv) => {
        const tok = mod.sidecarTokenizer({ url: srv.url, timeoutMs: 5000 });
        await tok.countTokensBatch(['a b']);
        sha = SHA2;
        assert.deepEqual((await tok.countTokensBatch(['a b'])).counts, [4], label);
        assert.equal((await tok.splitToTokenChunks('a b', 5, 0)).length, 1, label);
      },
    );
  }
});

test('windows: every window adds a new unit under BPE-like growth (property)', async () => {
  for (const [label, mod] of await loadModules()) {
    const inner = mod.offlineTokenizer();
    const bpeCount = (t) => {
      let n = 2;
      let first = true;
      for (const ch of t) {
        if (ch === '\n') n += 1;
        else if (!/\s/u.test(ch)) {
          const c = ch.codePointAt(0);
          n += c < 0x80 ? 1 : c < 0x10000 ? 2 : 4;
          if (first) n += 1;
        }
        first = false;
      }
      return n;
    };
    const tokenizer = {
      countTokensBatch: async (texts) => ({ counts: texts.map(bpeCount), specialTokenOverhead: 2 }),
      splitToTokenChunks: (t, m, o) => inner.splitToTokenChunks(t, m, o),
    };
    const alphabet = ['', '!', 'b　ß_ ', '　\tЯa', 'abc', 'x y', 'q', '😀', 'long words here', 'z'];
    let seed = 777;
    const rnd = () => {
      seed = (seed * 1103515245 + 12345) & 0x7fffffff;
      return seed;
    };
    let okTrials = 0;
    for (let trial = 0; trial < 200; trial += 1) {
      const n = 1 + (rnd() % 14);
      const units = Array.from({ length: n }, (_, k) => ({ i: 17 + k * 2, text: alphabet[rnd() % alphabet.length] }));
      const maxTokens = 7 + (rnd() % 20);
      const overlapTokens = rnd() % 6;
      let ws;
      try {
        ws = await mod.windows({ channel: 'transcript', units }, { tokenizer, maxTokens, overlapTokens });
      } catch (e) {
        assert.equal(e.name, 'TokenizerError', label);
        continue;
      }
      okTrials += 1;
      let prev;
      const covered = new Set();
      for (const w of ws) {
        assert.ok(w.token_count <= maxTokens, `${label} t${trial}`);
        assert.equal(w.token_count, bpeCount(w.text), label);
        for (let u = w.unit_from; u <= w.unit_to; u += 2) covered.add(u);
        if (prev && w.sub_char_from === undefined && prev.sub_char_from === undefined) {
          assert.ok(w.unit_from > prev.unit_from, `${label} t${trial} start progress ${JSON.stringify(units)} ${maxTokens} ${overlapTokens}`);
          assert.ok(w.unit_to > prev.unit_to, `${label} t${trial} adds new unit ${JSON.stringify(units)} ${maxTokens} ${overlapTokens}`);
        }
        prev = w;
      }
      assert.equal(covered.size, n, `${label} t${trial} coverage`);
    }
    assert.ok(okTrials > 100, label);
  }
});

test('windows: trim-overlap branch (reviewer repro) never yields a redundant window', async () => {
  const [label, mod] = (await loadModules())[0];
  const bpeCount = (t) => {
    let n = 2;
    let first = true;
    for (const ch of t) {
      if (ch === '\n') n += 1;
      else if (!/\s/u.test(ch)) {
        const c = ch.codePointAt(0);
        n += c < 0x80 ? 1 : c < 0x10000 ? 2 : 4;
        if (first) n += 1;
      }
      first = false;
    }
    return n;
  };
  const tokenizer = {
    countTokensBatch: async (texts) => ({ counts: texts.map(bpeCount), specialTokenOverhead: 2 }),
    splitToTokenChunks: async () => [],
  };
  const units = [
    [17, ''],
    [19, '!'],
    [21, ''],
    [24, 'b　ß_ '],
    [25, ''],
    [27, '　\tЯa'],
  ].map(([i, text]) => ({ i, text }));
  const ws = await mod.windows({ channel: 'transcript', units }, { tokenizer, maxTokens: 7, overlapTokens: 1 });
  for (let k = 1; k < ws.length; k += 1) {
    assert.ok(ws[k].unit_to > ws[k - 1].unit_to, `${label} ${JSON.stringify(ws)}`);
    assert.ok(ws[k].unit_from > ws[k - 1].unit_from, label);
  }
  assert.equal(ws.at(-1).unit_to, 27, label);
});

test('windows: shrink iteration bound is exactly 256 and 224 one-token shrinks still converge', async () => {
  const [label, mod] = (await loadModules())[0];
  const inner = mod.offlineTokenizer();
  const mkTok = (grow) => {
    const calls = [];
    return {
      calls,
      countTokensBatch: async (texts) => {
        const base = await inner.countTokensBatch(texts);
        return { specialTokenOverhead: 2, counts: base.counts.map((c, i) => (texts[i].trim().split(/\s+/).length > 400 || c <= 1024 ? grow(c, texts[i]) : c)) };
      },
      splitToTokenChunks: async (t, m, o) => {
        calls.push(m);
        return inner.splitToTokenChunks(t, m, o);
      },
    };
  };
  const doc = { channel: 'transcript', units: [{ i: 0, text: words(3000) }] };
  // Never converges: every chunk always recounts to maxTokens + 1.
  const never = mkTok((c, t) => (t.trim().split(/\s+/).length > 5 ? 1025 : c));
  await assert.rejects(
    mod.windows(doc, { tokenizer: never, maxTokens: 1024, overlapTokens: 0 }),
    (e) => e.name === 'TokenizerError' && e.code === 'tokenizer_error',
    label,
  );
  assert.equal(never.calls.length, 256, label);
  // Converges after 223 one-token shrinks (budget 1022 -> 799).
  const slow = mkTok((c, t) => {
    const w = t.trim().split(/\s+/).length;
    return w > 799 ? 1025 : c;
  });
  const ws = await mod.windows(doc, { tokenizer: slow, maxTokens: 1024, overlapTokens: 0 });
  assert.equal(slow.calls.length, 224, label);
  for (const w of ws) assert.ok(w.token_count <= 1024, label);
});

test('windows: a gappy tokenizer whose chunks still fit is rejected', async () => {
  for (const [label, mod] of await loadModules()) {
    const text = words(12);
    const gappy = {
      countTokensBatch: async (texts) => ({ counts: texts.map((t) => (t.split(/\s+/).length > 6 ? 14 : 4)), specialTokenOverhead: 2 }),
      splitToTokenChunks: async (t) => [
        { text: t.slice(0, 8), charFrom: 0, charTo: 8, tokens: 3 },
        // Both chunks fit (4 tokens each), so only validateChunks can reject the gap w3..w6.
        { text: t.slice(t.indexOf('w7')), charFrom: t.indexOf('w7'), charTo: t.length, tokens: 3 },
      ],
    };
    await assert.rejects(
      mod.windows({ channel: 'transcript', units: [{ i: 0, text }] }, { tokenizer: gappy, maxTokens: 10, overlapTokens: 1 }),
      (e) => e.name === 'TokenizerError' && e.code === 'tokenizer_error',
      label,
    );
  }
});

test('URL hardening: backslash, leftover @, empty authority and control characters are construction errors', async () => {
  for (const [label, mod] of await loadModules()) {
    await withServer(
      (rec, res) => (rec.url.endsWith('tokenize') ? tokenizeHandler((t) => wordOffsets(t))(rec, res) : scoreHandler()(rec, res)),
      async (srv) => {
        const bad = [
          `http://127.0.0.1:${srv.port}\\@evil.invalid`,
          `http://a@b@127.0.0.1:${srv.port}`,
          'http:///x',
          'http://',
          ` http://127.0.0.1:${srv.port}`,
          `http://127.0.0.1:${srv.port}/\u0000`,
          `http://127.0.0.1:${srv.port}/a\\b`,
        ];
        for (const url of bad) {
          assert.throws(() => mod.sidecarTokenizer({ url, timeoutMs: 1000 }), TypeError, `${label} ${JSON.stringify(url)}`);
          assert.throws(() => mod.httpDetector({ url, model: 'm', timeoutMs: 1000 }), TypeError, `${label} ${JSON.stringify(url)}`);
        }
      },
    );
  }
});

test('empty authToken sends no header; query/hash stripped; countTokensBatch([]) learns overhead; partial results kept on timeout', async () => {
  for (const [label, mod] of await loadModules()) {
    await withServer(tokenizeHandler((t) => wordOffsets(t)), async (srv) => {
      const tok = mod.sidecarTokenizer({ url: `${srv.url}/base/?x=1#frag`, timeoutMs: 5000, authToken: '' });
      assert.deepEqual(await tok.countTokensBatch([]), { counts: [], specialTokenOverhead: 2 }, label);
      assert.equal(srv.requests.length, 1, label);
      assert.deepEqual(srv.requests[0].json.texts, [''], label);
      assert.equal(srv.requests[0].url, '/base/v1/tokenize', label);
      assert.equal(srv.requests[0].headers.authorization, undefined, label);
    });
    await withServer(scoreHandler(), async (srv) => {
      const det = mod.httpDetector({ url: `${srv.url}?q=1`, model: 'm', timeoutMs: 5000, authToken: '' });
      await det.run(mkWindows(1));
      assert.equal(srv.requests[0].url, '/v1/score', label);
      assert.equal(srv.requests[0].headers.authorization, undefined, label);
    });
    let n = 0;
    await withServer(
      (rec, res) => {
        n += 1;
        if (n === 1) scoreHandler()(rec, res);
      },
      async (srv) => {
        const det = mod.httpDetector({ url: srv.url, model: 'm', timeoutMs: 150, maxBatch: 2 });
        const res = await det.run(mkWindows(5), { threshold: 0.5 });
        assert.deepEqual(res.errors, [{ source: 'sidecar:m', code: 'sidecar_timeout' }], label);
        assert.deepEqual(res.windowMeta.map((m) => m.windowIdx), [0, 2], label);
        assert.equal(res.modelSha256, SHA, label);
      },
    );
  }
});

test('deadlineMs <= 0 yields deadline_exceeded without a request', async () => {
  for (const [label, mod] of await loadModules()) {
    await withServer(scoreHandler(), async (srv) => {
      const det = mod.httpDetector({ url: srv.url, model: 'm', timeoutMs: 1000 });
      for (const deadlineMs of [0, -5]) {
        assert.deepEqual((await det.run(mkWindows(1), { deadlineMs })).errors, [{ source: 'sidecar:m', code: 'deadline_exceeded' }], label);
      }
      assert.equal(srv.requests.length, 0, label);
    });
  }
});

test('a slowly dripped response body is bounded by the total timeout', { timeout: 60_000 }, async () => {
  for (const [label, mod] of await loadModules()) {
    await withServer(
      (_rec, res) => {
        // Finite drip: 22 bytes x 40 ms >= 0.88 s (the server shares this event loop, so timers keep their order under load). If the 300 ms total timeout were not enforced the body would
        // complete (invalid JSON, another error code), so the timeout code alone proves it fired before 0.88 s.
        res.writeHead(200, { 'content-type': 'application/json', 'content-length': '22' });
        let n = 0;
        const t = setInterval(() => {
          res.write(' ');
          n += 1;
          if (n >= 22) {
            clearInterval(t);
            res.end();
          }
        }, 40);
        res.on('close', () => clearInterval(t));
      },
      async (srv) => {
        const det = mod.httpDetector({ url: srv.url, model: 'm', timeoutMs: 300 });
        assert.deepEqual((await det.run(mkWindows(1))).errors, [{ source: 'sidecar:m', code: 'sidecar_timeout' }], label);
        await assert.rejects(
          mod.sidecarTokenizer({ url: srv.url, timeoutMs: 300 }).countTokensBatch(['a']),
          (e) => e.code === 'tokenizer_timeout',
          label,
        );
      },
    );
  }
});

test('detector id is sanitized by code point', async () => {
  for (const [label, mod] of await loadModules()) {
    assert.equal(mod.httpDetector({ url: 'http://127.0.0.1:1', model: '😀model', timeoutMs: 1 }).id, 'sidecar:-model', label);
    assert.equal(
      mod.httpDetector({ url: 'http://127.0.0.1:1', model: '😀'.repeat(128), timeoutMs: 1 }).id,
      `sidecar:${'-'.repeat(100)}`,
      label,
    );
  }
});

test('offlineTokenizer classification uses a static table (vectors shared with Python)', async () => {
  for (const [label, mod] of await loadModules()) {
    const res = await mod.offlineTokenizer().countTokensBatch([
      '\u{10940}\u{10941}\u{10942} x',
      'Hello, мир! 123_x',
      'ПриветЁ́ 日本語 한국어 ñandú',
      'a　b c\u2028d\te',
      '😀😀 ok',
      '\u0085x\u001fy',
    ]);
    assert.deepEqual(res.counts, [6, 7, 6, 7, 5, 6], label);
  }
});

test('windows: trim-overlap else-branch keeps the new unit and drops redundant overlap-only windows', async () => {
  for (const [label, mod] of await loadModules()) {
    const inner = mod.offlineTokenizer();
    const tokenizer = {
      countTokensBatch: async (texts) => {
        const base = await inner.countTokensBatch(texts);
        return {
          specialTokenOverhead: 2,
          counts: base.counts.map((c, i) => c + (texts[i].includes('X') && texts[i].includes('\n') ? 5 : 0)),
        };
      },
      splitToTokenChunks: (t, m, o) => inner.splitToTokenChunks(t, m, o),
    };
    const units = ['a b c d', 'e f g h', 'i j k l', 'X m n o', 'p q r s'].map((text, i) => ({ i, text }));
    const ws = await mod.windows({ channel: 'transcript', units }, { tokenizer, maxTokens: 12, overlapTokens: 4 });
    assert.deepEqual(ws.map((w) => [w.unit_from, w.unit_to]), [[0, 1], [1, 2], [3, 3], [4, 4]], label);
    for (const w of ws) assert.ok(w.token_count <= 12, label);
  }
});

test('windows: recounts run in bounded slices of at most 32 windows', async () => {
  for (const [label, mod] of await loadModules()) {
    const inner = mod.offlineTokenizer();
    const sizes = [];
    const tokenizer = {
      countTokensBatch: (texts) => {
        sizes.push(texts.length);
        return inner.countTokensBatch(texts);
      },
      splitToTokenChunks: (t, m, o) => inner.splitToTokenChunks(t, m, o),
    };
    const units = Array.from({ length: 100 }, (_, i) => ({ i, text: words(10, `u${i}_`) }));
    const ws = await mod.windows({ channel: 'transcript', units }, { tokenizer, maxTokens: 12, overlapTokens: 0 });
    assert.equal(ws.length, 100, label);
    assert.equal(sizes[0], 100, label);
    assert.ok(sizes.slice(1).every((n) => n <= 32), `${label} ${sizes}`);
    assert.equal(sizes.slice(1).reduce((a, b) => a + b, 0), 100, label);
  }
});

test('TC-E2E-02: expectedModelSha256 mismatch yields sidecar_error / tokenizer_error and no findings; a match passes', async () => {
  const A = 'a'.repeat(64);
  const B = 'b'.repeat(64);
  const expectCode = (code) => (e) => e.name === 'TokenizerError' && e.code === code;
  for (const [label, mod] of await loadModules()) {
    await withServer(scoreHandler({ sha: B }), async (srv) => {
      const det = mod.httpDetector({ url: srv.url, model: 'm', timeoutMs: 5000, expectedModelSha256: A });
      const res = await det.run(mkWindows(4), { threshold: 0.5 });
      assert.deepEqual(res.errors, [{ source: 'sidecar:m', code: 'sidecar_error' }], label);
      assert.deepEqual(res.findings, [], label);
      assert.deepEqual(res.windowMeta, [], label);
      assert.equal(res.modelSha256, undefined, label);
    });
    // a later batch that differs discards the findings of the batches before it
    let n = 0;
    await withServer(
      (rec, res) => scoreHandler({ sha: (n += 1) === 1 ? A : B })(rec, res),
      async (srv) => {
        const det = mod.httpDetector({ url: srv.url, model: 'm', timeoutMs: 5000, maxBatch: 2, expectedModelSha256: A });
        const res = await det.run(mkWindows(4), { threshold: 0.0 });
        assert.deepEqual(res.errors, [{ source: 'sidecar:m', code: 'sidecar_error' }], label);
        assert.deepEqual(res.findings, [], label);
        assert.deepEqual(res.windowMeta, [], label);
      },
    );
    await withServer(scoreHandler({ sha: A }), async (srv) => {
      const det = mod.httpDetector({ url: srv.url, model: 'm', timeoutMs: 5000, expectedModelSha256: A });
      const res = await det.run(mkWindows(4), { threshold: 0.5 });
      assert.deepEqual(res.errors, [], label);
      assert.equal(res.findings.length, 1, label);
    });
    await withServer(tokenizeHandler((t) => wordOffsets(t), { sha: B }), async (srv) => {
      const tok = mod.sidecarTokenizer({ url: srv.url, timeoutMs: 5000, expectedModelSha256: A });
      await assert.rejects(tok.countTokensBatch(['a b']), expectCode('tokenizer_error'), label);
      await assert.rejects(tok.splitToTokenChunks('a b', 1, 0), expectCode('tokenizer_error'), label);
    });
    await withServer(tokenizeHandler((t) => wordOffsets(t), { sha: A }), async (srv) => {
      const tok = mod.sidecarTokenizer({ url: srv.url, timeoutMs: 5000, expectedModelSha256: A });
      assert.deepEqual((await tok.countTokensBatch(['a b'])).counts, [4], label);
    });
  }
});

test('B-1: options are read once at construction; later mutation of the caller object cannot disable the digest pin', async () => {
  const A = 'a'.repeat(64);
  const B = 'b'.repeat(64);
  const expectCode = (code) => (e) => e.name === 'TokenizerError' && e.code === code;
  for (const [label, mod] of await loadModules()) {
    for (const mutate of [(o) => { o.expectedModelSha256 = undefined; }, (o) => { delete o.expectedModelSha256; }, (o) => { o.expectedModelSha256 = B; }]) {
      await withServer(scoreHandler({ sha: B }), async (srv) => {
        const opts = { url: srv.url, model: 'm', timeoutMs: 5000, expectedModelSha256: A };
        const det = mod.httpDetector(opts);
        mutate(opts);
        const res = await det.run(mkWindows(4), { threshold: 0.0 });
        assert.deepEqual(res.errors, [{ source: 'sidecar:m', code: 'sidecar_error' }], label);
        assert.deepEqual(res.findings, [], label);
      });
      await withServer(tokenizeHandler((t) => wordOffsets(t), { sha: B }), async (srv) => {
        const opts = { url: srv.url, timeoutMs: 5000, expectedModelSha256: A };
        const tok = mod.sidecarTokenizer(opts);
        mutate(opts);
        await assert.rejects(tok.countTokensBatch(['a b']), expectCode('tokenizer_error'), label);
      });
    }
  }
});

test('B-1: url is read once; a two-value getter cannot pass the classifier with one value and call another', async () => {
  for (const [label, mod] of await loadModules()) {
    await withServer(
      (rec, res) => (rec.url.endsWith('tokenize') ? tokenizeHandler((t) => wordOffsets(t))(rec, res) : scoreHandler()(rec, res)),
      async (srv) => {
        const flip = () => {
          let n = 0;
          return () => (n++ === 0 ? srv.url : 'http://10.0.0.5:1');
        };
        const mk = (extra) => {
          const g = flip();
          return { get url() { return g(); }, timeoutMs: 5000, ...extra };
        };
        const det = mod.httpDetector(mk({ model: 'm' }));
        const res = await det.run(mkWindows(1));
        assert.deepEqual(res.errors, [], label);
        const tok = mod.sidecarTokenizer(mk({}));
        assert.deepEqual((await tok.countTokensBatch(['a b'])).counts, [4], label);
        assert.equal(srv.requests.length, 2, `${label}: the validated first value was used`);
      },
    );
  }
});

test('n-1: expectedModelSha256 null means no digest check; both clients work against any model_sha256', async () => {
  for (const [label, mod] of await loadModules()) {
    await withServer(scoreHandler({ sha: 'c'.repeat(64) }), async (srv) => {
      const det = mod.httpDetector({ url: srv.url, model: 'm', timeoutMs: 5000, expectedModelSha256: null });
      const res = await det.run(mkWindows(4), { threshold: 0.5 });
      assert.deepEqual(res.errors, [], label);
      assert.equal(res.findings.length, 1, label);
    });
    await withServer(tokenizeHandler((t) => wordOffsets(t), { sha: 'c'.repeat(64) }), async (srv) => {
      const tok = mod.sidecarTokenizer({ url: srv.url, timeoutMs: 5000, expectedModelSha256: null });
      assert.deepEqual((await tok.countTokensBatch(['a b'])).counts, [4], label);
    });
  }
});

// ---------------------------------------------------------------------------
// Task 002-13: httpDetector construction checks for revision and maxTokens (AC-6.7).
// ---------------------------------------------------------------------------

test('Task 002-13: httpDetector rejects a bad revision or maxTokens at construction in ESM and CJS', async () => {
  for (const [label, mod] of await loadModules()) {
    const base = { url: 'https://example.com', model: 'm' };
    assert.equal(mod.httpDetector({ ...base, revision: 'r1', maxTokens: 7 }).revision, 'r1', label);
    assert.equal(mod.httpDetector({ ...base, maxTokens: 2 ** 53 - 1 }).maxTokens, 2 ** 53 - 1, label);
    assert.equal(mod.httpDetector(base).revision, 'm', label);
    for (const revision of ['', 'a\u001cb', 'a\u2028b', 'a\u0085b', 'a\rb', 'a\u200bb', 'x'.repeat(129), '\ud83d', 1, true]) {
      assert.throws(() => mod.httpDetector({ ...base, revision }), TypeError, `${label} ${JSON.stringify(revision)}`);
    }
    for (const maxTokens of [0, -1, 1.5, NaN, Infinity, -0, 2 ** 53, true, '5', null, 5n]) {
      assert.throws(() => mod.httpDetector({ ...base, maxTokens }), TypeError, `${label} ${String(maxTokens)}`);
    }
  }
});
