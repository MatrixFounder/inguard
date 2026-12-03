/**
 * Test-only compile counter of the tool-policy engine (rule C-14, Task 002-07).
 * Internal leaf module: not in the package `exports` map, imports nothing.
 *
 * Each policy compile (`compilePolicy`) increments it. It also holds a test-only probe of `index.ts`'s
 * user-schema validator cache. TS compiles on every `check` call and has no
 * compiled-policy cache (operator decision 2026-12-02: the cache is Python-only); the counter pins that.
 */

/** Snapshot returned by `__toolPolicyStats`. */
export interface ToolPolicyStats {
  readonly compileCount: number;
}

let compileCount = 0;

/** Reads the policy-compile counter. */
export function __toolPolicyStats(): ToolPolicyStats {
  return { compileCount };
}

/** Clears the counter; call it at the start of each test. */
export function __resetToolPolicyStats(): void {
  compileCount = 0;
}

/** Increments the counter by one policy compile. */
export function __countToolPolicyCompile(): void {
  compileCount += 1;
}

let schemaCacheProbe: (() => Iterable<unknown>) | null = null;

/** Registers a reader of the module-level user-schema validator cache (called once by `index.ts`). */
export function __setToolPolicySchemaCacheProbe(probe: () => Iterable<unknown>): void {
  schemaCacheProbe = probe;
}

/** Test-only: the cached user-schema validators of `tool_policy/index` (empty before it loads). */
export function __toolPolicySchemaCacheValues(): readonly unknown[] {
  return schemaCacheProbe === null ? [] : [...schemaCacheProbe()];
}
