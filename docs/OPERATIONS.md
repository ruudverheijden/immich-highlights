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
4. Configure one external task using the wrapper below. Compose keeps its one-shot `restart: "no"` policy.

### Synology Task Scheduler

Use a deployment directory containing `docker-compose.yml`, the scheduler wrapper and the local environment file. The wrapper expects the shipped `./db:/app/db` bind mount. If you relocate the database directory, point `./db` at that same physical directory so every invocation uses the same lock. Keep the temporary trial database in a separate deployment directory. Use a prebuilt image for each installation.

Run these checks as the DSM task user with the same PATH as the task. Confirm DSM and Container Manager versions in the DSM interface. The wrapper checks Compose configuration, Docker Engine access, local image availability and the lock. The lock and `db` directory may be created during this check.

```sh
cd /volume1/docker/immich-highlights
docker compose build photo-scorer
./tools/run-scheduled --check "$PWD"
```

Open **Control Panel → Task Scheduler** and create a scheduled user-defined script. Use an account authorized for Docker and the database directory. Use the actual NAS path and make the scheduler's PATH include Docker and util-linux `flock` with `-E` support. A proposed initial schedule is daily at 03:00 NAS time. Keep the task disabled until the disposable trial and recovery rehearsal pass.

```sh
/volume1/docker/immich-highlights/tools/run-scheduled /volume1/docker/immich-highlights
```

Use the same command for a manual run. The wrapper logs a skipped run and returns zero on lock contention. This releases the scheduler without marking that invocation as a completed scorer run. The operating system releases the lock when its holders exit. A deterministic container name derived from the physical database directory catches a lingering scorer container if Compose is interrupted. Investigate an existing-name error with Docker and confirm that the previous container has stopped before retrying. Keep task output private.

[Synology Task Scheduler](https://kb.synology.com/nl-nl/DSM/help/DSM/AdminCenter/system_taskscheduler)

### Failed and missed runs

Enable **Send run details by email** and **only when the script terminates abnormally** for the scorer task. The scheduler prints a sanitized status with its outcome and stage. A failed scorer retains its exit code. The wrapper suppresses raw Compose and container output from scheduled runs. Use an isolated manual diagnostic run if you need detailed private logs.

Create a second DSM task for the freshness check. A suggested schedule is every six hours. The default threshold is 36 hours since the last successful live run. Set `IMMICH_HIGHLIGHTS_MAX_AGE_HOURS` in the watchdog task environment to override it with an integer from 1 to 999.

```sh
/volume1/docker/immich-highlights/tools/run-scheduled --watch /volume1/docker/immich-highlights
```

Use the same abnormal-exit notification option for this task. It exits 1 with a short message when no live success has been recorded, the last success is stale, or the timestamp is invalid. It exits zero after a recent live success. Enable it when live scheduling starts. An outage produces a notification on each overdue check until the next successful run. This check can detect a missed scorer job while DSM is still running. A separate external check would be needed to detect a NAS outage.

The runner uses Compose's environment precedence, with `SCORER_DRY_RUN=true` as the default. It passes the resolved value explicitly to the scorer. Keep this setting in the task environment or deployment `.env`. Dry-runs and lock skips leave the live-success timestamp intact.

Private status records live in `db/.scheduler`. Each invocation prints a short summary. The wrapper keeps one status file per outcome with timing, exit code and image ID, plus an atomic last-live-success timestamp. Configure DSM task-output retention separately if keeping its run history. The local verification covers the messages and exits DSM uses. Check actual email delivery during the NAS rollout. [Synology Task Scheduler](https://kb.synology.com/nl-nl/DSM/help/DSM/AdminCenter/system_taskscheduler)

## Before running a candidate

1. Confirm the revision, architecture and previous working image digest. Run the [offline checks](TESTING.md) with a fake key. Stop if the configured URL differs, dependencies fail to import or the model cannot load offline.
2. Check the effective album rules, filters and weights. Back up the database and configuration before changing versions. Keep one writer per database and preview directory.
3. Exercise a cold pass, repeated pass and forced pass with a temporary database and a stub. Compare selected IDs, mapping identity, exit codes and request counts. Stop on unexpected writes.
4. For explicitly authorized live verification, isolate a disposable album and database. Confirm the target and expected changes. Dry-run still reads private assets. Use a disposable copy of state when verifying existing mappings.
5. Confirm the scheduler captures failures. Test that a failed run alerts the operator and a second job cannot overlap.

## SQLite backup, restore and rollback

Use the [SQLite state tool](../tools/sqlite_state.py) on the host with Python 3.11 or newer. Run from the deployed source checkout and use the standard Compose bind mount at `DEPLOYMENT/db/scorer.db`. The tool and the scheduler share `db/.run.lock`. Pause scheduling for a restore and check that no scorer container is still running. Direct database tools and manually launched containers can bypass the advisory lock.

### Back up

Create the parent backup directory on private storage. Use a fresh bundle name for each run. Give each Immich installation a stable short label and keep the same label for restore. Record the running image digest with `--image sha256:…` when available. Keep a copy of the matching Compose file and settings in private storage, with credentials managed separately.

```sh
python3 -m tools.sqlite_state backup "$deployment" "$backup_root/weekly-01" \
  --library home-immich
```

The backup uses SQLite's online backup API, including committed data still held in WAL. It verifies integrity and publishes a checksum in the manifest. A bundle without a valid manifest is incomplete. Keep an off-NAS copy, back up before upgrades and do a restore rehearsal before choosing a retention schedule.

### Restore to an isolated directory

Prepare a separate Compose directory with a copy of `docker-compose.yml` and no database. Use the same library label. The tool verifies the bundle before creating the destination database. Confirm the printed image digest against your deployment notes. Use the matching image and run with a synthetic Immich server for a rehearsal.

```sh
python3 -m tools.sqlite_state restore "$trial_deployment" "$backup_root/weekly-01" \
  --library home-immich
```

### Roll back an existing deployment

Before replacing a valid database, preserve its current state in a new bundle. Supply the currently deployed image digest via `--current-image sha256:…` when available. A corrupt source may prevent the preservation step. In that case recover into an isolated directory and retain the damaged files for diagnosis.

```sh
python3 -m tools.sqlite_state restore "$deployment" "$backup_root/weekly-01" \
  --library home-immich --preserve "$backup_root/pre-rollback"
```

Pin the previous compatible image separately. Compare the restored album mappings and pending additions with current Immich membership before resuming scheduled writes. Restoring SQLite does not rewind changes already applied to Immich. Review unexpected membership against a read-only server snapshot, including manual edits. Force-rescore refreshes analysis and cannot repair ownership records. For a lost album creation response, follow the [interrupted update procedure](#recovering-an-interrupted-album-update).

For slow or degraded runs, check model availability, preview counts, cache hits, smart-search context and duplicate lookup errors. Reproduce on fixtures before rescanning a library.

## Release images with GitHub Actions

The [Release image workflow](../.github/workflows/release.yml) accepts a version, one architecture and a publish switch. Start with **publish unchecked**. Pushes that change release tooling on a feature branch also trigger an AMD64 rehearsal with publish disabled. The workflow checks the locked Python environment, builds one native image, runs offline Compose and Immich smoke tests, verifies scheduler behavior and saves and reloads the candidate. A rehearsal requests read access and skips the registry job. The Actions summary records the source commit, platform, local image ID and Python dependencies.

For a real release, verify the target NAS architecture and applicable redistribution terms for the bundled YOLO weights, software and dependencies. Dispatch from `main` with publishing explicitly enabled. The publish job uses the tested archive from the candidate job and verifies its revision and image ID. It refuses to overwrite an existing version tag. The tag is architecture-specific, for example `v0.1.0-amd64`. It pulls the pushed image by its registry digest and checks the configuration ID against the tested copy. Use the resulting **NAS pin** from the job summary. The registry manifest digest and the local image ID are different identifiers.

[GitHub Docker image publication](https://docs.github.com/en/actions/tutorials/publish-packages/publish-docker-images) · [Docker image digests](https://docs.docker.com/learn/content/prove-where-your-image-came-from/) · [Ultralytics licensing](https://www.ultralytics.com/license)

## Upgrade the NAS by image digest

1. Pause the scorer and watchdog tasks. Confirm that no scorer container is still running. Record the current image digest and keep a copy of the active Compose configuration, operator settings and private environment file. If the current image is a local build without an accessible registry digest, save that image locally before switching. Make and verify a SQLite backup as described above.
2. Copy [the release overlay](../docker-compose.release.yml.example) to `docker-compose.release.yml` in the deployment. Set `IMMICH_HIGHLIGHTS_IMAGE` in the private `.env` to the complete NAS pin, such as `ghcr.io/OWNER/REPOSITORY@sha256:…`. The overlay removes the build definition and uses the existing database mount and scheduler lock. Compose must support the `!reset` merge tag. Verify the syntax with the installed DSM Compose version before adopting the overlay.
3. Pull the exact pinned image explicitly. For a private GHCR package, use a separate read-only registry credential authorized to pull the package. Replace the illustrative value below with the real pin.

   ```sh
   pin='ghcr.io/OWNER/REPOSITORY@sha256:…'
   docker pull "$pin"
   docker image inspect --format '{{.Os}}/{{.Architecture}}' "$pin"
   docker compose -f docker-compose.yml -f docker-compose.release.yml config --images photo-scorer
   ./tools/run-scheduled --check "$PWD"
   ```

4. Rehearse the upgrade in a separate deployment with a copy of the database, a matching configuration and dry-run enabled. Confirm the effective destination and the selected digest. A live dry-run reads private assets and refreshes the copied cache. Once the trial passes, keep the exact pin in the production deployment, verify the first supervised run and resume the DSM tasks. The scheduler requires the image to be local and does not pull it.

## Roll back an image upgrade

Pause the scheduled tasks and preserve the failed state. Select the previous recorded digest using the same `IMMICH_HIGHLIGHTS_IMAGE` setting and pull it if absent. For a previous local build, restore its saved archive and the previous Compose configuration. If the old release requires the corresponding previous database, restore its bundle with `tools.sqlite_state restore --preserve` as described above. Reconcile remote album membership, verify the old image with an isolated trial, then run the scheduler preflight before resuming the tasks.

Record candidate evidence, supported architectures, known limitations, database compatibility, upgrade and rollback evidence in the release handoff. See the [release skill](../.agents/skills/immich-highlights-release/SKILL.md).

## Album-specific review after upgrading

Back up SQLite before upgrading. Initialization adds the context table. Run all enabled rules once, using dry-run if appropriate, before inspecting their scores. A forced refresh is unnecessary for this change. Each processed bucket replaces its prior candidate rows. An interruption can leave partial results because writes commit per photo. Repeat a complete pass before reviewing. Disabled buckets can retain older results. Album mappings continue to reflect confirmed writes.
