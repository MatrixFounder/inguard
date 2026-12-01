/**
 * Internal leaf module (not in the package `exports` map): the base ReDoS probe inputs of
 * `lintRulePack`. Extracted from `rules/index.ts` in Task 002-16 so a test can compare the two
 * independent literals. Rule C-15 adds U+2800, U+0085, U+0301 to both.
 *
 * @internal
 */

/** Characters the lint treats as already covered by the base probes. */
export const BASE_PROBE_CHARS: ReadonlySet<string> = new Set(['a', ' ', 'а', 'о', '\t', '\u2800', '\u0085', '\u0301']);

/** Base probe inputs; each source character `ch` yields `ch.repeat(2000) + '!'`. */
export function buildBaseProbeInputs(): string[] {
  const out: string[] = [];
  for (const ch of ['a', ' ', 'а', 'о', '\t', '\u2800', '\u0085', '\u0301']) {
    out.push(ch.repeat(2000) + '!');
    out.push((ch + ' ').repeat(1000) + '!');
  }
  out.push('а'.repeat(34));
  out.push('a'.repeat(34) + '!');
  out.push('слово '.repeat(400) + '!');
  out.push('word '.repeat(400) + '!');
  out.push('system: '.repeat(300) + '!');
  out.push('игнорируй '.repeat(300) + '!');
  out.push('ignore '.repeat(300) + '!');
  out.push('<|' + 'a'.repeat(2000));
  return out;
}
