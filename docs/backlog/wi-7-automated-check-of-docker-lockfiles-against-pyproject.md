---
id: WI-7
type: work-item
status: open
opened_at: 2026-11-30
slug: wi-7-automated-check-of-docker-lockfiles-against-pyproject
effort: S
source: TASK 001 inguard v1 code reviews
---
# WI-7: Automated check of docker lockfiles against pyproject

Add a test that checks `docker/requirements-*.lock` pins against `pyproject.toml` bounds and the linux/cp312 closure (the reviewer's `lockcheck.py` approach).
