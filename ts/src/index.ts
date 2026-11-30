/**
 * Root TypeScript package entrypoint for `inguard` v1.
 *
 * Re-exports package metadata, bundled resource resolvers, and all ten public
 * packages (`core`, `normalize`, `rules`, `secrets`, `fence`, `detectors`,
 * `span`, `output`, `tool_policy`, `eval-kit`).
 */
export const PACKAGE_NAME = 'inguard' as const;
export const PACKAGE_VERSION = '0.1.0' as const;
export { getPackageRoot, resolvePackagePath } from './_pkgRoot.js';
export type { PackageResourceDir } from './_pkgRoot.js';

export * from './core/index.js';
export * from './normalize/index.js';
export * from './rules/index.js';
export * from './secrets/index.js';
export * from './fence/index.js';
export * from './detectors/index.js';
export * from './span/index.js';
export * from './output/index.js';
export * from './tool_policy/index.js';
export * from './eval-kit/index.js';
