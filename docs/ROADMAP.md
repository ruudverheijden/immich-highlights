# Roadmap

Use [requirements](REQUIREMENTS.md) for current behavior and [verification](VERIFICATION.md) for measured results. Audit numbers refer to the [original findings](TECHNICAL_AUDIT.md). Each row can be split into independently testable changes.

| Order | Work and references | Exit evidence |
| --- | --- | --- |
| 0 · Complete | Capture branch, local experiments, build, tests and ranking | Audit and per-photo CSV |
| 1 · Complete | Agent guidance, project skills, templates and isolated local checks | Valid skills, working guide links and reproducible baseline failures |
| 2A · Locally verified | RUN-02, RUN-01, RUN-03, CFG-01 and QA-01. Address 01, 02, 04 and 09 | Dummy URL forwarded, CPU image starts offline, one run and reliable exit, CI evidence |
| 2B · Existing albums verified | SYNC-01 and SYNC-02. Address 03 and 06 | Mapping survives simulation, partial failure and retry. Document reconciliation for existing databases |
| 2B · Locally verified | CACHE-01, CACHE-02, DISC-02 and configuration parity. Address 05, 07 and 10 | Changed metadata, missing inputs, page boundaries and duplicate threshold defaults compared |
| 2C · Locally verified | SCORE-02. Isolate detector and scoring changes from 08 | Repeatable paired benchmark, explain helper behavior, satisfy gates |
| 3 · Locally verified | DATA-01 and PRIV-01. Address 11, reduce repeated model loads and split orchestration | Cross-window replay, sanitized logs and cold/warm timing with output parity |
| 4A · Locally verified | SEL-02 detection and measurement | Synthetic capture sequences, bucket coverage and unchanged selection |
| 4B · Locally verified | SEL-02 diversity | Compare event coverage and concentration against score-only selection at equal album size |
| 4C · Complete | DATA-02 blind validation and SEL-02 evaluation | Three rated windows compared at equal album size. Retain the current tie order, duplicate rules and event defaults. See [the results](MOMENT_SELECTION_RESEARCH.md) |
| 5A · Scheduler | [NAS one-shot scheduler](PHASE_5_PLAN.md) | Local Compose and native-lock checks. DSM task-account verification remains open |
| 5B · Monitoring | [Failed and missed runs](OPERATIONS.md#failed-and-missed-runs) | Local alert statuses, stale-run detection and recovery. DSM email delivery remains open |
| 5C · Recovery | [SQLite backup, restore and rollback](OPERATIONS.md#sqlite-backup-restore-and-rollback) | Local restoration, reversible replacement and pending-album replay. NAS restore timing remains open |
| 5D · Release automation | [GHCR workflow and NAS digest pin](OPERATIONS.md#release-images-with-github-actions) | Local candidate rehearsal and archive verification. Hosted dispatch, registry publication and NAS promotion remain open |

Review ambiguous creation recovery under SYNC-02. Keep deployment blocked while the P0 checks fail. Preserve local scoring edits independently of the packaging work.
