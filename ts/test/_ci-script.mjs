// Shell-script line parser shared by ts/test/ci-workflow.test.mjs and ts/test/_regen-ci-surface.mjs (Task 002-26).

/** Delimiters of every `<<` / `<<-` heredoc opened on one command line. */
export function heredocDelims(line) {
  const out = [];
  for (const m of stripComment(line).matchAll(/(?<!<)<<(?!<)(-?)\s*((?:\$'[^']*'|\$"[^"]*"|[^\s<>|&;()'"\\$`]|\\.|'[^']*'|"[^"]*")+)/g)) {
    out.push({ strip: m[1] === '-', tag: m[2].replace(/\$(?=['"])/g, '').replace(/\\(.)|'([^']*)'|"([^"]*)"/g, (_, a, b, c) => a ?? b ?? c) });
  }
  return out;
}

/** The line up to a comment (`#` at a word start outside quotes). */
export function stripComment(line) {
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

/** Physical lines of a script: `{ text (trimmed), raw, heredoc }`; comments and blank lines dropped. */
export function parseScript(script) {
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
export function joinLogical(physical) {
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

/** Is a quote (or `$(` inside double quotes) still open at the end of the text? Single quotes inside `$( )` inside "..." nest correctly. */
export function quoteStackOpen(str) {
  const st = [];
  for (let k = 0; k < str.length; k += 1) {
    const c = str[k];
    const top = st.at(-1);
    if (top === 'sq') { if (c === "'") st.pop(); continue; }
    if (top === 'ansi') { if (c === '\\') k += 1; else if (c === "'") st.pop(); continue; }
    if (top === 'dq') {
      if (c === '\\') k += 1;
      else if (c === '"') st.pop();
      else if (c === '$' && str[k + 1] === '(') { st.push('cmd'); k += 1; }
      continue;
    }
    // unquoted text, at the top level or inside `$( )`
    if (c === '\\') k += 1;
    else if (c === "'") st.push('sq');
    else if (c === '"') st.push('dq');
    else if (c === '$' && str[k + 1] === "'") { st.push('ansi'); k += 1; }
    else if (c === '$' && str[k + 1] === '(') { st.push('cmd'); k += 1; }
    else if (c === ')' && top === 'cmd') st.pop();
    else if (c === '#' && (k === 0 || /[\s;&|(]/.test(str[k - 1]))) { while (k < str.length && str[k] !== '\n') k += 1; }
  }
  return st.length > 0;
}

/** Logical lines of a script: comments dropped, heredoc bodies dropped, backslash continuations and quotes spanning lines joined. */
export function scriptLogical(script) {
  const texts = joinLogical(parseScript(script).physical).filter((l) => !l.heredoc).map((l) => l.text);
  const out = [];
  let acc = null;
  for (const t of texts) {
    const cand = acc === null ? t : `${acc}\n${t}`;
    if (quoteStackOpen(cand)) acc = cand;
    else {
      out.push(cand);
      acc = null;
    }
  }
  if (acc !== null) out.push(acc);
  return out;
}

/**
 * Lines of a run script for the surface pin: blank lines and whole-line comments (outside quotes, heredocs and
 * continuations) are dropped, trailing spaces and tabs are cut (a CR, NBSP or any other character stays visible); heredoc bodies (marked `<<| `) and lines inside a multi-line quote are kept
 * verbatim, because they are code too.
 */
// Trailing spaces/tabs are cut, except after a final backslash: bash reads `\\ ` as an escaped space and the continuation breaks.
const cutTrailing = (r) => (/\\[ \t]+$/.test(r) ? r : r.replace(/[ \t]+$/, ''));
export function surfaceLines(run) {
  const out = [];
  const pending = [];
  let acc = null;
  let cont = false;
  for (const raw of run.split('\n')) {
    if (pending.length > 0) {
      out.push(`<<| ${raw}`);
      const want = pending[0];
      if ((want.strip ? raw.replace(/^\t+/, '') : raw) === want.tag) pending.shift();
      continue;
    }
    if (acc !== null) {
      out.push(cutTrailing(raw));
      acc += `\n${raw}`;
      if (!quoteStackOpen(acc)) acc = null;
      continue;
    }
    const t = raw.trim();
    if (!cont && (t === '' || t.startsWith('#'))) continue;
    out.push(cutTrailing(raw));
    cont = t.endsWith('\\');
    pending.push(...heredocDelims(t));
    if (quoteStackOpen(t)) acc = t;
  }
  return out;
}

/**
 * The executable surface of a parsed workflow: the whole document (every key and value, key order ignored), with every
 * step `run:` replaced by `surfaceLines(run)`.
 * Comments, whitespace and key order outside `run:` do not matter; every key and value does.
 */
export function ciSurface(doc) {
  const walk = (v) => {
    if (Array.isArray(v)) return v.map(walk);
    if (typeof v === 'number' && !Number.isFinite(v)) return { $nonFinite: String(v) };
    if (v && typeof v === 'object') return Object.fromEntries(Object.entries(v).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0)).map(([k, x]) => [k, walk(x)]));
    return v;
  };
  const out = walk(doc);
  for (const [jn, job] of Object.entries(doc.jobs ?? {})) {
    out.jobs[jn].steps = (job.steps ?? []).map((st) => {
      const o = walk(st);
      if (typeof st.run === 'string') o.run = surfaceLines(st.run);
      else if ('run' in st) o.run = { $nonStringRun: walk(st.run) };
      return o;
    });
  }
  return out;
}

/** First difference between two JSON-like values as `{ path, got, want }`, or null. Paths name jobs, step index + name, keys and line numbers. */
export function firstDiff(got, want, trail = '$') {
  const label = (v, i) => (v && typeof v === 'object' && typeof v.name === 'string' ? `[${i}] "${v.name}"` : `[${i}]`);
  if (Array.isArray(got) && Array.isArray(want)) {
    for (let i = 0; i < Math.max(got.length, want.length); i += 1) {
      if (i >= got.length || i >= want.length) return { path: `${trail}[${i}]`, got: got[i], want: want[i] };
      const d = firstDiff(got[i], want[i], `${trail}${label(want[i] ?? got[i], i)}`);
      if (d) return d;
    }
    return null;
  }
  if (got && want && typeof got === 'object' && typeof want === 'object' && !Array.isArray(got) && !Array.isArray(want)) {
    for (const k of new Set([...Object.keys(want), ...Object.keys(got)])) {
      if (!(k in got) || !(k in want)) return { path: `${trail}.${k}`, got: got[k], want: want[k] };
      const d = firstDiff(got[k], want[k], `${trail}.${k}`);
      if (d) return d;
    }
    return null;
  }
  return Object.is(got, want) ? null : { path: trail, got, want };
}
