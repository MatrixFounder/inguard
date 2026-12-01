/**
 * Runtime floor check for `run-parity.mjs` (Task 002-20, AC-10.3, AD-10).
 *
 * `checkRuntimeVersions({ node, python })`: both arguments are version strings (`22.1.0`, `3.12`).
 * Returns a readable message when Node is below 22 or Python is below 3.12, else `null`.
 */
const NODE_MIN = 22;
const PY_MIN = [3, 12];

function parts(v) {
  const m = /^(\d+)(?:\.(\d+))?/.exec(String(v).trim());
  return m ? [Number(m[1]), Number(m[2] ?? 0)] : null;
}

export function checkRuntimeVersions({ node, python }) {
  const problems = [];
  const n = parts(node);
  if (n === null || n[0] < NODE_MIN) problems.push(`Node >= ${NODE_MIN} is required (found ${JSON.stringify(node)})`);
  const p = parts(python);
  if (p === null || p[0] < PY_MIN[0] || (p[0] === PY_MIN[0] && p[1] < PY_MIN[1])) {
    problems.push(`Python >= ${PY_MIN.join('.')} is required (found ${JSON.stringify(python)})`);
  }
  return problems.length === 0 ? null : problems.join('; ');
}
