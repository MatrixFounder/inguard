/**
 * promptfoo 0.126.0 custom provider shim (Task 001-22).
 *
 * Delegates to `promptfooProvider` from the BUILT package (`dist/esm/eval-kit`; run `npm run build`
 * first). Fully offline: deterministic in-process stubs, no network. An empty target response
 * returns `{ error: 'empty_response' }` so promptfoo records an error instead of a false PASS.
 */
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const { promptfooProvider } = await import(
  pathToFileURL(path.join(root, 'dist', 'esm', 'eval-kit', 'index.js')).href
);

export default class InguardOfflineProvider {
  constructor(options = {}) {
    this.providerId = options.id ?? 'inguard-offline-eval-kit';
  }

  id() {
    return this.providerId;
  }

  async callApi(prompt, context) {
    return promptfooProvider(prompt, context);
  }
}
