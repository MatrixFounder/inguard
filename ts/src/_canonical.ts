/**
 * RFC 8785 (JCS) canonical JSON serialization and SHA-256 helpers.
 *
 * Emits raw UTF-8 for non-ASCII characters while retaining RFC 8785 mandatory
 * escapes (`\"`, `\\`, `\b`, `\t`, `\n`, `\f`, `\r`, and lowercase `\u00xx`
 * for remaining `U+0000..U+001F`), formats finite IEEE 754 numbers per ES6
 * `Number::toString` (`1.0 -> 1`, `-0.0 -> 0`, `1e20 -> 100000000000000000000`),
 * sorts object keys by UTF-16 code units, and rejects `NaN`/`Infinity`/`bigint`
 * with `CanonicalError('non_canonical_number')`.
 */

import { createHash } from 'node:crypto';

export type CanonicalErrorCode = 'non_canonical_number';

const MAX_DEPTH = 256;

/**
 * Typed error thrown when a value cannot be serialized per RFC 8785 (JCS).
 */
export class CanonicalError extends Error {
  readonly code: CanonicalErrorCode;

  /**
   * Creates a `CanonicalError` carrying a closed canonicalization error code.
   *
   * @param code - Closed error code (`'non_canonical_number'`).
   * @param message - Optional human-readable error message (defaults to `code`).
   */
  constructor(code: CanonicalErrorCode, message?: string) {
    super(message ?? code);
    this.name = 'CanonicalError';
    this.code = code;
  }
}

function assertValidUtf8String(text: string): void {
  for (let i = 0; i < text.length; i += 1) {
    const code = text.charCodeAt(i);
    if (code >= 0xd800 && code <= 0xdbff) {
      const next = i + 1 < text.length ? text.charCodeAt(i + 1) : 0;
      if (next >= 0xdc00 && next <= 0xdfff) {
        i += 1;
      } else {
        throw new TypeError('Lone UTF-16 high surrogate cannot be encoded as UTF-8');
      }
    } else if (code >= 0xdc00 && code <= 0xdfff) {
      throw new TypeError('Lone UTF-16 low surrogate cannot be encoded as UTF-8');
    }
  }
}

function serializeString(text: string): string {
  let out = '"';
  for (let i = 0; i < text.length; i += 1) {
    const code = text.charCodeAt(i);
    if (code === 0x22) {
      out += '\\"';
    } else if (code === 0x5c) {
      out += '\\\\';
    } else if (code === 0x08) {
      out += '\\b';
    } else if (code === 0x09) {
      out += '\\t';
    } else if (code === 0x0a) {
      out += '\\n';
    } else if (code === 0x0c) {
      out += '\\f';
    } else if (code === 0x0d) {
      out += '\\r';
    } else if (code < 0x20) {
      out += `\\u00${code.toString(16).padStart(2, '0')}`;
    } else if (code >= 0xd800 && code <= 0xdbff) {
      const next = i + 1 < text.length ? text.charCodeAt(i + 1) : 0;
      if (next >= 0xdc00 && next <= 0xdfff) {
        out += text.slice(i, i + 2);
        i += 1;
      } else {
        throw new TypeError('Lone UTF-16 high surrogate cannot be encoded as UTF-8');
      }
    } else if (code >= 0xdc00 && code <= 0xdfff) {
      throw new TypeError('Lone UTF-16 low surrogate cannot be encoded as UTF-8');
    } else {
      out += text.charAt(i);
    }
  }
  out += '"';
  return out;
}

function compareUtf16CodeUnits(a: string, b: string): number {
  if (a < b) return -1;
  if (a > b) return 1;
  return 0;
}

function serializeValue(value: unknown, seen: Set<object>, depth: number): string {
  if (depth > MAX_DEPTH) {
    throw new TypeError(`Maximum canonical JSON nesting depth (${MAX_DEPTH}) exceeded`);
  }

  if (value === null) {
    return 'null';
  }

  const kind = typeof value;
  if (kind === 'boolean') {
    return value ? 'true' : 'false';
  }
  if (kind === 'number') {
    const num = value as number;
    if (!Number.isFinite(num)) {
      throw new CanonicalError('non_canonical_number', `Non-finite number: ${String(num)}`);
    }
    if (Object.is(num, -0) || num === 0) {
      return '0';
    }
    return JSON.stringify(num);
  }
  if (kind === 'bigint') {
    throw new CanonicalError('non_canonical_number', 'BigInt is not an IEEE 754 JSON number');
  }
  if (kind === 'string') {
    return serializeString(value as string);
  }
  if (kind !== 'object') {
    throw new TypeError(`Unsupported non-JSON value of type ${kind}`);
  }

  const obj = value as object;
  if (seen.has(obj)) {
    throw new TypeError('Cyclic structure cannot be serialized as canonical JSON');
  }

  seen.add(obj);
  try {
    if (Array.isArray(obj)) {
      const parts: string[] = new Array(obj.length);
      for (let i = 0; i < obj.length; i += 1) {
        parts[i] = serializeValue(obj[i], seen, depth + 1);
      }
      return `[${parts.join(',')}]`;
    }

    if (Object.prototype.toString.call(obj) !== '[object Object]') {
      throw new TypeError(`Unsupported non-plain object: ${Object.prototype.toString.call(obj)}`);
    }

    const record = obj as Record<string, unknown>;
    const rawKeys = Object.keys(record).sort(compareUtf16CodeUnits);

    const entries: string[] = [];
    for (const key of rawKeys) {
      const propVal = record[key];
      if (propVal === undefined) {
        continue;
      }
      entries.push(`${serializeString(key)}:${serializeValue(propVal, seen, depth + 1)}`);
    }
    return `{${entries.join(',')}}`;
  } finally {
    seen.delete(obj);
  }
}

/**
 * Serializes `value` into RFC 8785 (JCS) canonical UTF-8 JSON.
 *
 * @param value - JSON-compatible value to serialize.
 * @returns Canonical UTF-8 JSON string.
 */
export function canonicalJson(value: unknown): string {
  return serializeValue(value, new Set<object>(), 0);
}

/**
 * Computes lowercase 64-hex SHA-256 over UTF-8 bytes of `text`.
 *
 * @param text - Input string to digest.
 * @returns Lowercase 64-character hex SHA-256 digest.
 */
export function sha256Utf8(text: string): string {
  if (typeof text !== 'string') {
    throw new TypeError(`Expected string for sha256Utf8, got ${typeof text}`);
  }
  assertValidUtf8String(text);
  return createHash('sha256').update(text, 'utf8').digest('hex');
}

/**
 * Computes lowercase 64-hex SHA-256 over the RFC 8785 canonical JSON of `value`.
 *
 * @param value - JSON-compatible value to hash.
 * @returns Lowercase 64-character hex SHA-256 digest.
 */
export function sha256Canonical(value: unknown): string {
  return sha256Utf8(canonicalJson(value));
}
