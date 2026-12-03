---
id: WI-16
type: work-item
status: done
opened_at: 2026-11-30
slug: wi-16-sbom-and-consumer-certifi-floor
effort: S
value: 'supply-chain transparency for the npm package and the sidecar image'
source: security audit I-2, I-3
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# WI-16: SBOM and consumer certifi floor

> **Resolved 2026-12-03 (TASK 002).** Acceptance criterion AC-1.8 passed in Task 002-24
> (`certifi>=2026.10.18`, CI run 46629985833). AC-1.9 passed in Task 002-28: gate 11 builds the npm
> CycloneDX SBOM and gate 8 the sidecar image SBOM, both checked for `components` (CI run
> 46981773960).

Generate CycloneDX SBOMs for the npm package (`npm sbom`) and the sidecar image in CI. Consider `certifi>=2026.10.18` in `pyproject.toml` so a consumer environment with an older certifi does not trust the revoked emSign root for HTTPS sidecar URLs (regenerate the docker locks).
