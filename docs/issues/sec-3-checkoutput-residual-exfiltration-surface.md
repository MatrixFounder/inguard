---
id: SEC-3
type: known-issue
status: documented
opened_at: 2026-11-30
category: security
severity: SEV-3
slug: sec-3-checkoutput-residual-exfiltration-surface
---
# SEC-3: checkOutput residual exfiltration surface

Not flagged by design or not inspected: two-label bare domains without path, query, fragment or port (linkify renders `visit evil.com` as a link but it carries no data); linkify fuzzy e-mails (`mailto:`); SVG presentation attributes such as `filter="url(...)"` (browser fetch unverified); empty or whitespace-only `href`. Known false positives (fail-closed): a URL inside a query value, `//` inside a path, same-page fragments `[a](#section)`, and `](` inside inert code spans (backstop). Web consumers should add `rehype-harden >= 1.1.9` (README).
