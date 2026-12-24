# Operations and release readiness

Dry-run updates local analysis but leaves the album mappings and pending additions unchanged. A trial with an empty database predicts new albums. Use a copy of existing state to inspect the actual proposed changes.

## Recovering an interrupted album update

- Back up SQLite before upgrading. Initialization adds pending_album_additions automatically. No reset is required. Keep one writer active per database and avoid concurrent edits to an album during a run.
- For a known album ID the service reads membership before writing. It records intended additions, verifies the selected IDs on the server and only then removes stale managed members. Failed verification stops the run. A subsequent run reads the album again and tries outstanding changes. A manual addition present before selection remains outside managed membership.
- A missing album or an unreadable membership list stops synchronization. Check album.read permission, server URL and album ID before retrying. Do not clear the database to fix a single mapping.
- If the create request timed out before returning an ID, pause scheduling and inspect Immich for an existing album before retrying. Album names are ambiguous. A second create could duplicate the first. When an ID was returned and stored, a failed verification can safely resume against that ID.
- Earlier dry-runs could overwrite the local ownership list. Compare a pre-incident backup with current membership before resuming writes. A missing desired photo will be restored. Extra photos absent from the ownership list are retained because their origin is unknown. A manual photo incorrectly recorded as managed by an earlier release may need manual reconciliation.
- Review exports use the managed list. Manual additions are visible in Immich and may make the album larger than the rule limit.

## Phase 2C cache refresh

Plan for one preview download per eligible legacy asset lacking texture facts. A normal run handles this automatically. A trial against a disposable database does not warm the persistent cache. For rollback, restore the matching pre-upgrade database backup to avoid mixing sharpness scales.

## Scheduling and upgrades

1. Stop the old restart-enabled service before switching. Preserve the db folder, configuration and previous image. Verify the destination host, especially if the older Compose file ignored your .env URL. Never reuse mappings from another server.
2. Build with `docker compose build photo-scorer`. Both URL and key are required by Compose. Keep the URL free of credentials, query strings and the /api suffix. Check that enabled buckets are unique and dry-run values lowercase.
3. Run a disposable trial and inspect the exit status. The production command uses ./db. Only enable writes after verifying the destination and existing mappings.
4. Configure one external task. For example, on a Linux host with flock, use the following cron line after adjusting the path and ensuring Docker is on the scheduler PATH.

```cron
0 3 * * * cd /srv/immich-highlights && flock -n .run.lock docker compose run --rm -T photo-scorer
```

On a NAS use the task scheduler with overlapping runs disabled. Keep task logs private. Compose no longer restarts automatically. The unused SCORER_SCAN_INTERVAL_HOURS setting and APScheduler dependency were removed. The previous host log and temporary preview mounts are unnecessary. Review old directories separately for retained data.

## Before running a candidate

1. Confirm the revision, architecture and previous working image digest. Run the [offline checks](TESTING.md) with a fake key. Stop if the configured URL differs, dependencies fail to import or the model cannot load offline.
2. Check the effective album rules, filters and weights. Back up the database and configuration before changing versions. Keep one writer per database and preview directory.
3. Exercise a cold pass, repeated pass and forced pass with a temporary database and a stub. Compare selected IDs, mapping identity, exit codes and request counts. Stop on unexpected writes.
4. For explicitly authorized live verification, isolate a disposable album and database. Confirm the target and expected changes. Dry-run still reads private assets. Use a disposable copy of state when verifying existing mappings.
5. Confirm the scheduler captures failures. Test that a failed run alerts the operator and a second job cannot overlap.

## Recovery

- **Backup.** Pause writers. Locate the effective SCORER_DB_PATH and use SQLite backup to a private destination. Retain the matching image revision and configuration. Verify integrity on the copy, then test opening it in isolation. Keep API keys separate.
- **Unexpected membership.** Stop retries. Compare recorded bucket, album ID and member IDs with a read-only server snapshot. Identify manual edits and incomplete writes. Preserve both snapshots until the desired membership is confirmed. Force-rescore refreshes analysis and cannot repair a misleading mapping by itself.
- **Rollback.** Pause scheduling. Preserve the failed state, restore the previous image and compatible database copy to an isolated location, verify settings and reconcile remote membership before resuming. A local restore cannot undo an Immich write.
- **Slow or degraded results.** Check model availability, preview counts, cache hits, smart-search context and duplicate lookup errors. Reproduce on fixtures before rescanning a library.

## Release handoff

Record the candidate digest, test and CI results, supported architectures, known limitations, data compatibility, recovery evidence and release notes. Check fixture and model redistribution rights. Keep preparation local until publication is requested. See the [release skill](../.agents/skills/immich-highlights-release/SKILL.md).

## Album-specific review after upgrading

Back up SQLite before upgrading. Initialization adds the context table. Run all enabled rules once, using dry-run if appropriate, before inspecting their scores. A forced refresh is unnecessary for this change. Each processed bucket replaces its prior candidate rows. An interruption can leave partial results because writes commit per photo. Repeat a complete pass before reviewing. Disabled buckets can retain older results. Album mappings continue to reflect confirmed writes.
