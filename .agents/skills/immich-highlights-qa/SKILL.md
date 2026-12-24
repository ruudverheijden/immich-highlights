---
name: immich-highlights-qa
description: Reproduce Immich Highlights defects, write regression tests and verify pipeline, cache, database or album synchronization behavior.
---

Read AGENTS.md, docs/TESTING.md and the affected IDs in docs/REQUIREMENTS.md. Inspect the worktree and existing tests before edits. Capture the starting failure with synthetic fixtures when possible.

- For discovery, record request payloads and simulate multiple pages, including an incomplete final page. Exercise album window edges and widened smart-search matches outside the original candidate set.
- For caching, keep the same temporary SQLite connection across cold, unchanged, metadata-only, weight-only and forced passes. Assert preview call counts, normalized facts, scores and preserved album IDs.
- For sync, seed a mapping and maintain a separate fake server membership. Assert both after a simulated update, a real-mode mock update, an interrupted request and a retry. Never rely on the returned count alone.
- For Docker, use the offline procedure in docs/TESTING.md. Check the shipped interpreter and model separately.

Run focused cases with ./tools/test-local followed by pytest selectors, then run the full command for code changes. Report failures, skips and untested integration boundaries. Record durable verification with the snapshot and exact scope. Keep personal data out of fixtures and reports.
