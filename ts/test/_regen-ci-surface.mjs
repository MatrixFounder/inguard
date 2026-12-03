/**
 * Regenerates ts/test/ci-surface.json from .github/workflows/ci.yml (Task 002-26).
 * Run it in the same diff as any edit of an executable part of ci.yml: `node ts/test/_regen-ci-surface.mjs`.
 * The test (ci-workflow.test.mjs) only compares; it never regenerates.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import YAML from 'yaml';
import { ciSurface } from './_ci-script.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const doc = YAML.parse(fs.readFileSync(path.join(here, '..', '..', '.github', 'workflows', 'ci.yml'), 'utf8'));
fs.writeFileSync(path.join(here, 'ci-surface.json'), `${JSON.stringify(ciSurface(doc), null, 2)}\n`);
console.log('wrote ts/test/ci-surface.json');
