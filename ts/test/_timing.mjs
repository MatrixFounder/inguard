/**
 * Load-robust timing helpers for tests that bound CPU cost (Q-13).
 *
 * Wall-clock durations inflate when the host is loaded (parallel runs, mutant runs). These helpers
 * measure CPU time of the process (`process.cpuUsage`), take minima over repeated runs and, for
 * scaling checks, interleave the small and big runs so both see the same load. Hang guards stay
 * separate (an absolute wall-clock ceiling in the test itself).
 */
export const CUMULATIVE_FACTOR = 3;

/** CPU milliseconds (user + system, all threads of this process) consumed by one synchronous call. */
export function cpuMs(fn) {
  const t0 = process.cpuUsage();
  fn();
  const d = process.cpuUsage(t0);
  return (d.user + d.system) / 1000;
}

/** Minimum CPU ms over up to `attempts` runs; stops at the first run under `budgetMs`. */
export function minCpuMsWithin(fn, budgetMs, attempts = 4) {
  // Also stops once the cumulative CPU exceeds CUMULATIVE_FACTOR * budget, so a real regression fails fast.
  let best = Infinity;
  let total = 0;
  for (let i = 0; i < attempts; i += 1) {
    const t = cpuMs(fn);
    total += t;
    best = Math.min(best, t);
    if (best < budgetMs || total > CUMULATIVE_FACTOR * budgetMs) break;
  }
  return best;
}

/** Interleaved small/big CPU minima; stops as soon as `big < ratio * max(small, floorMs)`. */
export function scalingCpuMs(small, big, { ratio, floorMs, rounds = 4 }) {
  let tSmall = Infinity;
  let tBig = Infinity;
  for (let i = 0; i < rounds; i += 1) {
    tSmall = Math.min(tSmall, cpuMs(small));
    tBig = Math.min(tBig, cpuMs(big));
    if (tBig < ratio * Math.max(tSmall, floorMs)) break;
  }
  return [tSmall, tBig];
}
