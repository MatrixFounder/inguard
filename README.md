# inguard

inguard is a dual-runtime (TypeScript and Python) prompt-injection guard library for services that
put untrusted text in front of an LLM. `runGuard` / `run_guard` runs deterministic rules (L1), an
optional classifier prefilter served by a local sidecar, and an optional LLM judge, then returns a
`Decision` (`pass`, `audit`, `mark`, `hold`, or `stop`) plus text-free audit rows. Around it sit
helpers for nonce fencing, secret redaction, model-output checks and a deny-by-default tool policy.
Both runtimes share one policy format, one rule pack and one test corpus, and are held to identical
results by a parity gate. Failures are fail-closed by default: with the shipped policy (`on_detector_error: hold`) detector,
tokenizer and configuration errors end in `hold`, not in a silent `pass`.

Requirements: Node >= 22 and/or Python >= 3.12. The package is not published to a registry; you
install a pinned git tag or a release artifact.

## Install

TypeScript (npm package name `inguard`):

```sh
# From a git tag: npm runs `prepare`, which builds dist/ (needs devDependencies).
# This path does NOT work with --ignore-scripts (a git checkout contains no dist/).
npm install "git+https://github.com/<org>/inguard.git#vX.Y.Z"

# From a prebuilt tarball (works with --ignore-scripts)
npm ci && npm pack            # in a checkout; produces inguard-X.Y.Z.tgz
npm install ./inguard-X.Y.Z.tgz
```

Python:

```sh
pip install "git+https://github.com/<org>/inguard.git@vX.Y.Z"
pip install ./inguard-X.Y.Z-py3-none-any.whl          # or the .tar.gz sdist
pip install "./inguard-X.Y.Z-py3-none-any.whl[sidecar]"   # sidecar deployments only
```

Schemas and assets (default policy, rule packs, fence templates, rubrics) are bundled in both
packages; nothing is read from a repository checkout at runtime. TypeScript subpaths:
`inguard/core`, `/normalize`, `/rules`, `/secrets`, `/fence`, `/detectors`, `/span`, `/output`,
`/tool_policy`, `/eval-kit` (ESM and CJS). Python modules: `inguard.core`, `inguard.normalize`,
`inguard.rules`, `inguard.secrets`, `inguard.fence`, `inguard.detectors`, `inguard.span`,
`inguard.output`, `inguard.tool_policy`, `inguard.eval_kit` (plus `inguard.sidecar`).

## Quick start: `runGuard`

The shipped `default-v1` policy enables a prefilter, a judge and token windowing. If any of the three
adapters is missing, `runGuard` does not fall back: it returns `hold` with `adapter_missing` (L1
rules still run). You must therefore pass all of:

- `prefilter`: `httpDetector(...)` (TS) / `HttpDetector(...)` (Python) pointing at the sidecar;
- `tokenizer`: `sidecarTokenizer(...)` / `SidecarTokenizer(...)` (exact token counts from the same
  sidecar; `offlineTokenizer()` exists for tests only);
- `judge`: `llmJudge({ transport, rubric, lang })` / `LlmJudge(transport, rubric, lang)`.

TypeScript:

```ts
import fs from 'node:fs';
import { loadPolicy, runGuard, resolvePackagePath, httpDetector, sidecarTokenizer, llmJudge } from 'inguard';

const policy = loadPolicy(fs.readFileSync(resolvePackagePath('assets', 'policies', 'default-v1.yaml'), 'utf8'));

const { decision, audit } = await runGuard(
  { channel: 'text_input', lang: 'en', units: [{ i: 0, text: userText }] },
  { policyDoc: policy, key: { tenant: 'default', type: 'default' } },
  {
    prefilter: httpDetector({ url: SIDECAR_URL, model: 'horizon-base', timeoutMs: 5000, authToken: TOKEN }),
    tokenizer: sidecarTokenizer({ url: SIDECAR_URL, timeoutMs: 5000, authToken: TOKEN }),
    judge: llmJudge({ transport: myJudgeTransport, rubric: 'wi63-v1', lang: 'en' }),
    deadlineMs: 20_000,
  },
);
if (decision.action === 'hold') { /* do not forward to the model */ }
```

Python:

```python
import asyncio
from inguard._resources import get_resource_dir
from inguard.core import load_policy, run_guard
from inguard.core.types import Adapters, Doc, PolicyKey, PolicyLookupInput, Unit
from inguard.detectors import HttpDetector, LlmJudge, SidecarTokenizer

policy = load_policy((get_resource_dir("assets") / "policies" / "default-v1.yaml").read_text("utf-8"))
adapters = Adapters(
    prefilter=HttpDetector(SIDECAR_URL, "horizon-base", timeout_ms=5000, auth_token=TOKEN),
    tokenizer=SidecarTokenizer(SIDECAR_URL, timeout_ms=5000, auth_token=TOKEN),
    judge=LlmJudge(my_judge_transport, "wi63-v1", "en"),
    deadline_ms=20_000,
)
doc = Doc(channel="text_input", lang="en", units=(Unit(i=0, text=user_text),))
result = asyncio.run(run_guard(doc, PolicyLookupInput(policy, PolicyKey("default", "default")), adapters))
```

`runGuard` never throws. `decision.action` is the enforcement result, `decision.findings` and
`decision.errors` explain it, and `audit` is a list of text-free rows for you to persist.

### `JudgeTransport`: your LLM call

inguard never calls an LLM itself. You supply one function that sends the framed prompt through
your own client, and inguard validates what comes back:

```ts
type JudgeTransport = (req: {
  purpose: 'guard';
  system: string;        // fenced system prompt incl. rubric (built by inguard)
  user: string;          // fenced window text (fresh nonce per attempt)
  jsonSchema: object;    // schemas/judge-response.schema.json: request structured output with it
  deadlineMs: number;
  attempt: number;       // > 1 on a span-verification retry
  signal?: AbortSignal;
}) => Promise<{ json: unknown; callId?: string }>;
```

Return the parsed object, or the model's raw JSON text, in `json`.

Python: the transport is an `async` callable that receives a frozen dataclass `JudgeRequest`
(`purpose`, `system`, `user`, `json_schema`, `deadline_ms`, `attempt`; no `signal`) and returns
either a mapping with a `"json"` key (optional `"call_id"`) or a `JudgeResponse(json=..., call_id=...)`
from `inguard.detectors.types`:

```python
from inguard.detectors.types import JudgeRequest, JudgeResponse

async def my_judge_transport(req: JudgeRequest) -> JudgeResponse:
    raw = await my_llm_client.complete(system=req.system, user=req.user,
                                       schema=req.json_schema, timeout_s=req.deadline_ms / 1000)
    return JudgeResponse(json=raw, call_id=None)   # or: return {"json": raw}
```

A throw, timeout, or
schema-invalid answer becomes `judge_error` / `judge_timeout` / `judge_invalid` and resolves to
`hold`. Do not match inguard errors with `instanceof` in TypeScript (ESM and CJS copies are
distinct classes): compare `err.name` / `err.code`.

## Helpers

```ts
import { fence, redactSecrets, checkOutput, toolPolicy } from 'inguard';

const f = fence(untrusted, { lang: 'en', label: 'transcript' });   // nonce-delimited { system, user, ... }
const { text, cuts } = redactSecrets(raw);                        // credentials -> placeholders, value-free cuts
const findings = checkOutput(modelOutput, { /* protected fragments, URL policy */ });
const verdict = toolPolicy.check({ tool, args }, myToolPolicy, sessionLabels);   // deny by default
```

Python: `inguard.fence.fence`, `inguard.secrets.redact_secrets`, `inguard.output.check_output`,
`inguard.tool_policy.check` (same shapes, snake_case). `fence` refuses single-line label/ID
violations and nonce collisions; `toolPolicy` binds approvals to the SHA-256 of the exact args.

## Sidecar deployment

The prefilter and the tokenizer talk to `inguard.sidecar`, an ONNX classifier service (Python,
`inguard[sidecar]`). Build the image from `docker/sidecar.Dockerfile` (non-root uid 10001, pinned
base digest, hash-locked dependencies, no model weights inside). Mount your read-only mirror of the
model and run it hardened:

```sh
docker build -f docker/sidecar.Dockerfile -t inguard-sidecar .
docker run -d --name inguard-sidecar \
  --read-only --tmpfs /tmp --cap-drop=ALL --security-opt=no-new-privileges \
  --memory=3g --cpus=2 \
  -v /mirror/horizon-678a931:/model:ro \
  -e INGUARD_MODEL_SHA256=<64-hex digest of the ONNX file> \
  -e INGUARD_TOKENIZER_SHA256=<sha256 of tokenizer.json> \
  -e INGUARD_AUTH_TOKEN=<b64token> \
  -p 127.0.0.1:8080:8080 \
  inguard-sidecar
```

`INGUARD_TOKENIZER_SHA256` defaults to the pinned Horizon `tokenizer.json` digest, so the check is on
unless you turn it off. Any other tokenizer file needs its own digest. The only opt-out is the value
`unpinned` (trimmed and case-insensitive, so `UNPINNED` also opts out); the sidecar then logs a
`tokenizer_pin_disabled` warning. A blank or malformed value fails startup with
`tokenizer_sha256_invalid`, and a digest mismatch fails with `tokenizer_sha256_mismatch`.

The container needs no network access at all (`HF_HUB_OFFLINE=1`; zero hub egress). Memory: a
2 MiB `/v1/tokenize` request with offsets peaks near 770 MB RSS, so use **3 GiB for the Horizon
model**; `1g` is enough only for the small synthetic test fixture. You can also lower
`INGUARD_MAX_BODY_BYTES` to shrink the peak. Expose the port only to the guard hosts.

| Variable | Default | Purpose |
| --- | --- | --- |
| `INGUARD_MODEL_SHA256` | Horizon base digest | 64-hex digest of the ONNX file; startup fails closed on mismatch or blank |
| `INGUARD_TOKENIZER_SHA256` | Horizon `tokenizer.json` digest | 64-hex digest of `tokenizer.json`, or `unpinned` to opt out (logs `tokenizer_pin_disabled`); blank or malformed fails with `tokenizer_sha256_invalid`, a mismatch with `tokenizer_sha256_mismatch` |
| `INGUARD_MODEL_DIR`, `INGUARD_MODEL_FILE` | CLI `--model-dir`; `onnx/model_quantized.onnx` | Model directory and the contained relative ONNX path |
| `INGUARD_AUTH_TOKEN` | unset | Enables constant-time bearer auth on every route except `/healthz`; must be an RFC 6750 `b64token` (letters, digits, `-._~+/`, trailing `=`) or startup fails with `invalid_configuration` |
| `INGUARD_MAX_BODY_BYTES` | `2097152` | Streamed payload cap; larger bodies get `413 payload_too_large`. Invalid value fails startup |
| `INGUARD_MAX_WINDOWS` | `128` | Windows per `/v1/score` batch |
| `INGUARD_MAX_TOKENIZE_TEXTS` | `256` | Texts per `/v1/tokenize` batch |
| `INGUARD_MAX_CONCURRENCY` | `1` | Concurrent ONNX inferences |
| `HF_HUB_OFFLINE` | `1` (forced) | Blocks Hugging Face Hub access |
| `ORT_DISABLE_TELEMETRY` | `1` (forced) | Keeps onnxruntime telemetry off; it would otherwise upload to `mobile.events.data.microsoft.com` on networked hosts. Keep it if you build your own image |
| `INGUARD_PORT` | `8080` | Read by the image `HEALTHCHECK` only; if you change `--port`, change this too |

Set the same token and size limits on the client side (`authToken`, `maxBodyBytes`). Endpoints:
`GET /healthz`, `POST /v1/tokenize`, `POST /v1/score`.

### Warning: do not enable `NODE_USE_ENV_PROXY` for sidecar traffic

The Python clients ignore proxy environment variables. Node `fetch` honours `HTTP_PROXY` /
`HTTPS_PROXY` only when the host process sets `NODE_USE_ENV_PROXY` or installs a global dispatcher.
Do not enable either for the process that talks to the sidecar: prompt text would be routed through
that proxy. The safe configuration is to leave `NODE_USE_ENV_PROXY` unset and install no global
dispatcher in that process. If you must enable it anyway, `NO_PROXY` has to list the sidecar host
(and every other internal inguard endpoint), and you must verify with a proxy log that no sidecar
request goes through it.

## Web consumers: harden rendered markdown

`checkOutput` and `decideOutput` (server side) catch disallowed URLs, images and secrets in model
output, and `sanitizeMarkdownText` cleans markdown text. For browser rendering, also add
`rehype-harden` **>= 1.1.9** to your markdown pipeline so a missed exfiltration URL still cannot
load:

```tsx
import ReactMarkdown from 'react-markdown';
import { harden } from 'rehype-harden';   // >= 1.1.9

<ReactMarkdown
  rehypePlugins={[[harden, {
    defaultOrigin: 'https://app.example.com',
    allowedLinkPrefixes: ['https://app.example.com/', 'https://docs.example.com/'],
    allowedImagePrefixes: ['https://app.example.com/assets/'],
    allowDataImages: false,
  }]]}
>
  {safeText}
</ReactMarkdown>
```

Keep the link/image allow-lists equal to the URL policy in your inguard `output.urls` settings.

## Fail-open settings

`on_detector_error` and `channel_error_overrides` decide what happens when a detector fails. The
default is `hold`. Setting either to a fail-open action (`pass`, `audit`, `mark`) lets an attacker who
can induce detector errors (a judge refusal or timeout, an oversized input that triggers
`sidecar_413`, an input crafted to make the sidecar slow) bypass detection entirely. Use fail-open
only for channels where an undetected injection is acceptable, and keep `hold` for everything that
can reach tools or sensitive data.

## What v1 does not do

- The shipped `default-v1` policy contains **no `stop` action**: findings result in `pass`, `audit`,
  `mark` or `hold`. Enabling `stop` for a conversation type is a consumer policy decision and needs
  a measurement first (PROT-001: recall and false-positive rate on your own traffic).
- It is not a complete defense: it reduces, and makes auditable, the injection risk of untrusted
  text; keep least-privilege tools, output checks and human approval for sensitive actions.
- It ships no model weights, no hosted service and no persistence: you own the sidecar mirror, the
  LLM transport and the audit storage.
- There is no hard latency guarantee; `scripts/run-parity.mjs` only reports telemetry.

See [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md) for the current limitations (published with each
release).

## Development

```sh
npm ci && npm run build && npm test                        # TypeScript (Node >= 22)
python -m venv .venv
.venv/bin/python -m pip install --require-hashes --only-binary=:all: -r scripts/requirements-pip.lock   # first: pip's own TLS roots
.venv/bin/python -m pip install -e '.[sidecar,dev]'
.venv/bin/python -m pytest
bash scripts/smoke-install-ts.sh && bash scripts/smoke-install-py.sh   # isolated install smoke
```

CI (`.github/workflows/ci.yml`) runs the release gates: schemas and asset pins, both runtimes,
isolated installs, dual rule linting, cross-runtime parity, dependency advisories, an offline
`promptfoo 0.126.0` run behind a deny proxy, and the sidecar container smoke test.
