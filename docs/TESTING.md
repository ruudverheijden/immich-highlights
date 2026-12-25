# Test guide

Use Python 3.14 and uv 0.12.0 from the repository root. Install once with `uv sync --locked --extra dev`. Keep the checked-in model available. Use a disposable checkout for untrusted code.

| Scope | Command |
| --- | --- |
| Format check, lint and all tests | `./tools/test-local` |
| Album bookkeeping | `./tools/test-local -q tests/test_album_manager.py` |
| Cache and orchestration | `./tools/test-local -q tests/test_album_generator.py tests/test_pipeline.py` |
| API contracts | `./tools/test-local -q tests/test_immich_client.py` |
| Score helpers | `./tools/test-local -q tests/test_scoring_engine.py` |
| Selection and warm configuration changes | `./tools/test-local -q -k "selection or diverse"` |
| Event estimates and scoped report | `./tools/test-local -q -k "event or overlapping"` |
| Blind study and rating validation | `./tools/test-local -q tests/test_validate_preferences.py` |
| Ranking report | `./tools/test-local --golden` |

The [runner](../tools/test-local) copies working Python files directly under src, tests and tools, the golden fixtures, model and example TOML files into a disposable directory. Add new nested modules or fixture directories to its input list when introducing them. It clears inherited variables and uses a temporary home. It does not block networking. Use mocked clients. Arguments select pytest only, except for --golden. A failed command returns nonzero. Compare any failures to [recorded evidence](VERIFICATION.md).

For the canonical checks in [AGENTS.md](../AGENTS.md), use a clean checkout without private settings or an isolated snapshot as described in the verification record. Black without --check can rewrite files. Review any formatting diff. Avoid direct pytest in a checkout with personal .env settings.

## Golden benchmark modes

- Live inference uses the shipped YOLO weights on CPU at confidence 0.5. Detector errors fail evaluation. The normal service continues with its existing warning behavior.
- Run `./tools/test-local --golden --replay tests/golden_images/facts.json` to score pinned facts without inference. Add `--scoring-config scoring.toml.example` to compare a configuration. Replay reads human targets from the manifest and checks the manifest and fixture digest. The model digest records provenance.
- After an intentional change to fixture files, manifest or analysis, generate a separate candidate snapshot with the command below. Review score, ranking and measurement differences before replacing the tracked file. Use the same frozen inputs across scoring-only changes. Relative outputs inside the runner disappear with its disposable directory.

```sh
candidate=$(mktemp)
./tools/test-local --golden --save-facts "$candidate"
./tools/test-local --golden --replay "$candidate"
```

The test suite runs both modes. A third check orders equal scores with rejects first and accepts last to exercise the least favorable cutoff order. This permutation is a test only. Selection in the application uses the original candidate order.

## Regression matrix

| IDs | Reproduce and assert |
| --- | --- |
| DISC-01, DISC-02, FILTER-01 | Fix the clock, inspect both search payloads, change page size at the limit, widen context and exclude unrelated IDs. |
| CACHE-01, CACHE-02, DATA-01 | Count previews across repeated passes. Change metadata only, then weights, then force a pass. Compare both rule orders in SQLite. |
| SCORE-01, SCORE-02, DUP-01, SEL-01 | Use fixed facts, assert individual components and score limits. Test close timestamps with distant hashes, visual groups, representatives and ties. Follow [scoring](SCORING.md). |
| SYNC-01, SYNC-02 | Seed A locally and remotely. Simulate B, assert A survives, apply B with a fake client, repeat with no writes, then interrupt remove/add and retry. |
| RUN-01 through RUN-03 | Test the shipped command, configured host and exit code with a stub. A build or CLI help alone cannot prove a full pass. |

## Offline Docker checks

Run `./tools/test-docker` from the repository root with Docker Compose v2 and Python 3 on the host. Pass a local tag as an optional argument. The build downloads locked dependencies. The [build allowlist](../.dockerignore) excludes personal settings, tests and data. Runtime checks use Docker networking disabled and no host volumes.

1. [The runner](../tools/test-docker) renders Compose with synthetic variables and no .env, rejects an empty URL and checks the target, dry-run default and restart policy.
2. It builds the image, inspects the default command and invokes CLI help with the shipped Python.
3. [The integration harness](../tools/docker_smoke.py) verifies CPU inference with packaged weights and all three TOML files. A loopback HTTP stub serves a synthetic PNG. The CLI must score it, reuse it on a second pass and fetch it again for each of the three forced windows. The harness seeds three existing album mappings. Dry-runs must preserve these records without album writes. Two subsequent write-enabled runs against the stub must preserve manual additions and issue exactly one addition and removal per album across both passes.
4. A simulated HTTP 503 must produce exit 1. This covers request failure during discovery. Real server permissions, partial album writes and NAS scheduling need separate checks.

The [CI workflow](../.github/workflows/ci.yml) runs independent Python and Docker jobs. The Python job checks the lockfile, syncs the dev extra and runs the isolated suite including the golden quality gate. Keep existing failures visible. Check hosted logs before claiming remote success.

## Workflow changes

Check shell syntax with `sh -n tools/test-local`. Validate skill frontmatter, template metadata, relative document links and referenced IDs. Test a passing selector, the full suite and the benchmark. Confirm expected failures propagate. Record changes to the baseline explicitly.

For DATA-01 run `./tools/test-local -k overlapping` to compare both rule orders, independent HTML reports, the ranking limit and an empty rerun. For PRIV-01 check synthetic marker exclusion with `./tools/test-local -k 'overlapping or redacts or invalid_json'`. The Docker smoke test counts reads across three overlapping windows and verifies the score and label join.


## Scheduler checks

Run `./tools/test-local -q tests/test_nas_scheduler.py` for preflight, overlap and exit-code checks with a simulated Docker CLI. On a host without util-linux flock these tests use Python fcntl for the same advisory lock. In Docker CI, `python3 tools/scheduler_smoke.py highlights-local-check` uses native flock and real Compose. Run it after `./tools/test-docker` to reuse the candidate image. It starts a synthetic Immich server on an internal network and uses a temporary database. It checks successful scoring, concurrent invocation, a 503 that yields exit 1, and retry. The local test does not exercise DSM's task-account environment.

The scheduler tests also simulate DSM abnormal-exit notifications through the wrapper output and exit status. Test missing and stale live-success records, failure, dry-run, lock skip and live recovery. Keep actual email delivery and watchdog behavior during a NAS outage separate from local evidence.

## SQLite recovery checks

Run `./tools/test-local -q tests/test_sqlite_state.py`. The tests use temporary deployments, committed WAL data and a synthetic Immich album. They cover backup and integrity checks, isolated restore, preservation before rollback, lock contention, library mismatches and corrupted bundles. The restored pending update is replayed twice to verify it preserves a manual addition without duplicating writes.


## Release rehearsal

Run the [Release image workflow](../.github/workflows/release.yml) with publish unchecked and the target architecture. A release-tooling push on a feature branch also exercises the AMD64 rehearsal. On a matching local Docker engine, run `./tools/release-candidate v0.1.0 arm64 /path/to/private-output` after the locked developer checks. The host needs Python for the synthetic scheduler fixture and util-linux flock for the native lock. The candidate runs the existing offline checks against the exact built image and exports a private archive. The Compose smoke test also renders a synthetic digest-pinned overlay and verifies the absence of a build definition. A rehearsal exercises no GHCR credentials and produces no registry digest.
