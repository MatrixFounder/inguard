# 9. Reliability and Fault Tolerance

> Part of [docs/ARCHITECTURE.md](../ARCHITECTURE.md).

## 9.1. Error Handling and Retries

- **Fail-closed baseline:** Any unhandled error, timeout, or schema failure in `resolvePolicy`,
  `sidecarTokenizer`, `httpDetector`, `llmJudge`, or sidecar resolves to `hold` (`stop > hold >
  mark > audit > pass`) with a closed `ErrorCode` in `Decision.errors`.
- **Bounded retries:** Only `critical` L2 findings with invalid spans trigger per-window judge
  retries, capped by `span.max_retries` (default `1`) and remaining `deadlineMs > 0`. Deadline
  exhaustion (`judge_timeout`) or retry transport/schema errors fail closed to `hold` regardless of
  `on_invalid_critical_span: 'drop'`.
- **Explicit fail-open:** Allowed only when a policy channel declares `channel_error_overrides` for
  A1 errors; errors remain audited and never override always-`hold` codes. `detector_error` is an
  A1 code and is overridable. A parse failure raised by a judge transport is `judge_invalid`
  (always-`hold`), not an overridable code. A remote `http:` detector URL is a construction
  error, so an override cannot turn a misconfigured URL into `pass` (AD-1, SEC-16).
- **Sidecar shutdown:** `docker stop` sends `SIGINT`; the process exits `0` within the 10 s kill
  timeout. The container smoke asserts both on amd64 and arm64.
- **Empty eval responses:** `eval-kit` `promptfooProvider` maps empty target outputs to `{error}`
  to prevent false PASS results (promptfoo issue #11041).

## 9.2. Backup and Recovery

`inguard` maintains no persistent state. Policy files, rule packs, templates, rubrics, and schemas
are version-controlled in git and pinned by `sha256`. Sidecar containers are ephemeral and
restartable from the immutable read-only model mirror.

## 9.3. Monitoring and Alerting

- `AuditRecord` exposes `record_kind`, `latency_ms`, `action`, `severity`, `span`, `span_check`,
  `attempt`, `model_sha256`, `correlation_id`, and `error {source, code}` for consumer dashboards.
- Sidecar exposes `GET /healthz` returning `model_sha256` and emits structured JSON logs without
  request window text.
- Sidecar logs the WARNING events `tokenizer_pin_disabled` and `unauthenticated_bind_allowed`, and
  one `startup_failed` JSON line (closed code, no values) on a failed start. Alert on either
  warning in production.
- Recommended consumer alerts: spike in `action == 'hold'`, `error.code == 'detector_error'`,
  `error.code == 'judge_invalid'`,
  `error.code == 'critical_span_unverified'`, `error.code == 'window_exceeds_max_tokens'`, or
  sidecar `401`/`413`/`5xx` responses.

