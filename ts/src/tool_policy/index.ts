/**
 * Fail-closed, deny-by-default copilot tool policy engine and approval verifier.
 *
 * Implements UC-5 (AC-5.1..AC-5.6, Rule C-8):
 * - Missing/empty policy -> `{ verdict: 'deny', ruleId: 'policy_missing', argsSha256 }`.
 * - Schema-invalid policy, unsafe `matches`/`pattern` regex (`_redos.checkRegexSafety`),
 *   banned prototype-pollution path segments (`__proto__`/`constructor`/`prototype`),
 *   or invalid/external-`$ref` JSON Schema -> `ruleId: 'policy_invalid'`.
 * - Non-JCS `NaN`/`Infinity`/cyclic/non-JSON/hostile args, over-deep (> 64) or over-large (> 100,000
 *   nodes) args, or a tool name > 256 code points / containing line breaks
 *   -> `{ verdict: 'deny', ruleId: 'invalid_args', argsSha256: null }` (never throws).
 * - Linear DP escaped anchored globs (`*` = `[^.]+`, `**` = `.+`) across all rules;
 *   no match -> `ruleId: 'unlisted_tool'`.
 * - Recursive `deny_fields`, declarative `deny_if` (`args_schema_not`, strict own-property
 *   dot-path `missing_item` / type-exact `equals` / portable `matches`), and strict
 *   Draft 2020-12 `args_schema` (no type coercion).
 * - Precedence `deny > approve > allow` with first-rule policy-order tie-breaking,
 *   plus Rule of Two (`'A'` in `sessionLabels.labels` -- omitted/`null` `sessionLabels` is `{'A'}` --
 *   raises non-`deny` rules labelled `'C'` (or omitting labels) to the stricter of their own verdict
 *   and `rule_of_two.downgrade_action`).
 * - `verifyApproval(call, approval)` enforcing non-empty `approverId`, non-self-approval,
 *   and constant-time RFC 8785 `{ tool, args }` `argsSha256` binding.
 */

import { timingSafeEqual } from 'node:crypto';
import Ajv2020Import from 'ajv/dist/2020.js';
import type { ValidateFunction } from 'ajv';

import { canonicalJson, sha256Canonical } from '../_canonical.js';
import { checkRegexSafety } from '../_redos.js';
import { validateSchema } from '../_schemas.js';
import type { ApprovalReason } from '../_types.js';
import { __countToolPolicyCompile, __setToolPolicySchemaCacheProbe } from './_stats.js';

export type { ApprovalReason };

export type ToolLabel = 'A' | 'B' | 'C';

export const TOOL_LABELS: readonly ToolLabel[] = Object.freeze(['A', 'B', 'C']);

export type ToolVerdictKind = 'allow' | 'deny' | 'approve';

export type ToolDenyIfPredicate =
  | { readonly args_schema_not: Readonly<Record<string, unknown>> }
  | {
      readonly path: string;
      readonly op: 'missing_item' | 'equals';
      readonly value: unknown;
      readonly when_missing?: 'deny' | 'ignore';
    }
  | {
      readonly path: string;
      readonly op: 'matches';
      readonly value: string;
      readonly when_missing?: 'deny' | 'ignore';
    };

export interface RuleOfTwoConfig {
  readonly enabled: boolean;
  readonly downgrade_action: 'approve' | 'deny';
}

export interface ToolRule {
  readonly id: string;
  readonly match: string;
  readonly verdict: ToolVerdictKind;
  readonly args_schema?: Readonly<Record<string, unknown>>;
  readonly labels?: readonly ToolLabel[];
  readonly deny_fields?: readonly string[];
  readonly deny_if?: ToolDenyIfPredicate | readonly ToolDenyIfPredicate[];
}

export interface ToolPolicy {
  readonly schema: 'inguard.tool_policy/1';
  readonly on_policy_missing: 'deny';
  readonly rule_of_two?: RuleOfTwoConfig;
  readonly tools: readonly ToolRule[];
}

export interface SessionLabels {
  readonly labels: readonly ToolLabel[] | ReadonlySet<ToolLabel>;
}

export interface ToolCall {
  readonly tool: string;
  readonly args: Readonly<Record<string, unknown>>;
}

export interface ToolVerdict {
  readonly verdict: ToolVerdictKind;
  readonly ruleId: string;
  readonly argsSha256: string | null;
}

export interface Approval {
  readonly argsSha256: string;
  readonly approverId: string;
  readonly agentActorId: string;
}

export interface ApprovalResult {
  readonly verdict: 'allow' | 'deny';
  readonly reason?: ApprovalReason;
}

type Ajv2020Instance = InstanceType<typeof Ajv2020Import>;
type Ajv2020Ctor = new (opts?: Record<string, unknown>) => Ajv2020Instance;

function unwrapAjv2020(): Ajv2020Ctor {
  const raw = Ajv2020Import as unknown;
  if (typeof raw === 'function') {
    return raw as Ajv2020Ctor;
  }
  if (
    typeof raw === 'object' &&
    raw !== null &&
    'default' in raw &&
    typeof (raw as { default: unknown }).default === 'function'
  ) {
    return (raw as { default: Ajv2020Ctor }).default;
  }
  throw new Error('Failed to unwrap Ajv2020 constructor from ajv/dist/2020');
}

const Ajv2020 = unwrapAjv2020();

const TOOL_LABEL_SET: ReadonlySet<string> = new Set(TOOL_LABELS);
const BANNED_PATH_SEGMENTS: ReadonlySet<string> = new Set(['__proto__', 'constructor', 'prototype']);
/**
 * `Object.prototype` member names: ajv treats them as present (inherited) or mishandles them, so
 * they are rejected as own keys of `args` and as schema property/required names (parity with Python).
 */
const RESERVED_KEYS: ReadonlySet<string> = new Set([
  'constructor', '__proto__', 'toString', 'valueOf', 'hasOwnProperty', 'isPrototypeOf',
  'propertyIsEnumerable', 'toLocaleString', '__defineGetter__', '__defineSetter__',
  '__lookupGetter__', '__lookupSetter__',
]);
const DOT_PATH_RE = /^\$(?:\.[A-Za-z_][A-Za-z0-9_-]*)+$/;
const HEX64_RE = /^[0-9a-f]{64}$/;
const LINE_BREAK_RE = /[\r\n\u2028\u2029\u0085]/;
const TRIM_RE = /^[\p{White_Space}\p{Cf}]+|[\p{White_Space}\p{Cf}]+$/gu;
const META_SCHEMA = 'https://json-schema.org/draft/2020-12/schema';
const MAX_JSON_DEPTH = 64;
const MAX_JSON_NODES = 100_000;
const MAX_TOOL_NAME_CODE_POINTS = 256;
// Rule C-14 (Task 002-31, operator decision 2026-12-02): the compiled-policy cache is Python-only
// (`TOOL_POLICY_CACHE_MAX_ENTRIES = 64` there). TS compiles the policy on every `check` call: its
// compile is cheap (`compileUserSchema` caches schemas by content), and a digest per call cost more.
/** Local `$ref` pointers only; no percent-encoding or exotic characters (parity with Python `referencing`). */
const LOCAL_REF_RE = /^#(?:\/(?:[A-Za-z0-9_$.-]|~[01])*)+$/;
const ARRAY_INDEX_RE = /^(?:0|[1-9][0-9]*)$/;
/**
 * Conservative Draft 2020-12 keyword allow-list on which `ajv` and `jsonschema` agree
 * (identical in the Python runtime). Annotation-dependent keywords (`unevaluated*`, `contains`,
 * `dependentSchemas`), `format`, and `multipleOf` are rejected.
 */
const SCHEMA_KEYWORDS: ReadonlySet<string> = new Set([
  '$schema', '$ref', '$defs', '$comment', 'title', 'description',
  'type', 'enum', 'const', 'minimum', 'maximum', 'exclusiveMinimum', 'exclusiveMaximum',
  'minLength', 'maxLength', 'pattern', 'minItems', 'maxItems', 'uniqueItems',
  'minProperties', 'maxProperties', 'required', 'dependentRequired',
  'allOf', 'anyOf', 'oneOf', 'not', 'if', 'then', 'else',
  'prefixItems', 'items', 'properties', 'patternProperties', 'additionalProperties', 'propertyNames',
]);
const SCHEMA_VALUED_KEYWORDS: ReadonlySet<string> = new Set([
  'not', 'if', 'then', 'else', 'items', 'additionalProperties', 'propertyNames',
]);
const SCHEMA_ARRAY_KEYWORDS: ReadonlySet<string> = new Set(['allOf', 'anyOf', 'oneOf', 'prefixItems']);
const SCHEMA_MAP_KEYWORDS: ReadonlySet<string> = new Set(['properties', 'patternProperties', '$defs']);

const MAX_SCHEMA_CACHE = 256;

const VERDICT_RANK: Readonly<Record<ToolVerdictKind, number>> = Object.freeze({
  allow: 0,
  approve: 1,
  deny: 2,
});

const schemaCache = new Map<string, ValidateFunction>();
__setToolPolicySchemaCacheProbe(() => schemaCache.values());

type GlobToken = { readonly kind: 'lit'; readonly ch: string } | { readonly kind: 'star' | 'globstar' };

type CompiledDenyIf =
  | { readonly kind: 'args_schema_not'; readonly validate: ValidateFunction }
  | {
      readonly kind: 'path';
      readonly segments: readonly string[];
      readonly op: 'missing_item' | 'equals';
      readonly value: unknown;
      readonly whenMissing: 'deny' | 'ignore';
    }
  | {
      readonly kind: 'matches';
      readonly segments: readonly string[];
      readonly regex: RegExp;
      readonly whenMissing: 'deny' | 'ignore';
    };

interface CompiledRule {
  readonly id: string;
  readonly globTokens: readonly GlobToken[];
  readonly verdict: ToolVerdictKind;
  readonly labels: readonly ToolLabel[];
  readonly denyFields: ReadonlySet<string>;
  readonly denyIf: readonly CompiledDenyIf[];
  readonly argsSchema: ValidateFunction | null;
}

interface CompiledPolicy {
  readonly ruleOfTwo: RuleOfTwoConfig;
  readonly rules: readonly CompiledRule[];
}

function isPlainRecord(val: unknown): val is Record<string, unknown> {
  if (val === null || typeof val !== 'object' || Array.isArray(val)) {
    return false;
  }
  const proto = Object.getPrototypeOf(val);
  return proto === Object.prototype || proto === null;
}

function makeVerdict(verdict: ToolVerdictKind, ruleId: string, argsSha256: string | null): ToolVerdict {
  return Object.freeze({ verdict, ruleId, argsSha256 });
}

function makeApprovalResult(verdict: 'allow' | 'deny', reason?: ApprovalReason): ApprovalResult {
  return reason === undefined ? Object.freeze({ verdict }) : Object.freeze({ verdict, reason });
}

/**
 * Copies a value into plain JSON containers, reading every property exactly once.
 * Returns `undefined` for non-JSON values (undefined/NaN/Infinity/cycles/non-plain objects/
 * depth > 64/nodes > 100,000). May throw for hostile getters/proxies; callers must catch.
 */
function snapshotStrictJson(
  root: unknown,
  rejectReserved = false,
): { readonly value: unknown } | undefined {
  const ancestors = new Set<object>();
  let visited = 0;
  const FAIL = Symbol('fail');

  const walk = (node: unknown, depth: number): unknown => {
    visited += 1;
    if (visited > MAX_JSON_NODES || depth > MAX_JSON_DEPTH) return FAIL;
    if (node === null) return null;
    const t = typeof node;
    if (t === 'string' || t === 'boolean') return node;
    if (t === 'number') return Number.isFinite(node) ? node : FAIL;
    if (t !== 'object') return FAIL;
    const obj = node as object;
    if (ancestors.has(obj)) return FAIL;
    ancestors.add(obj);
    try {
      if (Array.isArray(obj)) {
        const out: unknown[] = [];
        for (const item of obj) {
          const copied = walk(item, depth + 1);
          if (copied === FAIL) return FAIL;
          out.push(copied);
        }
        return out;
      }
      if (!isPlainRecord(obj)) return FAIL;
      const out: Record<string, unknown> = {};
      for (const key of Object.keys(obj)) {
        if (rejectReserved && RESERVED_KEYS.has(key)) return FAIL;
        const copied = walk(obj[key], depth + 1);
        if (copied === FAIL) return FAIL;
        // defineProperty keeps an own `__proto__` key as data instead of invoking the prototype setter.
        Object.defineProperty(out, key, {
          value: copied,
          enumerable: true,
          writable: true,
          configurable: true,
        });
      }
      return out;
    } finally {
      ancestors.delete(obj);
    }
  };

  const result = walk(root, 0);
  return result === FAIL ? undefined : { value: result };
}

function isValidToolName(tool: string): boolean {
  // UTF-16 length >= code-point count, so > 2 * limit units always exceeds the limit (O(1) pre-check).
  if (tool.length > MAX_TOOL_NAME_CODE_POINTS * 2) return false;
  if (LINE_BREAK_RE.test(tool)) return false;
  let count = 0;
  for (const _ of tool) {
    count += 1;
    if (count > MAX_TOOL_NAME_CODE_POINTS) return false;
  }
  return true;
}

interface CallSnapshot {
  readonly tool: string;
  readonly args: Record<string, unknown>;
  readonly argsSha256: string;
}

/** Snapshots and hashes a call once; returns `null` for any invalid or hostile call (never throws). */
function snapshotCall(call: unknown): CallSnapshot | null {
  try {
    if (!isPlainRecord(call)) return null;
    const tool = call.tool;
    if (typeof tool !== 'string' || !isValidToolName(tool)) return null;
    const snap = snapshotStrictJson(call.args, true);
    if (snap === undefined || !isPlainRecord(snap.value)) return null;
    const args = snap.value;
    return { tool, args, argsSha256: sha256Canonical({ tool, args }) };
  } catch {
    return null;
  }
}

function tokenizeGlob(pattern: string): readonly GlobToken[] {
  const tokens: GlobToken[] = [];
  let i = 0;
  const n = pattern.length;
  while (i < n) {
    if (pattern[i] === '*') {
      let count = 0;
      while (i < n && pattern[i] === '*') {
        count += 1;
        i += 1;
      }
      tokens.push({ kind: count >= 2 ? 'globstar' : 'star' });
    } else {
      tokens.push({ kind: 'lit', ch: pattern[i]! });
      i += 1;
    }
  }
  return tokens;
}

/** O(T * P) anchored glob matcher: `*` = `[^.]+`, `**` = `.+` (immune to ReDoS; `tool` is pre-bounded). */
function matchToolGlob(tool: string, tokens: readonly GlobToken[]): boolean {
  if (tool.length === 0) {
    return false;
  }
  const tLen = tool.length;
  let prev = new Uint8Array(tLen + 1);
  prev[0] = 1;

  for (const tok of tokens) {
    const curr = new Uint8Array(tLen + 1);
    let any = false;
    if (tok.kind === 'lit') {
      for (let j = 0; j < tLen; j += 1) {
        if (prev[j] === 1 && tool[j] === tok.ch) {
          curr[j + 1] = 1;
          any = true;
        }
      }
    } else if (tok.kind === 'star') {
      for (let j = 0; j < tLen; j += 1) {
        if (tool[j] !== '.' && (prev[j] === 1 || curr[j] === 1)) {
          curr[j + 1] = 1;
          any = true;
        }
      }
    } else {
      // globstar: matches 1+ characters across dots
      for (let j = 0; j < tLen; j += 1) {
        if (prev[j] === 1 || curr[j] === 1) {
          curr[j + 1] = 1;
          any = true;
        }
      }
    }
    if (!any) return false;
    prev = curr;
  }

  return prev[tLen] === 1;
}

/** Resolves a local JSON pointer `$ref`; returns `{ target }` or `undefined` when it does not resolve. */
function resolveLocalRef(
  root: Record<string, unknown>,
  pointer: string,
): { readonly target: unknown } | undefined {
  if (!LOCAL_REF_RE.test(pointer)) return undefined;
  let cur: unknown = root;
  for (const rawPart of pointer.slice(2).split('/')) {
    const seg = rawPart.replace(/~1/g, '/').replace(/~0/g, '~');
    if (Array.isArray(cur)) {
      if (!ARRAY_INDEX_RE.test(seg)) return undefined;
      const idx = Number.parseInt(seg, 10);
      if (idx >= cur.length) return undefined;
      cur = cur[idx];
    } else if (isPlainRecord(cur)) {
      if (!Object.hasOwn(cur, seg)) return undefined;
      cur = cur[seg];
    } else {
      return undefined;
    }
  }
  return { target: cur };
}

/** Every `$ref` must resolve locally to an object/boolean schema and not form a pure `$ref` cycle. */
function validateRef(root: Record<string, unknown>, ref: unknown, positions: ReadonlySet<string>): boolean {
  const seen = new Set<unknown>();
  let current: unknown = ref;
  for (;;) {
    // The target must be a schema position recorded by the keyword walk (not `$defs`, `default`, ...).
    if (typeof current !== 'string' || !positions.has(current)) return false;
    const resolved = resolveLocalRef(root, current);
    if (resolved === undefined) return false;
    const target = resolved.target;
    if (typeof target === 'boolean') return true;
    if (!isPlainRecord(target)) return false;
    if (!Object.hasOwn(target, '$ref')) return true;
    if (seen.has(target)) return false;
    seen.add(target);
    current = target.$ref;
  }
}

function escapePointerSegment(seg: string): string {
  return seg.replace(/~/g, '~0').replace(/\//g, '~1');
}

/**
 * Schema-aware keyword allow-list walk (property names and `enum`/`const` data are not keywords).
 * Records the JSON pointer of every schema position in `positions` for `$ref` target validation.
 */
function validateSchemaKeywords(schema: unknown, pointer: string, positions: Set<string>): boolean {
  positions.add(pointer);
  if (typeof schema === 'boolean') return true;
  if (!isPlainRecord(schema)) return false;
  for (const key of Object.keys(schema)) {
    if (!SCHEMA_KEYWORDS.has(key)) return false;
    const val = schema[key];
    const child = `${pointer}/${escapePointerSegment(key)}`;
    if (SCHEMA_VALUED_KEYWORDS.has(key)) {
      if (!validateSchemaKeywords(val, child, positions)) return false;
    } else if (SCHEMA_ARRAY_KEYWORDS.has(key)) {
      if (!Array.isArray(val)) return false;
      for (let i = 0; i < val.length; i += 1) {
        if (!validateSchemaKeywords(val[i], `${child}/${i}`, positions)) return false;
      }
    } else if (SCHEMA_MAP_KEYWORDS.has(key)) {
      if (!isPlainRecord(val)) return false;
      for (const subKey of Object.keys(val)) {
        if (key === 'properties' && RESERVED_KEYS.has(subKey)) return false;
        if (!validateSchemaKeywords(val[subKey], `${child}/${escapePointerSegment(subKey)}`, positions)) {
          return false;
        }
      }
    }
    if (key === 'required' && Array.isArray(val) && val.some((n) => typeof n === 'string' && RESERVED_KEYS.has(n))) {
      return false;
    }
    if (key === 'dependentRequired' && isPlainRecord(val)) {
      for (const trigger of Object.keys(val)) {
        const needed = val[trigger];
        if (RESERVED_KEYS.has(trigger)) return false;
        if (Array.isArray(needed) && needed.some((n) => typeof n === 'string' && RESERVED_KEYS.has(n))) return false;
      }
    }
  }
  return true;
}

function validateUserSchemaSafety(root: unknown): boolean {
  if (!isPlainRecord(root)) return false;
  const positions = new Set<string>();
  if (!validateSchemaKeywords(root, '#', positions)) return false;
  const ancestors = new Set<object>();
  let visited = 0;

  const walk = (node: unknown, depth: number): boolean => {
    visited += 1;
    if (visited > MAX_JSON_NODES || depth > MAX_JSON_DEPTH) return false;
    if (node === null || typeof node !== 'object') {
      return typeof node !== 'number' || Number.isFinite(node);
    }
    if (ancestors.has(node)) return false;
    ancestors.add(node);
    if (Array.isArray(node)) {
      for (const item of node) {
        if (!walk(item, depth + 1)) {
          ancestors.delete(node);
          return false;
        }
      }
      ancestors.delete(node);
      return true;
    }
    if (!isPlainRecord(node)) {
      ancestors.delete(node);
      return false;
    }

    if (Object.hasOwn(node, '$ref') && !validateRef(root, node.$ref, positions)) {
      ancestors.delete(node);
      return false;
    }
    if (Object.hasOwn(node, '$dynamicRef') || Object.hasOwn(node, '$id')) {
      ancestors.delete(node);
      return false;
    }
    if (Object.hasOwn(node, '$schema')) {
      if (node.$schema !== META_SCHEMA) {
        ancestors.delete(node);
        return false;
      }
    }
    if (Object.hasOwn(node, 'pattern') && typeof node.pattern === 'string') {
      if (!checkRegexSafety(node.pattern).ok) {
        ancestors.delete(node);
        return false;
      }
    }
    if (Object.hasOwn(node, 'patternProperties') && isPlainRecord(node.patternProperties)) {
      for (const patKey of Object.keys(node.patternProperties)) {
        if (!checkRegexSafety(patKey).ok) {
          ancestors.delete(node);
          return false;
        }
      }
    }

    for (const k of Object.keys(node)) {
      if (!walk(node[k], depth + 1)) {
        ancestors.delete(node);
        return false;
      }
    }
    ancestors.delete(node);
    return true;
  };

  return walk(root, 0);
}

function compileUserSchema(rawSchema: Readonly<Record<string, unknown>>): ValidateFunction | null {
  if (!validateUserSchemaSafety(rawSchema)) {
    return null;
  }
  let cacheKey: string;
  try {
    cacheKey = canonicalJson(rawSchema);
  } catch {
    return null;
  }
  const cached = schemaCache.get(cacheKey);
  if (cached !== undefined) {
    schemaCache.delete(cacheKey);
    schemaCache.set(cacheKey, cached);
    return cached;
  }

  try {
    const ajv = new Ajv2020({
      allErrors: false,
      strict: false,
      logger: false,
      ownProperties: true,
      coerceTypes: false,
      useDefaults: false,
      removeAdditional: false,
      validateSchema: true,
    });
    // Ajv2020 forces `unevaluated: true`, which makes its generated code track evaluated properties
    // and can emit undefined variables (`props0`) for allowed keyword combinations. `unevaluated*`
    // keywords are rejected at load, so the tracking is disabled.
    ajv.opts.unevaluated = false;
    const fn = ajv.compile(structuredClone(rawSchema));
    if (schemaCache.size >= MAX_SCHEMA_CACHE) {
      const oldest = schemaCache.keys().next().value;
      if (oldest !== undefined) schemaCache.delete(oldest);
    }
    schemaCache.set(cacheKey, fn);
    return fn;
  } catch {
    return null;
  }
}

function parseDotPath(pathStr: string): readonly string[] | null {
  if (!DOT_PATH_RE.test(pathStr)) return null;
  const segments = pathStr.slice(2).split('.');
  for (const seg of segments) {
    if (BANNED_PATH_SEGMENTS.has(seg)) {
      return null;
    }
  }
  return segments;
}

function compilePolicy(rawPolicy: Record<string, unknown>): CompiledPolicy | null {
  __countToolPolicyCompile();
  const sv = validateSchema('tool-policy', rawPolicy);
  if (!sv.ok) {
    return null;
  }

  const rawRot = rawPolicy.rule_of_two as RuleOfTwoConfig | undefined;
  const ruleOfTwo: RuleOfTwoConfig =
    rawRot !== undefined
      ? { enabled: rawRot.enabled, downgrade_action: rawRot.downgrade_action }
      : { enabled: true, downgrade_action: 'approve' };

  const rawTools = rawPolicy.tools as readonly ToolRule[];
  const compiledRules: CompiledRule[] = [];
  const seenIds = new Set<string>();

  for (const rule of rawTools) {
    if (seenIds.has(rule.id)) return null;
    seenIds.add(rule.id);
    const globTokens = tokenizeGlob(rule.match);
    const labels: readonly ToolLabel[] =
      rule.labels !== undefined
        ? [...rule.labels]
        : rule.verdict === 'deny'
          ? []
          : ['C'];
    const denyFields = new Set<string>(rule.deny_fields ?? []);

    let argsSchemaFn: ValidateFunction | null = null;
    if (rule.args_schema !== undefined) {
      argsSchemaFn = compileUserSchema(rule.args_schema);
      if (argsSchemaFn === null) return null;
    }

    const compiledDenyIf: CompiledDenyIf[] = [];
    if (rule.deny_if !== undefined) {
      const preds = Array.isArray(rule.deny_if) ? rule.deny_if : [rule.deny_if];
      for (const pred of preds) {
        if ('args_schema_not' in pred) {
          const fn = compileUserSchema(pred.args_schema_not);
          if (fn === null) return null;
          compiledDenyIf.push({ kind: 'args_schema_not', validate: fn });
        } else {
          const segments = parseDotPath(pred.path);
          if (segments === null) return null;
          const whenMissing: 'deny' | 'ignore' = pred.when_missing ?? 'deny';
          if (pred.op === 'matches') {
            if (typeof pred.value !== 'string') return null;
            if (!checkRegexSafety(pred.value).ok) return null;
            let compiledRe: RegExp;
            try {
              compiledRe = new RegExp(pred.value, 'u');
            } catch {
              return null;
            }
            compiledDenyIf.push({
              kind: 'matches',
              segments,
              regex: compiledRe,
              whenMissing,
            });
          } else {
            compiledDenyIf.push({
              kind: 'path',
              segments,
              op: pred.op,
              value: pred.value,
              whenMissing,
            });
          }
        }
      }
    }

    compiledRules.push({
      id: rule.id,
      globTokens,
      verdict: rule.verdict,
      labels,
      denyFields,
      denyIf: compiledDenyIf,
      argsSchema: argsSchemaFn,
    });
  }

  return { ruleOfTwo, rules: compiledRules };
}

function hasDeniedField(root: Record<string, unknown>, denyFields: ReadonlySet<string>): boolean {
  if (denyFields.size === 0) return false;
  const stack: unknown[] = [root];
  while (stack.length > 0) {
    const cur = stack.pop();
    if (Array.isArray(cur)) {
      for (let i = 0; i < cur.length; i += 1) {
        stack.push(cur[i]);
      }
    } else if (isPlainRecord(cur)) {
      for (const key of Object.keys(cur)) {
        if (denyFields.has(key)) {
          return true;
        }
        stack.push(cur[key]);
      }
    }
  }
  return false;
}

type PathResolution =
  | { readonly kind: 'found'; readonly value: unknown }
  | { readonly kind: 'missing' }
  | { readonly kind: 'blocked' };

/**
 * `missing`: an own key is absent at some step. `blocked`: a present intermediate value is not a
 * plain object (null/string/number/array), so the path cannot be traversed.
 */
function resolveOwnDotPath(args: Record<string, unknown>, segments: readonly string[]): PathResolution {
  let cur: unknown = args;
  for (const seg of segments) {
    if (BANNED_PATH_SEGMENTS.has(seg)) {
      return { kind: 'missing' };
    }
    if (!isPlainRecord(cur)) {
      return { kind: 'blocked' };
    }
    if (!Object.hasOwn(cur, seg)) {
      return { kind: 'missing' };
    }
    cur = cur[seg];
  }
  return { kind: 'found', value: cur };
}

function strictJsonEqual(a: unknown, b: unknown): boolean {
  if (a === b) return true;
  if (a === null || b === null) return false;
  if (typeof a !== typeof b) return false;
  if (typeof a !== 'object') return false;
  if (Array.isArray(a) || Array.isArray(b)) {
    if (!Array.isArray(a) || !Array.isArray(b) || a.length !== b.length) return false;
    for (let i = 0; i < a.length; i += 1) {
      if (!strictJsonEqual(a[i], b[i])) return false;
    }
    return true;
  }
  if (!isPlainRecord(a) || !isPlainRecord(b)) return false;
  const keysA = Object.keys(a);
  const keysB = Object.keys(b);
  if (keysA.length !== keysB.length) return false;
  for (const k of keysA) {
    if (!Object.hasOwn(b, k) || !strictJsonEqual(a[k], b[k])) return false;
  }
  return true;
}

/** Clears `errors` on a cached validator and on every `$ref` sub-validator ajv compiled for it. */
function clearValidatorErrors(fn: ValidateFunction): void {
  const seen = new Set<unknown>();
  const stack: unknown[] = [fn];
  while (stack.length > 0) {
    const cur = stack.pop();
    if (typeof cur !== 'function' || seen.has(cur)) continue;
    seen.add(cur);
    const v = cur as { errors?: unknown; schemaEnv?: { refs?: Record<string, unknown> } };
    v.errors = null;
    for (const ref of Object.values(v.schemaEnv?.refs ?? {})) {
      stack.push(typeof ref === 'function' ? ref : (ref as { validate?: unknown } | null)?.validate);
    }
  }
}

/**
 * Runs a cached ajv validator and clears its `errors` and those of its `$ref` sub-validators: after
 * a failing call ajv keeps the error objects (`instancePath`, `params`) on the validator, which would
 * keep the args key names reachable from the module-level schema cache.
 */
function runValidator(fn: ValidateFunction, args: Record<string, unknown>): boolean {
  try {
    return Boolean(fn(args));
  } finally {
    clearValidatorErrors(fn);
  }
}

function evaluateDenyIf(pred: CompiledDenyIf, args: Record<string, unknown>): boolean {
  if (pred.kind === 'args_schema_not') {
    try {
      return !runValidator(pred.validate, args);
    } catch {
      return true;
    }
  }

  const resolved = resolveOwnDotPath(args, pred.segments);
  if (resolved.kind === 'blocked') {
    return true;
  }
  if (resolved.kind === 'missing') {
    return pred.whenMissing === 'deny';
  }

  const actual = resolved.value;
  if (pred.kind === 'matches') {
    // A present non-string target can never satisfy a string safety regex: fail closed.
    return typeof actual !== 'string' || pred.regex.test(actual);
  }

  if (pred.op === 'missing_item') {
    if (!Array.isArray(actual)) {
      return true;
    }
    for (const item of actual) {
      if (strictJsonEqual(item, pred.value)) {
        return false;
      }
    }
    return true;
  }

  // pred.op === 'equals'
  return strictJsonEqual(actual, pred.value);
}

function extractSessionLabels(sessionLabels: SessionLabels | null | undefined): ReadonlySet<ToolLabel> {
  if (sessionLabels === undefined || sessionLabels === null) {
    // Fail closed: unknown session state is treated as tainted (`A` = untrusted read).
    return new Set<ToolLabel>(['A']);
  }
  if (!isPlainRecord(sessionLabels)) {
    throw new TypeError('Expected SessionLabels object for sessionLabels');
  }
  const raw = sessionLabels.labels;
  let iterable: Iterable<unknown>;
  if (Array.isArray(raw) || raw instanceof Set) {
    iterable = raw;
  } else {
    throw new TypeError('Expected array or Set for sessionLabels.labels');
  }
  const out = new Set<ToolLabel>();
  for (const item of iterable) {
    if (typeof item !== 'string' || !TOOL_LABEL_SET.has(item)) {
      throw new RangeError(`Invalid ToolLabel: ${String(item)}`);
    }
    out.add(item as ToolLabel);
  }
  return out;
}

/**
 * Evaluates a copilot tool call against a deny-by-default `ToolPolicy` and
 * current `SessionLabels` (Rule of Two `A`/`B`/`C`).
 *
 * Never throws on hostile `call`/`policy` values (invalid input is denied); invalid `sessionLabels`
 * values (trusted caller input) raise `TypeError`/`RangeError`.
 *
 * @param call - Candidate tool invocation `{ tool, args }`.
 * @param policy - Tool policy document (`null`/`undefined`/empty denies fail-closed).
 * @param sessionLabels - Current session labels; omitted/`null` is evaluated as `{ labels: ['A'] }`.
 * @returns Frozen `ToolVerdict` (`{ verdict, ruleId, argsSha256 }`).
 */
export function check(
  call: ToolCall,
  policy: ToolPolicy | Readonly<Record<string, unknown>> | null | undefined,
  sessionLabels?: SessionLabels | null,
): ToolVerdict {
  const labels = extractSessionLabels(sessionLabels);
  const snap = snapshotCall(call);
  if (snap === null) {
    return makeVerdict('deny', 'invalid_args', null);
  }
  const { tool, args, argsSha256 } = snap;

  let compiled: CompiledPolicy | null;
  try {
    if (policy === null || policy === undefined) {
      return makeVerdict('deny', 'policy_missing', argsSha256);
    }
    if (!isPlainRecord(policy)) {
      return makeVerdict('deny', 'policy_invalid', argsSha256);
    }
    if (Object.keys(policy).length === 0) {
      return makeVerdict('deny', 'policy_missing', argsSha256);
    }
    const policySnap = snapshotStrictJson(policy);
    compiled =
      policySnap !== undefined && isPlainRecord(policySnap.value) ? compilePolicy(policySnap.value) : null;
  } catch {
    compiled = null;
  }
  if (compiled === null) {
    return makeVerdict('deny', 'policy_invalid', argsSha256);
  }

  const hasUntrustedRead = labels.has('A');

  let bestVerdict: ToolVerdictKind | null = null;
  let bestRuleId: string | null = null;

  for (const rule of compiled.rules) {
    if (!matchToolGlob(tool, rule.globTokens)) {
      continue;
    }

    let effective: ToolVerdictKind = rule.verdict;
    if (effective !== 'deny') {
      if (hasDeniedField(args, rule.denyFields)) {
        effective = 'deny';
      }
      if (effective !== 'deny') {
        for (const pred of rule.denyIf) {
          if (evaluateDenyIf(pred, args)) {
            effective = 'deny';
            break;
          }
        }
      }
      if (effective !== 'deny' && rule.argsSchema !== null) {
        let valid = false;
        try {
          valid = runValidator(rule.argsSchema, args);
        } catch {
          valid = false;
        }
        if (!valid) {
          effective = 'deny';
        }
      }
      if (
        effective !== 'deny' &&
        compiled.ruleOfTwo.enabled &&
        hasUntrustedRead &&
        rule.labels.includes('C') &&
        VERDICT_RANK[compiled.ruleOfTwo.downgrade_action] > VERDICT_RANK[effective]
      ) {
        // Stricter-of: an `approve` rule labelled `C` becomes `deny` when `downgrade_action` is `deny`.
        effective = compiled.ruleOfTwo.downgrade_action;
      }
    }

    if (bestVerdict === null || VERDICT_RANK[effective] > VERDICT_RANK[bestVerdict]) {
      bestVerdict = effective;
      bestRuleId = rule.id;
    }
  }

  if (bestVerdict === null || bestRuleId === null) {
    return makeVerdict('deny', 'unlisted_tool', argsSha256);
  }

  return makeVerdict(bestVerdict, bestRuleId, argsSha256);
}

/**
 * Verifies a human approval bound to canonical RFC 8785 `{ tool, args }`
 * `argsSha256`, non-empty `approverId` (after trimming Unicode `White_Space`/`Cf`), and
 * non-self-approval (exact, case-sensitive comparison of the trimmed identities).
 *
 * `approval` is trusted caller input; a hostile `approval` object may throw.
 *
 * @param call - Tool invocation to authorize.
 * @param approval - Approval payload carrying `argsSha256`, `approverId`, `agentActorId`.
 * @returns Frozen `ApprovalResult` (`{ verdict: 'allow' }` or `{ verdict: 'deny', reason }`).
 */
export function verifyApproval(call: ToolCall, approval: Approval): ApprovalResult {
  if (!isPlainRecord(approval) || typeof approval.approverId !== 'string') {
    return makeApprovalResult('deny', 'empty_approver_id');
  }
  const approverTrimmed = approval.approverId.replace(TRIM_RE, '');
  if (approverTrimmed.length === 0) {
    return makeApprovalResult('deny', 'empty_approver_id');
  }

  if (typeof approval.agentActorId !== 'string') {
    return makeApprovalResult('deny', 'self_approval_forbidden');
  }
  const actorTrimmed = approval.agentActorId.replace(TRIM_RE, '');
  if (actorTrimmed.length === 0 || approverTrimmed === actorTrimmed) {
    return makeApprovalResult('deny', 'self_approval_forbidden');
  }

  if (typeof approval.argsSha256 !== 'string' || !HEX64_RE.test(approval.argsSha256)) {
    return makeApprovalResult('deny', 'args_sha256_mismatch');
  }

  const expectedSha = snapshotCall(call)?.argsSha256 ?? null;
  if (expectedSha === null) {
    return makeApprovalResult('deny', 'args_sha256_mismatch');
  }

  const aBuf = Buffer.from(approval.argsSha256, 'ascii');
  const bBuf = Buffer.from(expectedSha, 'ascii');
  if (aBuf.length !== bBuf.length || !timingSafeEqual(aBuf, bBuf)) {
    return makeApprovalResult('deny', 'args_sha256_mismatch');
  }

  return makeApprovalResult('allow');
}

/**
 * Namespace export matching `ARCHITECTURE.md` §5.1 (`toolPolicy.check`, `toolPolicy.verifyApproval`).
 */
export const toolPolicy = Object.freeze({
  check,
  verifyApproval,
});
