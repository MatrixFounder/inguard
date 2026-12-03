---
id: WI-7
type: work-item
status: done
opened_at: 2026-11-30
slug: wi-7-automated-check-of-docker-lockfiles-against-pyproject
effort: S
source: TASK 001 inguard v1 code reviews
resolved_at: 2026-12-03
resolved_by: TASK 002
---
# WI-7: Automated check of docker lockfiles against pyproject

> **Resolved 2026-12-03 (TASK 002).** Acceptance criterion AC-1.5 passed in Task 002-24: a Python
> test checks every lock pin against the `pyproject.toml` bounds and requires a hash for every entry
> (CI run 46629985833). AC-1.7 passed in Task 002-25: the wheel `METADATA` check (CI run
> 46694551848).

Add a test that checks `docker/requirements-*.lock` pins against `pyproject.toml` bounds and the linux/cp312 closure (the reviewer's `lockcheck.py` approach).
