/**
 * L0 cryptographic nonce framing and pinned asset verification package.
 *
 * Wraps untrusted text in per-call 128-bit CSPRNG nonce delimiters bound into
 * pinned RU/EN `[system]` and `[user]` templates, blocks single-line header
 * forgery on `title`/`context` (`CR`, `LF`, `VT`, `FF`, `U+001C..U+001E`, `U+0085`, `U+2028`,
 * `U+2029`),
 * and verifies `assets/templates/templates.sha256` and `assets/rubrics/rubrics.sha256`.
 */

import { createHash, randomBytes, timingSafeEqual } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';

import { resolvePackagePath } from '../_pkgRoot.js';
import type { Lang } from '../_types.js';

export type FenceLabel = 'transcript' | 'title' | 'context' | 'tool_result';

export const FENCE_LABELS: readonly FenceLabel[] = Object.freeze([
  'transcript',
  'title',
  'context',
  'tool_result',
]);

export type FenceMode = 'standard' | 'judge';

export type FenceErrorCode =
  | 'line_break_in_single_line_field'
  | 'invalid_fence_label'
  | 'invalid_nonce'
  | 'nonce_collision'
  | 'asset_pin_mismatch';

/**
 * Typed error thrown by `fence` and `verifyAssetPins`.
 */
export class FenceError extends Error {
  readonly code: FenceErrorCode;

  /**
   * Creates a `FenceError` carrying a closed fence error code.
   *
   * @param code - Closed fence error code.
   * @param message - Optional human-readable message (defaults to `code`).
   */
  constructor(code: FenceErrorCode, message?: string) {
    super(message ?? code);
    this.name = 'FenceError';
    this.code = code;
  }
}

export interface FenceOptions {
  readonly lang: Lang;
  readonly label: FenceLabel;
  readonly mode?: FenceMode;
  readonly nonce?: string | null;
  readonly rng?: () => Uint8Array;
}

export interface FenceResult {
  readonly system: string;
  readonly user: string;
  readonly text: string;
  readonly nonce: string;
  readonly templateId: string;
  readonly templateSha256: string;
}

interface ParsedTemplate {
  readonly systemTemplate: string;
  readonly userPrefix: string;
  readonly userSuffix: string;
  readonly sha256: string;
}

const VALID_LABELS: ReadonlySet<string> = new Set(FENCE_LABELS);
const SINGLE_LINE_LABELS: ReadonlySet<FenceLabel> = new Set(['title', 'context']);
const VALID_LANGS: ReadonlySet<string> = new Set(['ru', 'en']);
const VALID_MODES: ReadonlySet<string> = new Set(['standard', 'judge']);

const LINE_BREAK_RE = /[\r\n\x0b\x0c\x1c-\x1e\u2028\u2029\u0085]/;
const CALLER_NONCE_RE = /^[0-9a-fA-F]{32,}$/;
const MANIFEST_LINE_RE = /^([0-9a-f]{64})  ([A-Za-z0-9][A-Za-z0-9._-]*)$/;

const MAX_NONCE_ATTEMPTS = 16;
const MIN_NONCE_BYTES = 16;

const REQUIRED_TEMPLATES: readonly string[] = [
  'fence-standard.ru.txt',
  'fence-standard.en.txt',
  'fence-judge.ru.txt',
  'fence-judge.en.txt',
];
const REQUIRED_RUBRICS: readonly string[] = [
  'wi63-v1.ru.txt',
  'wi63-v1.en.txt',
  'wi63-v2.ru.txt',
  'wi63-v2.en.txt',
];

function sha256Bytes(data: Buffer): string {
  return createHash('sha256').update(data).digest('hex');
}

function digestsEqual(actual: string, expected: string): boolean {
  const actualBuf = Buffer.from(actual, 'utf8');
  const expectedBuf = Buffer.from(expected, 'utf8');
  if (actualBuf.byteLength !== expectedBuf.byteLength) {
    return false;
  }
  return timingSafeEqual(actualBuf, expectedBuf);
}

function parseManifest(manifestPath: string): Map<string, string> {
  let stat: fs.Stats;
  try {
    stat = fs.lstatSync(manifestPath);
  } catch {
    throw new FenceError('asset_pin_mismatch', `Missing asset manifest: ${manifestPath}`);
  }
  if (stat.isSymbolicLink() || !stat.isFile()) {
    throw new FenceError('asset_pin_mismatch', `Asset manifest is not a regular file: ${manifestPath}`);
  }

  let raw: string;
  try {
    raw = fs.readFileSync(manifestPath, 'utf8');
  } catch {
    throw new FenceError('asset_pin_mismatch', `Unable to read asset manifest: ${manifestPath}`);
  }

  const pins = new Map<string, string>();
  const lines = raw.replace(/\r\n/g, '\n').split('\n');
  for (const line of lines) {
    if (line.length === 0) {
      continue;
    }
    const m = MANIFEST_LINE_RE.exec(line);
    if (m === null) {
      throw new FenceError('asset_pin_mismatch', `Malformed manifest entry in ${manifestPath}`);
    }
    const digest = m[1]!;
    const filename = m[2]!;
    if (pins.has(filename)) {
      throw new FenceError('asset_pin_mismatch', `Duplicate manifest entry: ${filename}`);
    }
    pins.set(filename, digest);
  }

  if (pins.size === 0) {
    throw new FenceError('asset_pin_mismatch', `Empty asset manifest: ${manifestPath}`);
  }
  return pins;
}

function verifyManifestDirectory(
  dirPath: string,
  manifestName: string,
  requiredFiles: readonly string[],
): Map<string, string> {
  let dirStat: fs.Stats;
  try {
    dirStat = fs.lstatSync(dirPath);
  } catch {
    throw new FenceError('asset_pin_mismatch', `Missing asset directory: ${dirPath}`);
  }
  if (dirStat.isSymbolicLink() || !dirStat.isDirectory()) {
    throw new FenceError('asset_pin_mismatch', `Asset directory is not a directory: ${dirPath}`);
  }

  const manifestPath = path.join(dirPath, manifestName);
  const pins = parseManifest(manifestPath);

  for (const reqFile of requiredFiles) {
    if (!pins.has(reqFile)) {
      throw new FenceError('asset_pin_mismatch', `Required asset missing from manifest: ${reqFile}`);
    }
  }

  let dirEntries: string[];
  try {
    dirEntries = fs.readdirSync(dirPath);
  } catch {
    throw new FenceError('asset_pin_mismatch', `Unable to list asset directory: ${dirPath}`);
  }

  const onDisk = new Set(
    dirEntries.filter((name) => name !== manifestName && !name.startsWith('.')),
  );
  for (const name of onDisk) {
    if (!pins.has(name)) {
      throw new FenceError('asset_pin_mismatch', `Unpinned file in ${dirPath}: ${name}`);
    }
  }

  for (const [filename, expectedDigest] of pins.entries()) {
    const filePath = path.join(dirPath, filename);
    let fileStat: fs.Stats;
    try {
      fileStat = fs.lstatSync(filePath);
    } catch {
      throw new FenceError('asset_pin_mismatch', `Missing pinned asset: ${filename}`);
    }
    if (fileStat.isSymbolicLink() || !fileStat.isFile()) {
      throw new FenceError('asset_pin_mismatch', `Pinned asset is not a regular file: ${filename}`);
    }

    let bytes: Buffer;
    try {
      bytes = fs.readFileSync(filePath);
    } catch {
      throw new FenceError('asset_pin_mismatch', `Unable to read pinned asset: ${filename}`);
    }

    const actualDigest = sha256Bytes(bytes);
    if (!digestsEqual(actualDigest, expectedDigest)) {
      throw new FenceError(
        'asset_pin_mismatch',
        `SHA-256 mismatch for ${filename}: expected ${expectedDigest}, got ${actualDigest}`,
      );
    }
  }

  return pins;
}

/** Loads and pin-verifies a template on every call (no cache: tampering is always detected). */
function loadTemplate(templateId: string): ParsedTemplate {
  let assetsRoot: string;
  try {
    assetsRoot = resolvePackagePath('assets');
  } catch {
    throw new FenceError('asset_pin_mismatch', 'Unable to locate bundled assets directory');
  }

  const templatesDir = path.join(assetsRoot, 'templates');
  let dirStat: fs.Stats;
  try {
    dirStat = fs.lstatSync(templatesDir);
  } catch {
    throw new FenceError('asset_pin_mismatch', `Missing templates directory: ${templatesDir}`);
  }
  if (dirStat.isSymbolicLink() || !dirStat.isDirectory()) {
    throw new FenceError('asset_pin_mismatch', `Templates directory is not a directory: ${templatesDir}`);
  }

  const filename = `${templateId}.txt`;
  const pins = parseManifest(path.join(templatesDir, 'templates.sha256'));
  const expectedDigest = pins.get(filename);
  if (expectedDigest === undefined) {
    throw new FenceError('asset_pin_mismatch', `Template not pinned in templates.sha256: ${filename}`);
  }

  const filePath = path.join(templatesDir, filename);
  let bytes: Buffer;
  try {
    const stat = fs.lstatSync(filePath);
    if (stat.isSymbolicLink() || !stat.isFile()) {
      throw new FenceError('asset_pin_mismatch', `Template is not a regular file: ${filename}`);
    }
    bytes = fs.readFileSync(filePath);
  } catch (err) {
    if (err instanceof FenceError) throw err;
    throw new FenceError('asset_pin_mismatch', `Unable to read template: ${filename}`);
  }

  const actualDigest = sha256Bytes(bytes);
  if (!digestsEqual(actualDigest, expectedDigest)) {
    throw new FenceError(
      'asset_pin_mismatch',
      `SHA-256 mismatch for ${filename}: expected ${expectedDigest}, got ${actualDigest}`,
    );
  }

  let decoded: string;
  try {
    decoded = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true }).decode(bytes);
  } catch {
    throw new FenceError('asset_pin_mismatch', `Template is not valid UTF-8: ${filename}`);
  }
  const content = decoded.replace(/\r\n/g, '\n');
  const systemPrefix = '[system]\n';
  const userSep = '\n\n[user]\n';
  const sepIdx = content.indexOf(userSep);
  if (!content.startsWith(systemPrefix) || sepIdx === -1) {
    throw new FenceError('asset_pin_mismatch', `Malformed template sections in ${filename}`);
  }

  const systemTemplate = content.slice(systemPrefix.length, sepIdx);
  let userTemplate = content.slice(sepIdx + userSep.length);
  if (userTemplate.endsWith('\n')) {
    userTemplate = userTemplate.slice(0, -1);
  }

  const parts = userTemplate.split('{UNTRUSTED_TEXT}');
  if (parts.length !== 2) {
    throw new FenceError(
      'asset_pin_mismatch',
      `Template ${filename} must contain exactly one {UNTRUSTED_TEXT} placeholder`,
    );
  }

  return Object.freeze({
    systemTemplate,
    userPrefix: parts[0]!,
    userSuffix: parts[1]!,
    sha256: actualDigest,
  });
}

function substituteTrusted(template: string, label: FenceLabel, nonce: string): string {
  return template.split('{LABEL}').join(label).split('{NONCE}').join(nonce);
}

function resolveNonce(text: string, opts: FenceOptions): string {
  if (opts.nonce !== undefined && opts.nonce !== null) {
    if (typeof opts.nonce !== 'string' || !CALLER_NONCE_RE.test(opts.nonce)) {
      throw new FenceError(
        'invalid_nonce',
        'Caller-supplied nonce must be at least 32 hexadecimal characters',
      );
    }
    if (text.toLowerCase().includes(opts.nonce.toLowerCase())) {
      throw new FenceError('nonce_collision', 'Caller-supplied nonce appears in untrusted text');
    }
    return opts.nonce;
  }

  const textLower = text.toLowerCase();
  const rng = opts.rng ?? (() => randomBytes(MIN_NONCE_BYTES));
  for (let attempt = 0; attempt < MAX_NONCE_ATTEMPTS; attempt += 1) {
    const raw = rng();
    if (!(raw instanceof Uint8Array) || raw.byteLength < MIN_NONCE_BYTES) {
      throw new FenceError('invalid_nonce', 'RNG must return at least 16 bytes');
    }
    const candidate = Buffer.from(raw.buffer, raw.byteOffset, raw.byteLength).toString('hex');
    if (!textLower.includes(candidate)) {
      return candidate;
    }
  }

  throw new FenceError(
    'nonce_collision',
    `Failed to generate collision-free nonce after ${MAX_NONCE_ATTEMPTS} attempts`,
  );
}

/**
 * Wraps untrusted text in per-call 128-bit cryptographic nonce delimiters paired
 * with a pinned RU/EN `[system]` template.
 *
 * @param text - Untrusted text to fence.
 * @param opts - Fence language, field label, mode, and optional nonce/RNG.
 * @returns Frozen `FenceResult` (`text === user`).
 */
export function fence(text: string, opts: FenceOptions): FenceResult {
  if (typeof text !== 'string') {
    throw new TypeError(`Expected string for fence text, got ${typeof text}`);
  }
  if (opts === null || typeof opts !== 'object' || Array.isArray(opts)) {
    throw new TypeError('Expected FenceOptions object for fence');
  }

  if (typeof opts.label !== 'string' || !VALID_LABELS.has(opts.label)) {
    throw new FenceError('invalid_fence_label', `Invalid fence label: ${String(opts.label)}`);
  }
  const label = opts.label as FenceLabel;

  if (typeof opts.lang !== 'string' || !VALID_LANGS.has(opts.lang)) {
    throw new TypeError(`Invalid fence lang: ${String(opts.lang)}`);
  }
  const lang = opts.lang as Lang;

  const mode: FenceMode = opts.mode === undefined ? 'standard' : opts.mode;
  if (typeof mode !== 'string' || !VALID_MODES.has(mode)) {
    throw new TypeError(`Invalid fence mode: ${String(mode)}`);
  }

  if (mode === 'standard' && SINGLE_LINE_LABELS.has(label) && LINE_BREAK_RE.test(text)) {
    throw new FenceError(
      'line_break_in_single_line_field',
      `Line break forbidden in single-line fence field '${label}'`,
    );
  }

  const nonce = resolveNonce(text, opts);
  const templateId = `fence-${mode}.${lang}`;
  const tpl = loadTemplate(templateId);

  const system = substituteTrusted(tpl.systemTemplate, label, nonce);
  const userPrefix = substituteTrusted(tpl.userPrefix, label, nonce);
  const userSuffix = substituteTrusted(tpl.userSuffix, label, nonce);
  const user = `${userPrefix}${text}${userSuffix}`;

  return Object.freeze({
    system,
    user,
    text: user,
    nonce,
    templateId,
    templateSha256: tpl.sha256,
  });
}

/**
 * Verifies every bundled template and rubric against `templates.sha256` and
 * `rubrics.sha256`.
 *
 * Always reads live bytes from disk (no caching) and rejects tampered files,
 * missing files, unpinned extra files, symlinks, and malformed manifests.
 *
 * @param assetsDir - Optional assets directory override (defaults to bundled `assets/`).
 * @throws {FenceError} With `'asset_pin_mismatch'` on any verification failure.
 */
export function verifyAssetPins(assetsDir?: string): void {
  let rootDir: string;
  if (assetsDir === undefined) {
    try {
      rootDir = resolvePackagePath('assets');
    } catch {
      throw new FenceError('asset_pin_mismatch', 'Unable to locate bundled assets directory');
    }
  } else {
    if (typeof assetsDir !== 'string' || assetsDir.length === 0 || assetsDir.includes('\0')) {
      throw new FenceError('asset_pin_mismatch', 'Invalid assetsDir override');
    }
    rootDir = path.resolve(assetsDir);
  }

  verifyManifestDirectory(path.join(rootDir, 'templates'), 'templates.sha256', REQUIRED_TEMPLATES);
  verifyManifestDirectory(path.join(rootDir, 'rubrics'), 'rubrics.sha256', REQUIRED_RUBRICS);
}
