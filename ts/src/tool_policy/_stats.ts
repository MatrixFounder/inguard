/**
 * Test-only compile counter of the tool-policy engine (rule C-14, Task 002-07).
 * Internal leaf module: not in the package `exports` map, imports nothing.
 *
 * Each policy compile (`compilePolicy`) increments it.
 */

/**
 * Upper bound of the compiled-policy cache (rule C-14). STUB: not used yet (Task 002-31). Defined
 * here, not in `index.ts`, because an `index.ts` export would join the public API.
 */
export const TOOL_POLICY_CACHE_MAX_ENTRIES = 64;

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
