import fs from 'node:fs';
import path from 'node:path';
import { getPackageRoot } from './_pkgRootShim.js';

export type PackageResourceDir = 'schemas' | 'assets';

const ALLOWED_RESOURCE_DIRS: ReadonlySet<string> = new Set<PackageResourceDir>([
  'schemas',
  'assets',
]);

/**
 * Resolves symlinks along the deepest existing ancestor of `targetPath` and
 * rejoins any trailing non-existent segments, matching Python `Path.resolve()`.
 */
function canonicalizePath(targetPath: string): string {
  const trailing: string[] = [];
  let cursor = targetPath;
  while (true) {
    try {
      const real = fs.realpathSync(cursor);
      return trailing.length > 0 ? path.join(real, ...trailing.reverse()) : real;
    } catch (err) {
      const code = (err as NodeJS.ErrnoException).code;
      if (code !== 'ENOENT' && code !== 'ENOTDIR') {
        throw err;
      }
      const parent = path.dirname(cursor);
      if (parent === cursor) {
        return targetPath;
      }
      trailing.push(path.basename(cursor));
      cursor = parent;
    }
  }
}

/**
 * Resolves an absolute path inside a bundled package resource directory
 * (`schemas` or `assets`) with symlink-aware containment validation.
 *
 * @param subdir - Bundled resource directory name (`'schemas'` or `'assets'`).
 * @param segments - Optional relative path segments under `subdir`.
 * @returns Canonical absolute path contained within the target resource directory.
 * @throws {Error} When `subdir` is unsupported, missing, contains null bytes,
 *   or resolves outside the canonical resource directory.
 */
export function resolvePackagePath(
  subdir: PackageResourceDir,
  ...segments: readonly string[]
): string {
  if (!ALLOWED_RESOURCE_DIRS.has(subdir)) {
    throw new Error(`Unsupported package resource directory: ${String(subdir)}`);
  }
  for (const seg of segments) {
    if (seg.includes('\0')) {
      throw new Error(`Null byte in resource path segment: ${subdir}`);
    }
  }
  const rawBaseDir = path.resolve(getPackageRoot(), subdir);
  let baseDir: string;
  try {
    const stat = fs.statSync(rawBaseDir);
    if (!stat.isDirectory()) {
      throw new Error(`Bundled resource path is not a directory: ${rawBaseDir}`);
    }
    baseDir = fs.realpathSync(rawBaseDir);
  } catch (err) {
    const code = (err as NodeJS.ErrnoException).code;
    if (code === 'ENOENT' || code === 'ENOTDIR') {
      throw new Error(`Bundled resource directory not found: ${rawBaseDir}`);
    }
    throw err;
  }

  const candidate = path.resolve(baseDir, ...segments);
  const target = canonicalizePath(candidate);
  const rel = path.relative(baseDir, target);
  if (rel === '..' || rel.startsWith(`..${path.sep}`) || path.isAbsolute(rel)) {
    throw new Error(`Resolved path escapes resource directory ${subdir}: ${target}`);
  }
  return target;
}

export { getPackageRoot };
