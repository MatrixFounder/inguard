/**
 * Raw YAML directive gate shared by `loadPolicy` and `loadRulePack` (rule C-13, AD-3). Internal
 * leaf module: not in the package `exports` map, imports nothing.
 *
 * STUB (Task 002-06): `hasYamlDirective` returns `false`. Task 002-18 implements rule C-13
 * and calls it from both loaders, before the YAML library, in both runtimes.
 *
 * The scan, its inputs and its outcomes are specified once in rule C-13 (see
 * `docs/architectures/interfaces-and-contract-rules.md`); this stub does not restate them, so the
 * wording cannot go stale. The rule has been amended since this stub was written.
 */

/**
 * Reports whether the raw text opens with a YAML `%` directive (rule C-13).
 *
 * @param text Untrusted policy or rule-pack text.
 * @returns `true` when the loader must reject the text. STUB: always `false`.
 */
export function hasYamlDirective(text: string): boolean {
  void text;
  return false;
}
