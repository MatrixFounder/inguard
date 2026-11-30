/**
 * Public `inguard/core` subpath barrel.
 *
 * Re-exports policy loading/resolution, code-driven severity, decision reducer,
 * text-free audit builder, `runGuard`, typed errors (`PolicyError`, `SeverityError`,
 * `AuditError`), and all core domain types (including `AuditToolVerdict`/`AuditToolLabel`).
 */

export * from './types.js';
export { PolicyError, loadPolicy, resolvePolicy } from './policy.js';
export { SeverityError, severityOf } from './severity.js';
export type { SeverityInput } from './severity.js';
export { decide } from './decide.js';
export { AuditError, buildAuditRecord } from './audit.js';
export { runGuard } from './runGuard.js';
