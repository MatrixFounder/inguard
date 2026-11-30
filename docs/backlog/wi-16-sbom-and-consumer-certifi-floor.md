---
id: WI-16
type: work-item
status: open
opened_at: 2026-11-30
slug: wi-16-sbom-and-consumer-certifi-floor
effort: S
value: 'supply-chain transparency for the npm package and the sidecar image'
source: security audit I-2, I-3
---
# WI-16: SBOM and consumer certifi floor

Generate CycloneDX SBOMs for the npm package (`npm sbom`) and the sidecar image in CI. Consider `certifi>=2026.10.18` in `pyproject.toml` so a consumer environment with an older certifi does not trust the revoked emSign root for HTTPS sidecar URLs (regenerate the docker locks).
