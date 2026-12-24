---
name: immich-highlights-release
description: Assess Immich Highlights release readiness, validate Docker packaging and prepare release notes, upgrade instructions and rollback evidence.
---

Read AGENTS.md, docs/OPERATIONS.md, docs/ROADMAP.md and SECURITY.md. Identify the exact revision, target architecture, previous known working image and any uncommitted inputs. Separate candidate evidence from historical audit results.

- Verify uv lock --check and ./tools/test-local. Check actual CI results for this revision when available. Disclose missing jobs and failed checks.
- Follow docs/TESTING.md for the minimal build context and offline smoke checks. Verify the default command against a disposable stub before release. Check model availability, Compose URL forwarding, dry-run safety, exit status and repeated runs.
- Review configuration defaults, schema compatibility, mapping backup and restore, model and fixture redistribution rights, image size and architecture. Flag unresolved P0 findings.
- Draft release notes with observable changes, upgrade steps, rollback and remaining risks. Return a readiness verdict and evidence per check. A successful build alone is insufficient.

Release preparation ends at a local report unless the user requested publishing. Before authorized publication verify the destination and candidate digest. Stop if checks fail or the target is ambiguous. Never retry an uncertain push without checking the remote state.
