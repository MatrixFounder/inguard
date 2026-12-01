import fs from 'node:fs';
import Ajv2020Import from 'ajv/dist/2020.js';
import type { ErrorObject, ValidateFunction } from 'ajv';
import { resolvePackagePath } from './_pkgRoot.js';

export type SchemaName =
  | 'policy'
  | 'finding'
  | 'decision'
  | 'audit'
  | 'tool-policy'
  | 'judge-response'
  | 'sidecar-score'
  | 'rules'
  | 'doc';

export const SCHEMA_NAMES: readonly SchemaName[] = Object.freeze([
  'policy',
  'finding',
  'decision',
  'audit',
  'tool-policy',
  'judge-response',
  'sidecar-score',
  'rules',
  'doc',
]);

const SCHEMA_FILES: Readonly<Record<SchemaName, string>> = Object.freeze({
  policy: 'policy.schema.json',
  finding: 'finding.schema.json',
  decision: 'decision.schema.json',
  audit: 'audit.schema.json',
  'tool-policy': 'tool-policy.schema.json',
  'judge-response': 'judge-response.schema.json',
  'sidecar-score': 'sidecar-score.schema.json',
  rules: 'rules.schema.json',
  doc: 'doc.schema.json',
});

export interface SchemaValidationResult {
  readonly ok: boolean;
  readonly errors: readonly string[];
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
const ajv = new Ajv2020({
  allErrors: true,
  strict: true,
  allowUnionTypes: true,
});

const rawSchemas = new Map<SchemaName, Record<string, unknown>>();
const compiledRoot = new Map<SchemaName, ValidateFunction>();
const compiledDefs = new Map<string, ValidateFunction>();

// Two-pass load: register all schemas first so cross-schema $refs resolve regardless of order.
for (const name of SCHEMA_NAMES) {
  const filePath = resolvePackagePath('schemas', SCHEMA_FILES[name]);
  const parsed = JSON.parse(fs.readFileSync(filePath, 'utf8')) as Record<string, unknown>;
  const schemaId = parsed['$id'];
  if (typeof schemaId !== 'string') {
    throw new Error(`Schema ${name} is missing string $id`);
  }
  rawSchemas.set(name, structuredClone(parsed));
  ajv.addSchema(parsed);
}

for (const name of SCHEMA_NAMES) {
  const schema = rawSchemas.get(name)!;
  const schemaId = schema['$id'] as string;
  const validate = ajv.getSchema(schemaId);
  if (!validate) {
    throw new Error(`Failed to compile schema ${name} (${schemaId})`);
  }
  compiledRoot.set(name, validate);
}

function formatErrors(errors: readonly ErrorObject[] | null | undefined): string[] {
  if (!errors || errors.length === 0) {
    return [];
  }
  return errors.map((e) => {
    const loc = e.instancePath || '/';
    return `${loc}: ${e.message ?? e.keyword}`;
  });
}

const NESTING_ERROR = '/: nesting too deep to validate';

/**
 * Checks a payload in O(N) for cyclic references and non-finite numbers
 * (`NaN` / `Infinity`), allowing legitimate shared DAG references.
 *
 * Iterative (explicit stack) so attacker-controlled nesting depth can never
 * exhaust the JS call stack.
 */
function checkPayloadSafety(value: unknown): string | null {
  const ancestors = new Set<object>();
  const clean = new Set<object>();
  const stack: { node: object; items: unknown[]; idx: number }[] = [];

  // Returns an error string, or null after (possibly) pushing a frame for `node`.
  function visit(node: unknown): string | null {
    if (typeof node === 'number') {
      return Number.isFinite(node)
        ? null
        : '/: contains non-finite number (NaN or Infinity)';
    }
    if (typeof node !== 'object' || node === null) {
      return null;
    }
    if (ancestors.has(node)) {
      return '/: contains cyclic reference';
    }
    if (clean.has(node)) {
      return null;
    }
    ancestors.add(node);
    stack.push({
      node,
      items: Array.isArray(node) ? node : Object.values(node),
      idx: 0,
    });
    return null;
  }

  const rootErr = visit(value);
  if (rootErr !== null) {
    return rootErr;
  }
  while (stack.length > 0) {
    const frame = stack[stack.length - 1]!;
    if (frame.idx >= frame.items.length) {
      stack.pop();
      ancestors.delete(frame.node);
      clean.add(frame.node);
      continue;
    }
    const err = visit(frame.items[frame.idx++]);
    if (err !== null) {
      return err;
    }
  }
  return null;
}

/**
 * Returns a deep clone of the parsed JSON Schema document for a bundled
 * `inguard` contract so caller mutations never corrupt cached schemas.
 *
 * @param name - Canonical schema name.
 * @returns Deep-cloned schema object.
 * @throws {Error} When `name` is not a registered schema.
 */
export function getSchema(name: SchemaName): Record<string, unknown> {
  const schema = rawSchemas.get(name);
  if (!schema) {
    throw new Error(`Unknown schema name: ${String(name)}`);
  }
  return structuredClone(schema);
}

/**
 * Validates `payload` against one of the nine Draft 2020-12 `inguard` JSON
 * Schemas (or an optional `$defs/<defName>` sub-schema).
 *
 * @param name - Canonical schema name.
 * @param payload - Untrusted value to validate.
 * @param defName - Optional `$defs` entry name (e.g. `'score_request'`).
 * @returns `{ ok, errors }` validation verdict.
 * @throws {Error} When `name` or `defName` is unknown.
 */
export function validateSchema(
  name: SchemaName,
  payload: unknown,
  defName?: string,
): SchemaValidationResult {
  const schema = rawSchemas.get(name);
  if (!schema) {
    throw new Error(`Unknown schema name: ${String(name)}`);
  }

  let safetyError: string | null;
  try {
    safetyError = checkPayloadSafety(payload);
  } catch (err) {
    if (err instanceof RangeError) {
      return { ok: false, errors: [NESTING_ERROR] };
    }
    throw err;
  }
  if (safetyError !== null) {
    return { ok: false, errors: [safetyError] };
  }

  let validator: ValidateFunction | undefined;
  if (defName === undefined) {
    validator = compiledRoot.get(name);
  } else {
    const cacheKey = `${name}#${defName}`;
    validator = compiledDefs.get(cacheKey);
    if (!validator) {
      const defs = schema['$defs'];
      if (
        typeof defs !== 'object' ||
        defs === null ||
        !Object.hasOwn(defs, defName)
      ) {
        throw new Error(`Unknown $defs entry ${defName} in schema ${name}`);
      }
      const schemaId = schema['$id'] as string;
      const refUri = `${schemaId}#/$defs/${defName}`;
      validator = ajv.getSchema(refUri);
      if (!validator) {
        validator = ajv.compile({ $ref: refUri });
      }
      compiledDefs.set(cacheKey, validator);
    }
  }

  if (!validator) {
    throw new Error(`Validator unavailable for schema ${name}`);
  }

  try {
    const valid = validator(payload);
    return valid
      ? { ok: true, errors: [] }
      : { ok: false, errors: formatErrors(validator.errors) };
  } catch (err) {
    if (err instanceof RangeError) {
      return { ok: false, errors: [NESTING_ERROR] };
    }
    throw err;
  }
}
