# Immich Highlights project guide

Start with the [user guide](../README.md) for configuration or [AGENTS.md](../AGENTS.md) for change conventions.

| Task | Start here | Evidence or output |
| --- | --- | --- |
| Pick a change | [Roadmap](ROADMAP.md) and [requirements](REQUIREMENTS.md) | One observable outcome and an ID |
| Trace behavior | [Architecture](ARCHITECTURE.md) and [data model](DATA_MODEL.md) | Affected stages and persisted state |
| Fix a regression | [Testing](TESTING.md) and [QA skill](../.agents/skills/immich-highlights-qa/SKILL.md) | A reproducer, fix and test results |
| Validate preferences | [Blind review](PREFERENCE_VALIDATION.md) | Matched selections and manual event comparison |
| Compare rankings | [Scoring](SCORING.md) and [scoring skill](../.agents/skills/immich-highlights-scoring/SKILL.md) | Comparable runs and changes in selection |
| Prepare an upgrade | [Operations](OPERATIONS.md) and [release skill](../.agents/skills/immich-highlights-release/SKILL.md) | Readiness, upgrade and rollback steps |
| Handle personal data | [Privacy](PRIVACY.md) and [security reporting](../SECURITY.md) | Sanitized examples and scoped access |
| Review history | [Audit](TECHNICAL_AUDIT.md), [verification](VERIFICATION.md) and [decisions](decisions/README.md) | Dated facts and rationale |

## From issue to handoff

1. Describe current and expected behavior using the [bug](../.github/ISSUE_TEMPLATE/bug.md) or [feature](../.github/ISSUE_TEMPLATE/feature.md) template. Include the relevant ID and boundary cases.
2. Check the intended base revision, local edits and nearby tests. Create a focused branch when starting separate work. Keep unrelated experiments intact.
3. Capture a baseline, change one behavior and verify it. Use the same input set before and after. Keep live writes separate from simulation.
4. Update the status and evidence together. Use the [PR template](../.github/pull_request_template.md) for handoff. A failed gate stays visible even if it predates the change.

Example regression request

> Use $immich-highlights-qa to reproduce SYNC-01 with an in-memory mapping. Fix dry-run bookkeeping, verify a later real-mode update with a mock, and report any remaining failure.

Skills are repository files. A session that has not discovered a new skill can read its linked instructions directly.
