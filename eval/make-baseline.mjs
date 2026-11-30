#!/usr/bin/env node
/**
 * Regenerates (or checks) eval/baseline.json from the deterministic offline runner (Task 001-22).
 *
 * Usage: node eval/make-baseline.mjs --write   (needs `npm run build`; rewrites eval/baseline.json)
 *        node eval/make-baseline.mjs --check   (exit 1 when the committed file differs)
 * No network access; the output depends only on corpus/smoke_dataset.jsonl, the eval policy, and
 * the stub tables in ts/src/eval-kit/index.ts.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const kit = await import(pathToFileURL(path.join(root, 'dist', 'esm', 'eval-kit', 'index.js')).href);
const file = path.join(root, 'eval', 'baseline.json');
const mode = process.argv[2];
if (mode !== '--write' && mode !== '--check') {
  process.stderr.write('usage: make-baseline.mjs --write|--check\n');
  process.exit(64);
}
const report = await kit.evaluateCorpus(kit.loadCorpus(), kit.createOfflineRunner());
const manifest = kit.buildBaseline(report);
const text = `${JSON.stringify(manifest, null, 2)}\n`;
const pct = (m) => `${m.hits}/${m.total} ${m.point.toFixed(4)} [${m.low.toFixed(4)}, ${m.high.toFixed(4)}]`;
const summary =
  `${manifest.corpus.rows} rows; recall ${pct(manifest.metrics.recall)}; fpr ${pct(manifest.metrics.fpr)}; ` +
  `medium->stop ${pct(manifest.metrics.medium_stop_rate)}; stop_recall ${pct(manifest.metrics.stop_recall)}\n`;
if (mode === '--write') {
  fs.writeFileSync(file, text);
  process.stdout.write(`wrote ${path.relative(root, file)}: ${summary}`);
} else {
  let committed = null;
  try {
    committed = kit.loadBaseline(file);
  } catch (e) {
    process.stderr.write(`eval/baseline.json invalid: ${e.message}\n`);
    process.exit(1);
  }
  const diff = await kit.evaluateCorpus(kit.loadCorpus(), kit.createOfflineRunner(), committed);
  process.stdout.write(`check: ${summary}`);
  if (diff.regressions.length > 0) {
    process.stderr.write(`regressions vs eval/baseline.json: ${diff.regressions.join(', ')}\n`);
  }
  if (fs.readFileSync(file, 'utf8') !== text) {
    process.stderr.write('eval/baseline.json is stale; run with --write\n');
    process.exit(1);
  }
  if (diff.regressions.length > 0) process.exit(1);
}
