/**
 * Policy loading and hierarchical policy resolution (`inguard/core`).
 *
 * `loadPolicy` parses YAML 1.2 (core schema) / JSON text or copies a plain object, validates it
 * against `schemas/policy.schema.json`, normalizes legacy secret aliases, proves that every
 * `{tenant, type, composite}` combination resolves to a consistent configuration, and returns a
 * deep-frozen handle caching `policy_sha256 = sha256(jcs(normalized policyDoc))`.
 *
 * Hash point: the digest covers the document AFTER parsing into plain JSON and AFTER legacy
 * secret-alias normalization (idempotent), so text, object, handle, and `handle.policyDoc`
 * inputs all hash identically. Python computes the same value.
 *
 * Hardening (identical in both runtimes): every `%` directive (`%YAML 1.2` included, rule C-13), explicit tags,
 * anchors/aliases, duplicate and non-string keys, parser warnings, non-finite numbers, integers
 * beyond 2^53, lone surrogates, depth > 64, and more than 100,000 nodes are rejected; finite
 * integral floats become integers. Errors never echo policy text.
 */

import { isAlias, parseDocument, visit } from 'yaml';

import { hasExplicitYamlTag, hasYamlDirective, hasYamlRawHazard, violatesYamlStructure } from '../_yaml_gate.js';
import { sha256Canonical } from '../_canonical.js';
import { validateSchema } from '../_schemas.js';
import { CANONICAL_SECRET_KINDS, CHANNELS } from './types.js';
import type {
  PolicyDoc,
  PolicyHandle,
  PolicyKey,
  PolicyResolution,
  ResolvedPolicy,
} from './types.js';

type Rec = Record<string, unknown>;

const MAX_JSON_DEPTH = 64;
const MAX_NODES = 100_000;
const MAX_SAFE = 2 ** 53;
const DEFAULT_PLACEHOLDER = '[удалено: <kind>]';
const DEFAULT_MAX_ENCODED_TOKEN_LEN = 4096;
const MERGE_SKIP_KEYS: ReadonlySet<string> = new Set(['inherit', 'composites', 'types']);
const SECRET_ALIASES: Readonly<Record<string, string>> = Object.freeze({
  openai_key: 'sk',
  github_token: 'ghp',
  aws_access_key: 'akia',
});
const CHANNEL_SET: ReadonlySet<string> = new Set(CHANNELS);

/**
 * Typed error thrown by `loadPolicy` when a policy document cannot be parsed, fails the
 * `inguard.policy/1` schema, or resolves to an inconsistent configuration.
 */
export class PolicyError extends Error {
  readonly code: 'policy_invalid' = 'policy_invalid';

  /**
   * Creates a `PolicyError` with code `'policy_invalid'`.
   *
   * @param message - Optional human-readable message (defaults to `'policy_invalid'`).
   */
  constructor(message?: string) {
    super(message ?? 'policy_invalid');
    this.name = 'PolicyError';
  }
}

const HANDLES = new WeakSet<object>();

function isRecord(value: unknown): value is Rec {
  if (value === null || typeof value !== 'object' || Array.isArray(value)) {
    return false;
  }
  const proto = Object.getPrototypeOf(value) as unknown;
  return proto === Object.prototype || proto === null;
}

function setOwn(target: Rec, key: string, value: unknown): void {
  Object.defineProperty(target, key, {
    value,
    enumerable: true,
    writable: true,
    configurable: true,
  });
}

function ownGet(obj: unknown, key: unknown): unknown {
  if (!isRecord(obj) || typeof key !== 'string') {
    return undefined;
  }
  return Object.prototype.hasOwnProperty.call(obj, key) ? obj[key] : undefined;
}

function hasLoneSurrogate(text: string): boolean {
  for (let i = 0; i < text.length; i += 1) {
    const c = text.charCodeAt(i);
    if (c >= 0xd800 && c <= 0xdbff) {
      const n = i + 1 < text.length ? text.charCodeAt(i + 1) : 0;
      if (n >= 0xdc00 && n <= 0xdfff) {
        i += 1;
      } else {
        return true;
      }
    } else if (c >= 0xdc00 && c <= 0xdfff) {
      return true;
    }
  }
  return false;
}

function countKey(key: string, budget: { n: number }): void {
  budget.n += 1;
  if (budget.n > MAX_NODES) {
    throw new PolicyError('policy document has too many nodes');
  }
  if (hasLoneSurrogate(key)) {
    throw new PolicyError('policy document contains a lone surrogate');
  }
}

/**
 * Deep-copies a parsed value while enforcing the JSON data model (string keys, finite numbers,
 * well-formed strings, plain containers, bounded depth and node count) so both runtimes accept
 * exactly the same documents. Finite integral floats become integers.
 */
function cloneJson(value: unknown, depth: number, budget: { n: number }): unknown {
  if (depth > MAX_JSON_DEPTH) {
    throw new PolicyError('policy document nests too deeply');
  }
  budget.n += 1;
  if (budget.n > MAX_NODES) {
    throw new PolicyError('policy document has too many nodes');
  }
  if (value === null || typeof value === 'boolean') {
    return value;
  }
  if (typeof value === 'string') {
    if (hasLoneSurrogate(value)) {
      throw new PolicyError('policy document contains a lone surrogate');
    }
    return value;
  }
  if (typeof value === 'bigint') {
    if (value > BigInt(MAX_SAFE) || value < -BigInt(MAX_SAFE)) {
      throw new PolicyError('policy document contains an integer beyond 2^53');
    }
    return Number(value);
  }
  if (typeof value === 'number') {
    if (!Number.isFinite(value)) {
      throw new PolicyError('policy document contains a non-finite number');
    }
    if (Number.isInteger(value)) {
      if (Math.abs(value) > MAX_SAFE) {
        throw new PolicyError('policy document contains an integer beyond 2^53');
      }
      return value === 0 ? 0 : value;
    }
    return value;
  }
  if (Array.isArray(value)) {
    return value.map((item) => cloneJson(item, depth + 1, budget));
  }
  if (value instanceof Map) {
    const out: Rec = {};
    for (const [k, v] of value) {
      if (typeof k !== 'string') {
        throw new PolicyError('policy document mapping keys must be strings');
      }
      countKey(k, budget);
      setOwn(out, k, cloneJson(v, depth + 1, budget));
    }
    return out;
  }
  if (isRecord(value)) {
    const out: Rec = {};
    for (const k of Object.keys(value)) {
      countKey(k, budget);
      setOwn(out, k, cloneJson(value[k], depth + 1, budget));
    }
    return out;
  }
  throw new PolicyError('policy document contains a non-JSON value');
}

function deepFreeze<T>(value: T): T {
  if (value !== null && typeof value === 'object' && !Object.isFrozen(value)) {
    for (const item of Object.values(value as object)) {
      deepFreeze(item);
    }
    Object.freeze(value);
  }
  return value;
}

const YAML_FORBIDDEN_CHARS =
  /[\u0000-\u0009\u000b\u000c\u000e-\u001f\u007f-\u009f\u2028\u2029\ufeff\ufffe\uffff]|\r(?!\n)/;
const MAX_FLOW_NESTING = MAX_JSON_DEPTH + 1;

/** Character gate shared with Python: rejects raw NEL/LS/PS, TAB, bare CR, and C0/C1 controls. */
function gateYamlChars(text: string): void {
  if (YAML_FORBIDDEN_CHARS.test(text)) {
    throw new PolicyError('policy text contains a forbidden control, TAB, or line-break character');
  }
}

/** Cheap raw bracket-depth pre-check (identical in Python): bounds parser work on deep flow nesting. */
function precheckBracketDepth(text: string): void {
  let depth = 0;
  for (let i = 0; i < text.length; i += 1) {
    const c = text.charCodeAt(i);
    if (c === 0x5b || c === 0x7b) {
      depth += 1;
      if (depth > MAX_FLOW_NESTING) {
        throw new PolicyError('policy text nests too deeply');
      }
    } else if ((c === 0x5d || c === 0x7d) && depth > 0) {
      depth -= 1;
    }
  }
}

const JSON_NUMBER_RE = /-?(?:0|[1-9][0-9]*)(\.[0-9]+)?([eE][+-]?[0-9]+)?/y;
const HEX4_RE = /^[0-9a-fA-F]{4}$/;

/** Strict JSON parser (same grammar and rules as the Python twin): duplicate keys rejected. */
function parseJsonText(text: string): unknown {
  const fail = (): never => {
    throw new PolicyError('policy text is not valid JSON');
  };
  let i = 0;
  const n = text.length;
  const ws = (): void => {
    while (i < n) {
      const c = text.charCodeAt(i);
      if (c === 0x20 || c === 0x09 || c === 0x0a || c === 0x0d) {
        i += 1;
      } else {
        break;
      }
    }
  };
  const str = (): string => {
    i += 1;
    let out = '';
    for (;;) {
      if (i >= n) {
        return fail();
      }
      const ch = text[i]!;
      const code = text.charCodeAt(i);
      if (ch === '"') {
        i += 1;
        return out;
      }
      if (code < 0x20) {
        return fail();
      }
      if (ch !== '\\') {
        out += ch;
        i += 1;
        continue;
      }
      const esc = text[i + 1];
      i += 2;
      switch (esc) {
        case '"': out += '"'; break;
        case '\\': out += '\\'; break;
        case '/': out += '/'; break;
        case 'b': out += '\b'; break;
        case 'f': out += '\f'; break;
        case 'n': out += '\n'; break;
        case 'r': out += '\r'; break;
        case 't': out += '\t'; break;
        case 'u': {
          const hex = text.slice(i, i + 4);
          if (!HEX4_RE.test(hex)) {
            return fail();
          }
          i += 4;
          const unit = parseInt(hex, 16);
          if (unit >= 0xd800 && unit <= 0xdbff) {
            const next = text.slice(i, i + 6);
            if (next.startsWith('\\u') && HEX4_RE.test(next.slice(2))) {
              const low = parseInt(next.slice(2), 16);
              if (low >= 0xdc00 && low <= 0xdfff) {
                i += 6;
                out += String.fromCharCode(unit, low);
                break;
              }
            }
            return fail();
          }
          if (unit >= 0xdc00 && unit <= 0xdfff) {
            return fail();
          }
          out += String.fromCharCode(unit);
          break;
        }
        default:
          return fail();
      }
    }
  };
  const value = (depth: number): unknown => {
    if (depth > MAX_JSON_DEPTH) {
      throw new PolicyError('policy document nests too deeply');
    }
    ws();
    const ch = text[i];
    if (ch === '{') {
      i += 1;
      const obj: Rec = {};
      ws();
      if (text[i] === '}') {
        i += 1;
        return obj;
      }
      for (;;) {
        ws();
        if (text[i] !== '"') {
          return fail();
        }
        const key = str();
        if (Object.prototype.hasOwnProperty.call(obj, key)) {
          return fail();
        }
        ws();
        if (text[i] !== ':') {
          return fail();
        }
        i += 1;
        setOwn(obj, key, value(depth + 1));
        ws();
        if (text[i] === ',') {
          i += 1;
        } else if (text[i] === '}') {
          i += 1;
          return obj;
        } else {
          return fail();
        }
      }
    }
    if (ch === '[') {
      i += 1;
      const arr: unknown[] = [];
      ws();
      if (text[i] === ']') {
        i += 1;
        return arr;
      }
      for (;;) {
        arr.push(value(depth + 1));
        ws();
        if (text[i] === ',') {
          i += 1;
        } else if (text[i] === ']') {
          i += 1;
          return arr;
        } else {
          return fail();
        }
      }
    }
    if (ch === '"') {
      return str();
    }
    for (const [word, v] of [['true', true], ['false', false], ['null', null]] as const) {
      if (text.startsWith(word, i)) {
        i += word.length;
        return v;
      }
    }
    JSON_NUMBER_RE.lastIndex = i;
    const m = JSON_NUMBER_RE.exec(text);
    if (m === null) {
      return fail();
    }
    i += m[0].length;
    if (m[1] === undefined && m[2] === undefined) {
      if (m[0].replace('-', '').length > 16) {
        throw new PolicyError('policy document contains an integer beyond 2^53');
      }
      const big = BigInt(m[0]);
      if (big > BigInt(MAX_SAFE) || big < -BigInt(MAX_SAFE)) {
        throw new PolicyError('policy document contains an integer beyond 2^53');
      }
      return Number(big);
    }
    return Number(m[0]);
  };
  const result = value(0);
  ws();
  if (i !== n) {
    fail();
  }
  return result;
}

function parseText(text: string): unknown {
  let k = 0;
  while (k < text.length && (text[k] === ' ' || text[k] === '\t' || text[k] === '\n' || text[k] === '\r')) {
    k += 1;
  }
  if (text[k] === '{') {
    return parseJsonText(text);
  }
  // Rule C-13 order: Gate A (character gate, then A2 to A4), Gate B, the parse, Gate C, Gate D.
  gateYamlChars(text);
  if (hasYamlRawHazard(text)) {
    throw new PolicyError('policy text holds a forbidden character, surrogate escape, key-indicator line, or document-end line');
  }
  if (hasYamlDirective(text)) {
    throw new PolicyError('policy text contains a YAML % directive');
  }
  precheckBracketDepth(text);
  return parseYamlText(text);
}

function parseYamlText(text: string): unknown {
  let doc;
  try {
    doc = parseDocument(text, {
      uniqueKeys: true,
      schema: 'core',
      version: '1.2',
      logLevel: 'error',
      prettyErrors: false,
      intAsBigInt: true,
    });
  } catch {
    throw new PolicyError('policy text is not valid YAML/JSON');
  }
  if (doc.errors.length > 0 || doc.warnings.length > 0) {
    throw new PolicyError('policy text is not valid YAML/JSON');
  }
  let nodes = 0;
  try {
    // Gate B already rejected every directive, so no `%YAML` version check is needed here.
    if (hasExplicitYamlTag(text)) {
      throw new PolicyError('policy text uses explicit YAML tags');
    }
    visit(doc, {
      Node: (_key, node) => {
        nodes += 1;
        if (nodes > MAX_NODES) {
          throw new PolicyError('policy document has too many nodes');
        }
        if (isAlias(node)) {
          throw new PolicyError('policy text uses YAML aliases');
        }
        const n = node as { anchor?: string };
        if (n.anchor !== undefined) {
          throw new PolicyError('policy text uses YAML anchors');
        }
      },
    });
    if (violatesYamlStructure(doc, text)) {
      throw new PolicyError('policy text is outside the portable YAML subset');
    }
    return doc.toJS({ mapAsMap: true, maxAliasCount: 0 });
  } catch (err) {
    if (err instanceof PolicyError) {
      throw err;
    }
    throw new PolicyError('policy text is not valid YAML/JSON');
  }
}

function parseRaw(raw: unknown): Rec {
  const parsed: unknown = typeof raw === 'string' ? parseText(raw) : raw;
  const cloned = cloneJson(parsed, 0, { n: 0 });
  if (!isRecord(cloned)) {
    throw new PolicyError('policy document root must be a mapping');
  }
  return cloned;
}

function normalizeSecretKinds(cfg: unknown): void {
  if (!isRecord(cfg) || !Array.isArray(cfg.kinds)) {
    return;
  }
  const seen = new Set<string>();
  const out: string[] = [];
  for (const kind of cfg.kinds as string[]) {
    const canon = Object.prototype.hasOwnProperty.call(SECRET_ALIASES, kind) ? SECRET_ALIASES[kind]! : kind;
    if (!seen.has(canon)) {
      seen.add(canon);
      out.push(canon);
    }
  }
  cfg.kinds = out;
}

function normalizeScope(scope: unknown): void {
  if (!isRecord(scope)) {
    return;
  }
  normalizeSecretKinds(scope.secrets);
  if (isRecord(scope.output)) {
    normalizeSecretKinds(scope.output.secrets);
  }
  if (isRecord(scope.composites)) {
    for (const comp of Object.values(scope.composites)) {
      normalizeScope(comp);
    }
  }
}

function normalizeAliases(doc: Rec): void {
  normalizeScope(doc.defaults);
  if (isRecord(doc.tenants)) {
    for (const tenant of Object.values(doc.tenants)) {
      normalizeScope(tenant);
      if (isRecord(tenant) && isRecord(tenant.types)) {
        for (const type of Object.values(tenant.types)) {
          normalizeScope(type);
        }
      }
    }
  }
}

function mergeInto(base: Rec, over: unknown): Rec {
  if (!isRecord(over)) {
    return base;
  }
  for (const k of Object.keys(over)) {
    if (MERGE_SKIP_KEYS.has(k)) {
      continue;
    }
    const next = over[k];
    if (next === undefined) {
      continue;
    }
    const prev = Object.prototype.hasOwnProperty.call(base, k) ? base[k] : undefined;
    if (isRecord(prev) && isRecord(next)) {
      setOwn(base, k, mergeInto(mergeInto({}, prev), next));
    } else if (isRecord(next)) {
      setOwn(base, k, mergeInto({}, next));
    } else {
      setOwn(base, k, next);
    }
  }
  return base;
}

class InvalidPolicy extends Error {}
class MissingPolicy extends Error {}

/** Collects the `inherit` chain of `start` (base-first) inside `types`, rejecting cycles/dangling targets. */
function inheritChain(types: unknown, start: unknown, seeded: readonly string[]): Rec[] {
  const visited = new Set<string>(seeded);
  const chain: Rec[] = [];
  let cur = start;
  while (isRecord(cur) && cur.inherit !== undefined) {
    const name = cur.inherit;
    if (typeof name !== 'string' || visited.has(name)) {
      throw new InvalidPolicy('inherit cycle or invalid target');
    }
    const target = ownGet(types, name);
    if (!isRecord(target)) {
      throw new InvalidPolicy('inherit target does not exist');
    }
    visited.add(name);
    chain.unshift(target);
    cur = target;
  }
  return chain;
}

function resolveSecrets(cfg: unknown): Rec {
  const c = isRecord(cfg) ? cfg : {};
  return {
    enabled: c.enabled ?? true,
    kinds: c.kinds ?? [...CANONICAL_SECRET_KINDS],
    extra_patterns: c.extra_patterns ?? [],
    exclude_patterns: c.exclude_patterns ?? [],
    placeholder: c.placeholder ?? DEFAULT_PLACEHOLDER,
    max_encoded_token_len: c.max_encoded_token_len ?? DEFAULT_MAX_ENCODED_TOKEN_LEN,
  };
}

function build(doc: Rec, sha: string, key: PolicyKey, merged: Rec): ResolvedPolicy {
  const l0 = isRecord(merged.l0) ? merged.l0 : {};
  const normalize = isRecord(merged.normalize) ? merged.normalize : {};
  const l1 = isRecord(merged.l1) ? merged.l1 : {};
  const l2 = isRecord(merged.l2) ? merged.l2 : {};
  const span = isRecord(merged.span) ? merged.span : {};
  const output = isRecord(merged.output) ? merged.output : {};
  const audit = isRecord(merged.audit) ? merged.audit : {};
  const maxTokens = (l2.max_tokens ?? 1024) as number;
  const overlap = (l2.overlap_tokens ?? 128) as number;
  const prefilter = (l2.prefilter ?? null) as string | null;
  if (!(maxTokens <= 1024) || !(overlap < maxTokens)) {
    throw new InvalidPolicy('l2 window is inconsistent');
  }
  const judge = (l2.judge ?? null) as string | null;
  for (const [ref, kind] of [
    [prefilter, 'classifier'],
    [judge, 'judge'],
  ] as const) {
    if (ref !== null && ownGet(ownGet(doc.detectors, ref), 'kind') !== kind) {
      throw new InvalidPolicy(`l2 detector reference must name a ${kind} detector`);
    }
  }
  if (prefilter !== null) {
    const cap = ownGet(ownGet(ownGet(doc.detectors, prefilter), 'window'), 'max_tokens');
    if (typeof cap === 'number' && maxTokens > cap) {
      throw new InvalidPolicy('l2.max_tokens exceeds prefilter window.max_tokens');
    }
  }
  const outSecrets = output.secrets === undefined ? true : output.secrets;
  const resolved = {
    policy_id: doc.policy_id,
    version: doc.version,
    policy_sha256: sha,
    tenant: key.tenant,
    type: key.type,
    composite_of: key.composite ?? null,
    channels: merged.channels ?? [...CHANNELS],
    l0: { enabled: l0.enabled ?? true, lang: l0.lang ?? 'ru' },
    normalize: { format_chars: normalize.format_chars ?? true, nfkc: normalize.nfkc ?? true },
    secrets: resolveSecrets(merged.secrets),
    l1: { packs: l1.packs ?? [], on_hit: 'escalate' },
    l2: {
      prefilter,
      judge,
      judge_coverage: l2.judge_coverage ?? 'flagged_windows',
      threshold: l2.threshold ?? 0.5,
      max_tokens: maxTokens,
      overlap_tokens: overlap,
    },
    severity_actions: merged.severity_actions,
    on_detector_error: merged.on_detector_error,
    channel_error_overrides: merged.channel_error_overrides ?? {},
    span: {
      required: true,
      max_units: span.max_units ?? 2,
      max_retries: span.max_retries ?? 1,
      on_invalid_critical_span: span.on_invalid_critical_span ?? 'hold',
    },
    output: {
      on_hit: output.on_hit ?? 'mark',
      protected: output.protected ?? [],
      urls: output.urls ?? { allow_schemes: ['https'], allow_prefixes: [] },
      secrets: isRecord(outSecrets) ? resolveSecrets(outSecrets) : outSecrets,
    },
    audit: { enabled: audit.enabled ?? true },
  };
  return deepFreeze(resolved) as unknown as ResolvedPolicy;
}

function resolveDoc(doc: Rec, sha: string, key: unknown): ResolvedPolicy {
  if (!isRecord(key)) {
    throw new MissingPolicy('key');
  }
  const tenant = ownGet(doc.tenants, key.tenant);
  const typeDef = ownGet(ownGet(tenant, 'types'), key.type);
  if (!isRecord(tenant) || !isRecord(typeDef)) {
    throw new MissingPolicy('tenant/type');
  }
  const types = tenant.types;
  const layers: unknown[] = [
    doc.defaults,
    tenant,
    ...inheritChain(types, typeDef, [key.type as string]),
    typeDef,
  ];
  const composite = key.composite;
  if (composite !== undefined && composite !== null) {
    const compDef = ownGet(typeDef.composites, composite);
    if (!isRecord(compDef)) {
      throw new MissingPolicy('composite');
    }
    layers.push(compDef);
  }
  const merged: Rec = {};
  for (const layer of layers) {
    mergeInto(merged, layer);
  }
  const channel = key.channel;
  const resolved = build(
    doc,
    sha,
    {
      tenant: key.tenant as string,
      type: key.type as string,
      composite: (composite ?? null) as string | null,
    },
    merged,
  );
  if (channel !== undefined && channel !== null) {
    if (typeof channel !== 'string' || !CHANNEL_SET.has(channel) || !(resolved.channels as readonly string[]).includes(channel)) {
      throw new MissingPolicy('channel');
    }
  }
  return resolved;
}

function resolveSafely(doc: Rec, sha: string, key: unknown): PolicyResolution {
  try {
    return { ok: true, policy: resolveDoc(doc, sha, key) };
  } catch (err) {
    if (err instanceof MissingPolicy) {
      return { ok: false, code: 'policy_missing' };
    }
    return { ok: false, code: 'policy_invalid' };
  }
}

function checkDetectors(doc: Rec): void {
  if (!isRecord(doc.detectors)) {
    return;
  }
  for (const det of Object.values(doc.detectors)) {
    const win = ownGet(det, 'window');
    if (isRecord(win) && typeof win.max_tokens === 'number' && typeof win.overlap_tokens === 'number') {
      if (win.overlap_tokens >= win.max_tokens) {
        throw new PolicyError('detector window overlap_tokens must be < max_tokens');
      }
    }
  }
}

/** Parses, validates, normalizes, hashes (normalized form), and freezes a policy. */
function prepare(raw: unknown): { doc: Rec; sha: string } {
  const parsed = parseRaw(raw);
  const verdict = validateSchema('policy', parsed);
  if (!verdict.ok) {
    throw new PolicyError(`policy document violates inguard.policy/1: ${verdict.errors.join('; ')}`);
  }
  checkDetectors(parsed);
  normalizeAliases(parsed);
  let sha: string;
  try {
    sha = sha256Canonical(parsed);
  } catch {
    throw new PolicyError('policy document is not canonicalizable');
  }
  const tenants = parsed.tenants as Rec;
  for (const [tenantName, tenant] of Object.entries(tenants)) {
    const types = (tenant as Rec).types as Rec;
    for (const [typeName, type] of Object.entries(types)) {
      const compsRaw = (type as Rec).composites;
      const comps = isRecord(compsRaw) ? Object.keys(compsRaw) : [];
      for (const name of comps) {
        const comp = (compsRaw as Rec)[name];
        if (isRecord(comp) && ('inherit' in comp || 'composites' in comp)) {
          throw new PolicyError('composites may not declare inherit or nested composites');
        }
      }
      for (const composite of [null, ...comps]) {
        const res = resolveSafely(parsed, sha, { tenant: tenantName, type: typeName, composite });
        if (!res.ok) {
          throw new PolicyError(
            `policy tenant ${JSON.stringify(tenantName)} type ${JSON.stringify(typeName)} does not resolve (${res.code})`,
          );
        }
      }
    }
  }
  deepFreeze(parsed);
  return { doc: parsed, sha };
}

/**
 * Loads and validates a YAML/JSON policy document and returns an immutable
 * handle caching `policySha256 = sha256Canonical(policyDoc)` (the normalized document).
 *
 * @param raw - YAML/JSON string or plain policy object.
 * @returns Deep-frozen `PolicyHandle` whose `policyDoc` has legacy secret aliases normalized.
 * @throws {PolicyError} With code `'policy_invalid'` on parse, schema, window, or `inherit` errors.
 */
export function loadPolicy(raw: string | PolicyDoc | Readonly<Record<string, unknown>>): PolicyHandle {
  const { doc, sha } = prepare(raw);
  const handle: PolicyHandle = Object.freeze({
    policyDoc: doc as unknown as PolicyDoc,
    policySha256: sha,
  });
  HANDLES.add(handle);
  return handle;
}

/**
 * Resolves a policy key (`{ tenant, type, composite?, channel? }`) with merge
 * precedence `defaults < tenant < inherit chain < type < composite`.
 *
 * Only handles created by `loadPolicy` in this module copy skip revalidation; any other value
 * (plain object, forged or foreign handle-shaped object) is validated and hashed fresh on every
 * call. A composite applies only to the type it is declared under.
 *
 * @param policyDoc - Loaded `PolicyHandle` or plain `PolicyDoc` object.
 * @param key - Target tenant, conversation type, optional composite and channel.
 * @returns `{ ok: true, policy }` (deep-frozen) or fail-closed `{ ok: false, code }` with
 *   `policy_missing` (unknown tenant/type/composite or unlisted channel) or `policy_invalid`.
 */
export function resolvePolicy(
  policyDoc: PolicyHandle | PolicyDoc | Readonly<Record<string, unknown>> | null | undefined,
  key: PolicyKey,
): PolicyResolution {
  if (policyDoc === null || policyDoc === undefined) {
    return { ok: false, code: 'policy_missing' };
  }
  try {
    if (typeof policyDoc === 'object' && HANDLES.has(policyDoc)) {
      const handle = policyDoc as PolicyHandle;
      return resolveSafely(handle.policyDoc as unknown as Rec, handle.policySha256, key);
    }
    const candidate: unknown =
      isRecord(policyDoc) && 'policyDoc' in policyDoc && 'policySha256' in policyDoc
        ? policyDoc.policyDoc
        : policyDoc;
    const { doc, sha } = prepare(candidate);
    return resolveSafely(doc, sha, key);
  } catch {
    return { ok: false, code: 'policy_invalid' };
  }
}
