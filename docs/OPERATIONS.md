# Operations and release readiness

**Deployment is blocked at the audited revision.** See [RUN-01 to RUN-03 and SYNC-01](REQUIREMENTS.md). The image failed startup, Compose ignored the configured server and simulated updates changed local mappings.

## Before running a candidate

1. Confirm the revision, architecture and previous working image digest. Run the [offline checks](TESTING.md) with a fake key. Stop if the configured URL differs, dependencies fail to import or the model cannot load offline.
2. Check the effective album rules, filters and weights. Back up the database and configuration before changing versions. Keep one writer per database and preview directory.
3. Exercise a cold pass, repeated pass and forced pass with a temporary database and a stub. Compare selected IDs, mapping identity, exit codes and request counts. Stop on unexpected writes.
4. For explicitly authorized live verification, isolate a disposable album and database. Confirm the target and expected changes. Dry-run still reads private assets. Use a disposable copy of state when verifying existing mappings.
5. The current CLI runs once. A restart policy can trigger repeated execution. Do not rely on SCORER_SCAN_INTERVAL_HOURS for a delay. Verify scheduling and failure handling before unattended operation.

## Recovery

- **Backup.** Pause writers. Locate the effective SCORER_DB_PATH and use SQLite backup to a private destination. Retain the matching image revision and configuration. Verify integrity on the copy, then test opening it in isolation. Keep API keys separate.
- **Unexpected membership.** Stop retries. Compare recorded bucket, album ID and member IDs with a read-only server snapshot. Identify manual edits and incomplete writes. Preserve both snapshots until the desired membership is confirmed. Force-rescore refreshes analysis and cannot repair a misleading mapping by itself.
- **Rollback.** Pause scheduling. Preserve the failed state, restore the previous image and compatible database copy to an isolated location, verify settings and reconcile remote membership before resuming. A local restore cannot undo an Immich write.
- **Slow or degraded results.** Check model availability, preview counts, cache hits, smart-search context and duplicate lookup errors. Reproduce on fixtures before rescanning a library.

## Release handoff

Record the candidate digest, test and CI results, supported architectures, known limitations, data compatibility, recovery evidence and release notes. Check fixture and model redistribution rights. Keep preparation local until publication is requested. See the [release skill](../.agents/skills/immich-highlights-release/SKILL.md).
