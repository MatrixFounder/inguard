---
id: SEC-14
type: known-issue
status: fixed
opened_at: 2026-11-30
category: security
severity: LOW
slug: sec-14-detector-clients-allow-plain-http-to-remote-hosts
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# SEC-14: Detector clients allow plain http to remote hosts

> **Resolved 2026-12-03 (TASK 002).** Acceptance criteria AC-3.7 to AC-3.10 passed.
>
> - AC-3.7, Task 002-08 (rule C-10): constructing `httpDetector`, `sidecarTokenizer` or a Python
>   equivalent fails with `TypeError` in TS and `ValueError` in Python. The first case is `http:`
>   with a non-loopback host. Next come a scheme other than `http` or `https`, and `@` or `\` in the
>   URL. The last two are a URL that the runtime parser rejects and a URL longer than 2048 code
>   points. `allowInsecureHttp` / `allow_insecure_http` set to true allows the first case only. CI
>   run 46590238326 on `741fd84`.
> - AC-3.8, Tasks 002-03 and 002-08: `corpus/detector_urls.json` is evaluated by both runtimes and
>   by the Python `--host` guard; the parity runner pins its count. CI runs 46559339322 and
>   46590238326.
> - AC-3.9, Task 002-08: the optional `expectedModelSha256` / `expected_model_sha256` turns a
>   mismatching `model_sha256` into `sidecar_error` / `tokenizer_error` with no findings. It stays a
>   runtime error, so an A1 override can still pass it (SEC-16).
> - AC-3.10, Task 002-37: README and ARCHITECTURE describe the opt-in, the token rule, the client
>   option, the loopback grammar and the URL rule. CI run 46874153764.
>
> Residual (AC-3.11): `401` responses of the sidecar are still not rate-limited (see SEC-13).
> Work-item WI-17 is done.

Security audit L-3 (`docs/audit/security-001.md`), CWE-319. `ts/src/detectors/http.ts` and `python/inguard/detectors/http.py` accept `http:` URLs for any host, so the bearer token and window text can travel in clear; the clients do not compare the returned `model_sha256` with an expected value, so an on-path attacker can return scores of 0. Detector URLs are operator-trusted configuration (ARCHITECTURE). Work: WI-17.
