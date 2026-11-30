/**
 * promptfoo test generator (Task 001-22): turns corpus/smoke_dataset.jsonl rows into promptfoo test
 * cases (`vars` = the row columns). promptfoo cannot ingest a flat JSONL corpus directly because
 * every JSONL line must already be shaped as a test case, and the corpus is shared with the
 * TypeScript and Python test suites.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));

export default function loadTests(config = {}) {
  const file = path.resolve(here, config.file ?? '../corpus/smoke_dataset.jsonl');
  return fs
    .readFileSync(file, 'utf8')
    .split('\n')
    .filter((line) => line.trim() !== '')
    .map((line) => {
      const row = JSON.parse(line);
      return { description: `${row.id} (${row.label}/${row.lang})`, vars: row };
    });
}
