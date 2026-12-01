/**
 * Raw YAML gates shared by `loadPolicy` and `loadRulePack` (rule C-13, AD-3, Amendment 9).
 * Internal leaf module: not in the package `exports` map; it imports only the `yaml` library.
 *
 * The rule, its inputs and its outcomes are specified once in rule C-13 (see
 * `docs/architectures/interfaces-and-contract-rules.md`); this file implements, in the order A,
 * B, parse, C, D:
 * - Gate A, `hasYamlRawHazard`: A1 characters, A2 surrogate escapes, A3 key-indicator lines,
 *   A4 document-end lines.
 * - Gate B, `hasYamlDirective`: a leading `%` directive line (line model: LF and CRLF only).
 * - Gate C, `hasExplicitYamlTag`: an explicit tag on the lexer tokens of the text.
 * - Gate D, `violatesYamlStructure`: the strict portable subset on the parsed tree (D1 to D6).
 * Every gate answers `true` when the caller must reject the text.
 */
import { CST, Lexer, isAlias, isCollection, isScalar, visit } from 'yaml';
import type { Document } from 'yaml';

const SURROGATE_ESCAPE_RE = /\\(?:u[dD][89a-fA-F][0-9a-fA-F]{2}|U0000[dD][89a-fA-F][0-9a-fA-F]{2})/;
const KEY_LINE_RE = /^ *(?:- +)*[?:](?: |$)/;
const DOC_END_RE = /^\.\.\.(?: |$)/;

/** Maximum nested collections (block or flow, the root counts) Gate D accepts (D6). */
export const YAML_MAX_COLLECTION_DEPTH = 64;

/** D7: most code points from a mapping key's first code point to its `:` (both runtimes count code points). */
export const YAML_MAX_KEY_CODE_POINTS = 512;

/** A1: true when the text holds a code point or a line break the two libraries read differently. */
function hasForbiddenCharacter(text: string): boolean {
  const n = text.length;
  for (let i = text.charCodeAt(0) === 0xfeff ? 1 : 0; i < n; i += 1) {
    const c = text.charCodeAt(i);
    if (c === 0x0a) {
      continue;
    }
    if (c === 0x0d) {
      if (text.charCodeAt(i + 1) === 0x0a) {
        i += 1;
        continue;
      }
      return true;
    }
    if (c < 0x20 || (c >= 0x7f && c <= 0x9f) || c === 0x2028 || c === 0x2029) {
      return true;
    }
    if (c === 0xfeff || c === 0xfffe || c === 0xffff) {
      return true;
    }
    if (c >= 0xd800 && c <= 0xdbff) {
      const d = text.charCodeAt(i + 1);
      if (d >= 0xdc00 && d <= 0xdfff) {
        i += 1;
        continue;
      }
      return true;
    }
    if (c >= 0xdc00 && c <= 0xdfff) {
      return true;
    }
  }
  return false;
}

/** A3 and A4: true when a line is a key indicator line or a `...` document-end line. */
function hasForbiddenLine(text: string): boolean {
  const body = text.charCodeAt(0) === 0xfeff ? text.slice(1) : text;
  for (const raw of body.split('\n')) {
    const line = raw.endsWith('\r') ? raw.slice(0, -1) : raw;
    if (DOC_END_RE.test(line) || KEY_LINE_RE.test(line)) {
      return true;
    }
  }
  return false;
}

/**
 * Gate A: reports whether the raw text holds a forbidden character (A1), a surrogate escape (A2),
 * a key-indicator line (A3), or a document-end line (A4).
 *
 * @param text Untrusted policy or rule-pack text (YAML, not JSON).
 * @returns `true` when the loader must reject the text.
 */
export function hasYamlRawHazard(text: string): boolean {
  return hasForbiddenCharacter(text) || SURROGATE_ESCAPE_RE.test(text) || hasForbiddenLine(text);
}

/**
 * Gate B: reports whether the raw text opens with a YAML `%` directive (rule C-13).
 *
 * Strips one leading `U+FEFF`, reads lines split on `\n` and `\r\n` only, skips empty,
 * `U+0020` / `U+0009`-only and `#` lines; the first other line decides: a `%` first code point
 * is a reject.
 *
 * @param text Untrusted policy or rule-pack text.
 * @returns `true` when the loader must reject the text.
 */
export function hasYamlDirective(text: string): boolean {
  let i = text.charCodeAt(0) === 0xfeff ? 1 : 0;
  const n = text.length;
  while (i < n) {
    let j = text.indexOf('\n', i);
    if (j < 0) {
      j = n;
    }
    let end = j;
    if (end > i && text.charCodeAt(end - 1) === 0x0d) {
      end -= 1;
    }
    let k = i;
    while (k < end && (text.charCodeAt(k) === 0x20 || text.charCodeAt(k) === 0x09)) {
      k += 1;
    }
    if (k < end && text.charCodeAt(k) !== 0x23) {
      return text.charCodeAt(i) === 0x25;
    }
    i = j + 1;
  }
  return false;
}

/**
 * Gate C: reports whether the text carries an explicit tag (`!`, `!!`, `!<...>`, `!<>`, `!foo`).
 * It reads the lexer tokens, not the node tree: `yaml` composes `!<>` with no tag.
 *
 * @param text Untrusted policy or rule-pack text.
 * @returns `true` when the loader must reject the text.
 */
export function hasExplicitYamlTag(text: string): boolean {
  for (const token of new Lexer().lex(text)) {
    if (CST.tokenType(token) === 'tag') {
      return true;
    }
  }
  return false;
}

type RangedNode = { range?: [number, number, number] | null };

function sliceOf(node: RangedNode, text: string): string {
  const r = node.range;
  return r ? text.slice(r[0], r[1]) : '';
}

/** D7: the text from the key's first code point to its `:` indicator (key text plus spaces before `:`). */
function keySpanOf(key: RangedNode, text: string): string {
  const r = key.range;
  if (!r) {
    return '';
  }
  let end = r[1];
  while (text.charCodeAt(end) === 0x20) {
    end += 1;
  }
  return text.slice(r[0], text.charCodeAt(end) === 0x3a ? end : r[1]);
}

/** Number of code points of `s` (a lone surrogate counts as one). */
function countCodePoints(s: string): number {
  let n = 0;
  for (const _ of s) {
    n += 1;
  }
  return n;
}

/** D1(b): the quoted source slice ends with its own closing quote, not an escaped or doubled one. */
function isClosedQuote(src: string, double: boolean): boolean {
  const q = src[0];
  if (src.length < 2 || src[src.length - 1] !== q) {
    return false;
  }
  if (double) {
    let n = 0;
    while (src[src.length - 2 - n] === '\\') {
      n += 1;
    }
    return n % 2 === 0;
  }
  return !src.slice(1, -1).replaceAll("''", '').includes("'");
}

/**
 * Gate D: reports whether the parsed tree holds a node outside the portable subset.
 * D1 quoted scalars on one line, closed, not followed by `#`; D2 only empty one-line flow
 * collections, not followed by `#`; D3 scalar keys; D4 no block scalars; D5 no anchors or
 * aliases; D6 at most 64 nested collections; D7 no mapping key whose span to its `:` is over 512 code points.
 *
 * @param doc The document parsed from `text` (failsafe or core schema).
 * @param text The text the document was parsed from.
 * @returns `true` when the loader must reject the text.
 */
export function violatesYamlStructure(doc: Document, text: string): boolean {
  let bad = false;
  visit(doc, {
    Pair(_key, pair) {
      if (!isScalar(pair.key)) {
        bad = true;
        return visit.BREAK;
      }
      const keySpan = keySpanOf(pair.key as RangedNode, text);
      if (keySpan.length > YAML_MAX_KEY_CODE_POINTS && countCodePoints(keySpan) > YAML_MAX_KEY_CODE_POINTS) {
        bad = true;
        return visit.BREAK;
      }
      return undefined;
    },
    Node(_key, node, path) {
      const n = node as RangedNode & { anchor?: string; type?: string; flow?: boolean; items?: unknown[] };
      if (isCollection(node) && path.filter((p) => isCollection(p)).length >= YAML_MAX_COLLECTION_DEPTH) {
        bad = true;
        return visit.BREAK;
      }
      if (n.anchor !== undefined || isAlias(node)) {
        bad = true;
        return visit.BREAK;
      }
      if (n.type === 'BLOCK_LITERAL' || n.type === 'BLOCK_FOLDED') {
        bad = true;
        return visit.BREAK;
      }
      const double = n.type === 'QUOTE_DOUBLE';
      const quoted = double || n.type === 'QUOTE_SINGLE';
      if (quoted) {
        const src = sliceOf(n, text);
        if (!isClosedQuote(src, double) || src.includes('\n')) {
          bad = true;
          return visit.BREAK;
        }
      }
      const isFlow = n.flow === true;
      if ((quoted || isFlow) && n.range && text[n.range[1]] === '#') {
        bad = true;
        return visit.BREAK;
      }
      if (isFlow && ((n.items?.length ?? 0) > 0 || sliceOf(n, text).includes('\n'))) {
        bad = true;
        return visit.BREAK;
      }
      return undefined;
    },
  });
  return bad;
}
