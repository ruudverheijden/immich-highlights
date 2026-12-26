# Phase 5 operations plan

The first target is a Synology NAS running the existing one-shot Compose service. Phase 5 adds a repeatable way to run it, observe it, recover its state and upgrade it. The initial reference is the phase 4C merge at `72ff13b`.

Before the first NAS test, inventory the DSM and Container Manager versions, CPU architecture, Docker Compose binary and service account. Record the deployment directory, persistent database path, private backup destination and current working image digest. Confirm the Immich destination with dummy settings before using the live configuration. Start with one daily run at 03:00 NAS time as a proposed schedule. Adjust after measuring the workload and checking other NAS jobs.

## 5A · Scheduling

Addresses RUN-01, RUN-02 and RUN-03. The [scheduler wrapper](../tools/run-scheduled) takes an explicit deployment directory and locks the database directory before using the existing Compose service. It requires util-linux flock with conflict exit status support. It checks for a locally available image and disables pulling for scheduled runs. Manual and scheduled invocations share the wrapper. Check availability of flock and Compose under the actual DSM task account. See the [installation guide](OPERATIONS.md#synology-task-scheduler).

Acceptance requires a successful one-shot task, a visible nonzero exit on a simulated Immich error, and evidence that two overlapping invocations result in one writer. Verify service-account access to Docker and the database from DSM itself. Start with the stub on a disposable database. Use an isolated copy for any authorized live dry-run because it refreshes cached analysis.

[Synology Task Scheduler](https://kb.synology.com/nl-nl/DSM/help/DSM/AdminCenter/system_taskscheduler) · [Docker Compose run](https://docs.docker.com/reference/cli/docker/compose/run/)

## 5B · Monitoring

Addresses RUN-03 and PRIV-01. Save a private per-run summary with start time, end time, duration, exit code, outcome and image identifier. Record the last confirmed successful live run separately from dry-runs and skipped runs. Keep sanitized details in local logs with retention. Use DSM error notifications for failed invocations and a separate freshness check for a missed run. A proposed initial alert threshold is 36 hours for the daily schedule. Route notification tests to the operator and use only aggregate counts or incident categories.

Acceptance requires exercising success, failure, overlap, a missed schedule and a subsequent recovery. Verify that a dry-run or overlap skip leaves the last live-success timestamp intact. Capture evidence that alerts arrive and contain no credentials, asset IDs or private metadata.

[Synology Task Scheduler](https://kb.synology.com/nl-nl/DSM/help/DSM/AdminCenter/system_taskscheduler)

## 5C · Backup, restore and rollback

Addresses SYNC-01 and SYNC-02. Coordinate backup and restore with the same writer lock. Create a private SQLite backup with an integrity check. Record the image digest, schema or revision, runtime configuration and target library identity alongside it, with credentials managed separately. Keep a second copy off the NAS and agree on retention after measuring size and timing. Start with daily backups and an additional copy before upgrades. Measure how much data the procedure can lose and how long a restore takes.

Restore to an isolated directory and check integrity, album IDs, managed membership and pending additions. Rehearse resuming a partial edit against a stub and preserving a manually added photo. For an ambiguous album creation timeout, pause writes and reconcile the album in Immich before a retry. Restoring SQLite changes local state only. Use the existing [recovery runbook](OPERATIONS.md) to compare remote membership before resuming after a rollback.

Acceptance requires a timed restore from a backup copy, a successful recovery replay with the matching image, and a documented way to return to the last known good image and database.

## 5D · Release automation

Addresses QA-01 and RUN-01. Keep the existing Python and offline Docker checks. Add a release workflow that builds a candidate from the exact release revision and smoke-tests the resulting image on each supported architecture. Start with the actual NAS architecture and expand based on verified CPU dependencies and tests. Verify redistribution terms for bundled weights and dependencies before publishing an image. First rehearse the workflow without publishing a release.

Use an explicit release action to publish versioned images to GHCR once gates pass. Record the source commit, version, OCI digest, supported architectures, dependency inventory and release notes. The NAS configuration should pin the tested digest. Trial an upgrade using a copy of the database, then promote by replacing the pin during a planned maintenance window. Keep the previous digest and compatible backup available.

Acceptance requires traceability from a tag to the exact image tested, a successful pull and offline run on a supported architecture, and a successful upgrade and rollback rehearsal. Keep publication and promotion separate so the NAS maintains the operator's chosen version.

[GitHub Docker image publication](https://docs.github.com/en/actions/tutorials/publish-packages/publish-docker-images) · [GitHub Container registry](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry)

## Delivery order

1. Confirm the NAS environment and build the scheduler wrapper with synthetic tests.
2. Add monitoring and exercise the notifications with the wrapper.
3. Rehearse backup and restore before activating scheduled writes.
4. Rehearse the release workflow and a digest-pinned upgrade and rollback.
5. Record observed results in [verification](VERIFICATION.md) and update the operations guide with the tested commands.
