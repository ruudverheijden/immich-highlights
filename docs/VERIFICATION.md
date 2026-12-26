# Verification record • 24 December 2026

[Phase 0 findings](TECHNICAL_AUDIT.md) · [Per-photo results](golden-baseline.csv)

## Snapshot and isolation

Local main `9d1bd52db53c98398bc4e62fbef16083ac903cbd`, HEAD `36d316579bb147a0d4c87b6d7e701f3b3236bd35`. The branch is four commits ahead of local main. No remote refresh. The working tree adds changes to scoring_engine.py, semantic_analysis.py and evaluate_golden_images.py. An unrelated modified .DS_Store was excluded. The SHA-256 of the Git diff for the three Python paths in that order was `efb9a1d3be9c74ec95adf0a05eab917ed69f1bdfe2ab506f047d4456b1bb0782`. Local results depend on that uncommitted snapshot.

Tests ran from temporary copies of git archive HEAD, with the three working files overlaid for local measurements. The repository virtual environment supplied Python and dependencies. No local .env, private TOML, database or credentials were copied. Coverage 7.18.0 was installed in a temporary target. YOLO and Matplotlib used temporary config directories. The build used public dependency downloads. All container launches had networking disabled.

macOS ARM64, Python 3.14.6, uv 0.12.0, pytest 9.1.1, Black 26.5.1, Flake8 7.3.0, torch 2.13.0, Ultralytics 8.4.110, opencv-python-headless 5.0.0.93. Model yolov8n.pt SHA-256 `f59b3d833e2ff32e194b5bb8e08d211dc7c5bdf144b90d2c8412c47ccfc83b36`.

## Automated checks

| Check | Result |
| --- | --- |
| uv lock --check --offline | Passed, 79 packages resolved. A locked dev sync dry-run also resolved. |
| .venv/bin/black . | 35 files unchanged in the isolated local snapshot. |
| .venv/bin/flake8 . | Passed in the same snapshot. |
| HEAD pytest | 125 passed, 1 failed in 24.08 s. Only the golden benchmark failed. |
| Local pytest | 123 passed, 3 failed in 10.11 s. A separate quiet run reproduced the same failures in 7.86 s. |
| Local statement coverage | 86% across src, 275 of 1,969 statements missed. 123 passed and 3 failed under coverage. No branch coverage measured. |
| Docker build | Passed on linux/arm64. Docker inspected size 18,722,407,781 bytes. Both OpenCV packages and CUDA dependencies installed despite CPU inference. |
| Default command and python app.py --help | Both failed importing dotenv through /usr/local/bin/python. |
| /app/.venv/bin/python app.py --help | Failed importing cv2. ldd found missing libxcb.so.1, libGL.so.1, libglib-2.0.so.0 and libgthread-2.0.so.0. No yolov8n.pt found under /app. |
| Compose render with a dummy server | Ignored the supplied URL and used a literal private address. Dry-run defaulted to true and restart was unless-stopped. Compose also warned about obsolete version syntax. |

Coverage by module, rounded to whole percentages.

| Area | Statement coverage |
| --- | --- |
| Execution | app 68%, pipeline 56%, album_generator 56%, album_manager 94% |
| Configuration and I/O | config 94%, album_rules 88%, immich_client 80%, db 95% |
| Discovery and analysis | asset_discovery 89%, filtering 89%, asset_analysis 87%, technical_analysis 51%, semantic_analysis 82% |
| Ranking and review | curation 82%, scoring_engine 98%, duplicate_detection 92%, selection 100% (3 statements), export_review 91% |

The two additional failures in tests/test_scoring_engine.py are test_individual_scoring_rules_are_explainable (blur 250 returned 0, expected 10) and test_contrast_helpers_and_clamp_score (portrait 10 returned 4, expected 10). The first failure also prevents later assertions in that test from running. The changed large-image bonus needs its own case.

## Golden evaluation

35 fixtures with 4 accept, 10 neutral and 21 reject labels. The top 10 must include at least 3 accepts and at most 1 reject. Spearman correlation is informational. Every variant failed the rejection limit.

| Scoring rules | Detector in evaluator | Accepts | Rejects | Spearman |
| --- | --- | ---: | ---: | ---: |
| HEAD | Disabled as committed | 2/4 | 4 | 0.283 |
| Local | Disabled | 2/4 | 4 | 0.392 |
| HEAD | YOLO 0.3 | 2/4 | 4 | 0.318 |
| HEAD | YOLO 0.5 | 2/4 | 3 | 0.322 |
| Local | YOLO 0.3 | 3/4 | 3 | 0.491 |
| Local | YOLO 0.5 as in working tree | 3/4 | 3 | 0.504 |

For the intermediate variants, substitute only the local scoring module for local rules, only the local semantic module for threshold 0.5 and remove the evaluator's empty person detector override for YOLO. The local rules condition sharpness and large-image bonuses on person detection and cap portrait quality at 4 without a person. The two endpoints therefore differ in both the scoring and the measurement method.

The [CSV](golden-baseline.csv) records the exact descending order from both pytest reports. A repeat with YOLO reproduced all 35 local ranks and scores. Man-portrait rose from 19 to 4. Dog-portrait remained outside the top ten. The local false inclusions are sharp-generated-pattern-yellow-blue, black-white-desks and brick-building. Eight fixtures tie at 54 across positions 7–14. Input order determines four of the ten selections. One accepted photo changes recall by 25 percentage points.

The evaluator selects before reporting duplicate groups. It uses fixture files, supplied metadata and default weights. It does not simulate Immich preview sizes, search context, cache behavior or final album sync. Keep these numbers separate from album-level quality.

## Focused experiments with synthetic data

1. **Mapping drift.** Seed an in-memory SQLite mapping for bucket b, album 1 and member A. Call AlbumManager.ensure_album with B and a dry-run ImmichClient. The mapping became B and updated was true. Replace the client with a recording mock and request B again. The manager returned updated false and made zero client calls.
2. **Metadata drift.** Use one gray 100 × 100 PNG, constant checksum, empty faces and a stub detector. First pass with rating 1 and favorite false scored 0. Change the metadata to rating 5 and favorite true. The normal pass retained 1, false and score 0. A forced pass stored 5, true and score 64. Cumulative preview downloads were 1, 1 and 2.
3. **Request failure.** Stub context and configuration and raise requests.Timeout from run_album_generation_stage. run_pipeline logged the failure and returned None. The resulting success exit is inferred from app.py, not a measured container exit.
4. **Pagination.** Simulate metadata pages starting at (page − 1) × size. With page_size 4 and max_assets 6, iter_assets emitted 0, 1, 2, 3, 2, 3. Server semantics remain unverified.
5. **Model loading.** Evaluate all 35 images, then temporarily wrap _load_yolo_model with lru_cache in the same process. Elapsed times were 7.44 s and 3.54 s with identical correlation. The wrapper recorded one miss and 34 hits. Sequential warm-up confounds timing. Repeat in alternating order before estimating a speedup.
6. **pHash cost.** For 100, 500 and 1,000 random 64-bit hashes (seed 42, threshold 6, equal scores, no groups), one call to duplicate_groups_from_phashes took 0.004, 0.102 and 0.538 s respectively. These are single local observations excluding I/O and timestamp checks.

## Reproduction

Run from the audited branch with the original working files available. The following recipe builds two temporary trees and uses the existing local interpreter. Coverage requires coverage.py on the interpreter path. Keep the temporary directory outside a tree containing .env files.

```sh
root=$PWD
audit=$(mktemp -d)
mkdir "$audit/head" "$audit/local"
git archive 36d3165 | tar -x -C "$audit/head"
cp -R "$audit/head/." "$audit/local/"
cp src/scoring_engine.py src/semantic_analysis.py "$audit/local/src/"
cp tools/evaluate_golden_images.py "$audit/local/tools/"
export YOLO_CONFIG_DIR="$audit/yolo" MPLCONFIGDIR="$audit/mpl"
cd "$audit/head"
"$root/.venv/bin/python" -m pytest -q --tb=short
cd "$audit/local"
uv lock --check --offline
"$root/.venv/bin/black" --check .
"$root/.venv/bin/flake8" .
"$root/.venv/bin/python" -m pytest
"$root/.venv/bin/python" tools/evaluate_golden_images.py tests/golden_images/manifest.toml
"$root/.venv/bin/python" -m coverage run --source=src -m pytest -q
"$root/.venv/bin/python" -m coverage report
```

The failed checks above intentionally return nonzero. Run the following separately in the isolated local copy. The audit used a temporary image tag.

```sh
IMMICH_API_URL=http://example.invalid IMMICH_API_KEY=fake docker compose --env-file /dev/null config
mkdir "$audit/build"
cp -R src Dockerfile pyproject.toml uv.lock *.toml.example "$audit/build/"
docker build -t highlights-phase0 "$audit/build"
docker run --rm --network none highlights-phase0
docker run --rm --network none highlights-phase0 python app.py --help
docker run --rm --network none highlights-phase0 /app/.venv/bin/python app.py --help
```

**Unverified** — deployed Immich API behavior and permissions, real album writes and recovery, NAS hardware performance, other container architectures, long-running scheduling, personal photo quality, hosted CI and a clean production run. No production data was needed for these checks.

## Phase 1 workflow verification · 24 December 2026

Same HEAD and pre-existing local Python edits as phase 0. Changes covered repository guidance, documentation, skills, templates, ignore rules and the local test runner.

| Local check | Observed result |
| --- | --- |
| sh -n tools/test-local | Passed |
| SCORER_DRY_RUN=invalid ./tools/test-local -q tests/test_config.py | Seven passed. The deliberately invalid parent setting did not leak into configuration imports. |
| ./tools/test-local | Formatting and lint passed. 123 passed and the same three tests failed. Exit 1 propagated. |
| ./tools/test-local --golden | Exit 1, recall 0.750, three rejects and Spearman 0.504. Matches the phase 0 working tree. |
| Canonical Black, Flake8 and python -m pytest commands in a separate temporary snapshot | 35 Python files unchanged, lint passed, 123 passed and the same three failures. |
| Skill Creator quick validation | QA, scoring and release skills passed structural validation. |
| Documentation and templates | Checked relative file targets, unique requirement IDs and references, skill names and YAML frontmatter for skills and issue forms. |

The local workflow reproduces known failures. No application fix, Docker rebuild, hosted CI run, GitHub template rendering, live integration, skill discovery in a new session or publication was verified in this phase.

## Phase 2A · 24 December 2026

RUN-01, RUN-02, RUN-03, CFG-01 and QA-01. Working changes on 1a35bb2, including the scoring experiment committed separately as d41879e. Local macOS ARM64, Python 3.14.6 and uv 0.12.0. Used a fresh locked dev environment in temporary storage and disposable source copies. No live server credentials or personal database were used.

| Check | Result |
| --- | --- |
| Regression reproduction | Nine new CLI, URL, boolean and bucket cases failed before fixes. Added a tenth case for missing credentials before database access. |
| uv lock --check and uv sync --locked --extra dev | Passed. 58 locked packages across targets. Linux CPU wheels and headless OpenCV only. |
| ./tools/test-local -q tests/test_config.py tests/test_album_rules.py tests/test_pipeline.py tests/test_scorer_cli.py | 34 passed |
| .venv/bin/black . and .venv/bin/flake8 . | 36 Python files unchanged, lint passed |
| .venv/bin/python -m pytest and ./tools/test-local | Both reported 133 passed and 3 failed. Same golden, blur and portrait failures as phase 1. Recall 0.750, three rejects, Spearman 0.504. The Python CI job should remain red until resolved. |
| ./tools/test-docker highlights-phase2a | Passed on Linux ARM64. Image ID 9e3b6267e3d1, 1,854,406,847 bytes compared with 18,722,407,781 in phase 0. |
| DOCKER_DEFAULT_PLATFORM=linux/amd64 ./tools/test-docker highlights-phase2a-amd64 | Passed under Docker Desktop emulation. Image ID ceee3b1927b6, 2,091,123,227 bytes. |
| CI definition | Parsed workflow YAML locally. Checked the two job commands locally. Hosted execution remains pending. |

Both builds used a network for installation. Both runtime suites disabled external networking. Compose rejected the missing URL and forwarded the synthetic URL. CLI help and real CPU inference succeeded. A loopback stub supplied one synthetic asset across three windows. Preview counts were one cold, zero additional warm and three additional forced. SQLite contained the score and no mapping. No album writes were attempted. The simulated discovery HTTP 503 exited 1, reproducing the difference from the earlier CLI that returned zero.

**Remaining scope** — no physical NAS, hosted runner, production scheduler, real Immich server, existing mapping simulation or album write recovery was validated in this phase. Keep SYNC-01, CACHE-01 and SCORE-02 open. Use the disposable trial instructions before touching existing state.

## Phase 2B · 24 December 2026

Working changes on 8beba3b. Six regressions reproduced before implementation covering simulation drift, incomplete addition, interrupted writes, metadata and smart-search pagination, and cached person and metadata facts.

| Check | Result |
| --- | --- |
| Focused pytest via tools/test-local | 49 passed across test_album_manager, test_album_generator, test_db, test_immich_client and test_packaged_scoring_defaults_match_python |
| Black and Flake8 | 36 Python files unchanged in the final isolated check, lint passed |
| Full python -m pytest and tools/test-local | Both reported 144 passed, 3 failed. Same two helper assertions and golden benchmark as phase 2A. Recall 0.750, three rejects, Spearman 0.504. |
| ./tools/test-docker highlights-phase2b | Linux ARM64 image 9bd602debeef passed offline CPU inference, cold/warm/forced passes, existing membership sync, repeat and HTTP 503 exit checks |

The loopback HTTP stub retained each manual member across three mapped buckets. Dry-runs did not write to albums or alter confirmed mappings. Two write-enabled simulated passes together issued one PUT and one DELETE per bucket. SQLite tests covered partial additions and removals, restarting after a lost response with a changed selection, missing legacy members, and failed verification after creation with a known ID.

No production server, real album mutation, hosted CI or phase 2B AMD64 rebuild was used. Recovery cannot infer the identity of an album if creation succeeds remotely and no ID reaches local storage. Earlier mapping corruption may require a backup to recover ownership. The per-album review history limitation DATA-01 remains open.

## Phase 2C · 24 December 2026

Compared working changes with b752cc6. The original manifest, 35 fixtures, four accepted examples, 21 rejects, order, model and confidence 0.5 were preserved. The two helper failures reproduced with the old unconditional expectations. Tests now check bonuses with a detected person and separately verify absent-person caps and penalties.

### Controlled comparisons

Rescored the same measured inputs using either the original or scaled Laplacian variance. Switched each texture penalty independently. [Per-photo ranks and component changes](golden-phase2c.csv) use the previous working scores from the historical CSV, checked against all 35 baseline scores. Component differences precede clamping.

| Sharpness | Texture penalties | Accepted in top ten | Rejects in top ten | Spearman |
| --- | --- | ---: | ---: | ---: |
| Original | None | 3 | 3 | 0.504 |
| Original | Low entropy | 3 | 2 | 0.584 |
| Original | Dense edges | 3 | 2 | 0.513 |
| Original | Both | 3 | 1 | 0.593 |
| Scaled | None | 4 | 4 | 0.648 |
| Scaled | Low entropy | 4 | 3 | 0.735 |
| Scaled | Dense edges | 4 | 2 | 0.663 |
| Scaled | Both | 4 | 1 | 0.750 |

Dog-portrait, backpack-cyclist and night-city-view entered. The yellow-blue pattern, black-white-desks and brick-building left. Backpack-cyclist is the remaining reject, gaining 30 points when scaled sharpness crosses both thresholds. Four of six tied images at 54 fit the selection. With adverse ordering the dog portrait drops out, leaving three accepts and one reject, still within limits.

### Executed checks

- Black left 36 Python files unchanged and Flake8 passed. The canonical isolated Python suite and tools/test-local both passed all 154 tests.
- Live YOLO evaluation, frozen replay and the network-disabled Linux ARM64 container using packaged scoring.toml produced the same top ten and reported metrics. The container used read-only fixture and evaluator mounts.
- tools/test-docker highlights-phase2c passed CPU inference, simulated synchronization, dry-run, retry and HTTP failure on ARM64 image a95d397e7382.
- These 35 images were used for tuning. No independent holdout, private library, hosted CI or phase 2C AMD64 run was evaluated. Results cover ranked fixtures before album deduplication.

## Phase 3 · DATA-01 and PRIV-01 · 24 December 2026

Compared with d234dc9. Initial regression cases exposed missing bucket scores and private markers in diagnostics.

- Automated checks passed in an isolated locked development copy. Black and Flake8 passed. Python pytest passed 158 tests in 19.03 s and tools/test-local passed 158 in 5.34 s.
- Synthetic SQLite and HTML tests reversed overlapping windows. A ten-point penalty changed the weekly winner only. Both orders retained the correct labels, summaries and scores. An empty weekly rerun preserved monthly candidates. Diagnostic checks covered HTTP failures, invalid JSON and private album and filter markers.
- Offline Docker simulation passed CPU inference, dry-run, sync, retry and HTTP failure. One shared asset produced three bucket records. Cold, warm and forced passes downloaded 1, 0 and 1 previews respectively. Each pass fetched metadata, faces and duplicate groups once.
- CPU golden evaluation passed with recall 1.000, one reject and Spearman 0.750. All 35 final scores compared equal. Timed two consecutive manifest evaluations per version in one fresh process per version after imports. First and second wall times were 4.371 and 3.049 seconds before, 4.200 and 2.920 after. Total YOLO constructions fell from 70 to 1. Both passes performed inference. These single measurements exclude network and SQLite costs and do not predict production throughput.

No live Immich calls, hosted CI, NAS deployment or independent preference set were tested.

## Phase 4A · SEL-02 measurement

Starting snapshot 0184ea9. Five focused cases passed. In an isolated locked development copy Black left 40 files unchanged, Flake8 passed and pytest passed 162 tests in 19.47 s. The isolated test-local run passed 162 tests in 5.31 s including the golden gate.

Synthetic cases covered midnight, timezone offsets, floating clocks, invalid and missing times, inclusive gap and span boundaries, reversed input, stale bucket removal and legacy review compatibility. A five-photo example represented one of two events with two picks from the same event and one unassigned pick. Reversing weekly and monthly rules retained the expected winners and showed each local pick in scoped HTML.

Offline Docker passed CPU inference, dry-runs, sync, retry and HTTP failure. All three buckets recorded the sample without capture time as unassigned and selected. No live library, hosted CI or independently annotated events were used. This verifies measurement behavior only. Event accuracy and diversity gains remain open.

## Phase 4B · Optional event diversity

Compared with clean 10a8993. The same 35-image CPU YOLO manifest, model, scoring weights and evaluator produced byte-identical tools/test-local --golden reports. No entrants, exits or missed accepts. Recall 1.000, one selected reject (backpack-cyclist), Spearman 0.750. Four of six tied at 54 entered in manifest order. This measures individual ranking only.

Synthetic post-deduplication comparison at four places with scores 95, 84, 83, 82, 81, 80 and 60. The first four share one event and each remaining photo belongs to another. Enabling the default bounds replaced 82 with 81 and 83 with 80. Coverage rose from one to three events and the largest group fell from four to two picks. Total score fell from 344 to 340. The 60-point candidate stayed out. Across 1,024 event assignments and seven limits the selector preserved size, ordering and existing events. A separate warm pipeline run toggled diversity off, on and off, verifying the simulated album IDs, comparison metrics, scoped HTML and removal of stale swaps without additional previews.

The focused selection, diversity and overlapping-window run passed 17 tests. In the isolated development snapshot Black left 41 files unchanged, Flake8 passed, Python pytest passed 176 tests in 19.82 s and tools/test-local passed 176 in 5.38 s. Offline Docker passed CPU inference, dry-runs, sync, retry and HTTP failure with the packaged default off. No live library, hosted CI or independently annotated events were used. Personal preference and event accuracy remain open for phase 4C.

## Phase 4C · DATA-02 blind validation tooling

Compared with clean a7f596d. Eight focused tests passed. In an isolated copy Black left 43 files unchanged, Flake8 passed, Python pytest passed 184 tests in 17.73 s and tools/test-local passed 184 in 5.34 s. The same CPU YOLO manifest, weights and evaluator produced byte-identical golden reports. Recall 1.000, one selected reject (backpack-cyclist), Spearman 0.750, no entrants, exits or missed accepts. Four of six tied at 54 entered by manifest order.

Synthetic SQLite tests covered equal scores, a suppressed preferred photo, an existing swap, ambiguous annotations, mismatched studies and invalid ratings. The annotated fixture counted one correct pair, two false merges and one false split. In isolated headless Chrome, four synthetic thumbnails exercised required fields and local autosave. The browser test intercepted the generated download blob and passed its contents to the compare CLI. Both selections contained two picks with one replacement. Saving through an operating system download dialog was not tested.

No private library, independent human ratings, hosted CI or Docker run for this developer-only change. The cap indicator cannot establish unseen coverage. Keep the current selection defaults pending independent evidence.

### DATA-02 · Quick rating controls

Black and Flake8 passed in an isolated copy. Python pytest passed 184 tests in 18.56 s and tools/test-local passed 184 in 5.57 s. A synthetic Chrome session restored a prior rating and code, clicked stars, created and reused a numbered event, cleared a code, navigated to missing ratings, rated from zoom with the keyboard and verified the download payload. The active local study was regenerated with the same study identifier and ordered photo references. In-app browser reload and actual saved answers were not inspected.

### Phase 4C closeout · Three blind comparisons

Completed two 100-photo studies and one 40-photo review covering the union of two 30-photo selections from a third 100-candidate window. The windows had disjoint asset IDs and checksums. The first study was exploratory and the second and third held the compared rules fixed before ratings. Private photos, rating exports and local databases were kept outside Git. See [the results and limitations](MOMENT_SELECTION_RESEARCH.md) and [the ranking decision](decisions/README.md).

Rechecked cb5ebf9 with the closeout documentation in an isolated copy. Black and Flake8 passed. Python pytest passed 184 tests in 18.72 s and tools/test-local passed 184 in 5.46 s. The CPU golden gate passed with recall 1.000, one selected reject and Spearman 0.750. The closeout used saved study inputs and made no new live Immich requests. Docker was left to the hosted workflow.

## Phase 5A · Scheduler prototype

Starting revision 72ff13b. The configured Immich host refused the read-only SSH connection on the default port. The DSM version, Container Manager version, NAS CPU architecture, deployment path and scheduler-account permissions could not be verified. No task was installed and the tests made no live Immich requests.

The initial real Compose trial exposed that Compose 5.8.1 rejects `run --no-build`. The wrapper now checks the local service image and uses `run --pull never`. Shell syntax, Black and Flake8 passed. Three focused scheduler cases passed. The isolated development suite passed 187 tests in 20.27 s and tools/test-local passed 187 in 6.81 s.

A freshly built Linux ARM64 image passed the existing offline Docker smoke test. The real Compose scheduler smoke test passed with an internal HTTP stub and a temporary SQLite database. Preflight ran without starting the scorer. One scorer wrote three bucket scores and zero album mappings in dry-run. A second invocation skipped while the first held the lock. HTTP 503 propagated as exit 1 and a subsequent run succeeded. On macOS, the Compose test substituted a Python fcntl adapter for the flock command. A separate network-disabled Linux container verified contention and lock release with native util-linux flock 2.41.5 and a simulated Docker CLI. Native flock with real Compose is configured as a hosted CI check. The DSM task and its notifications remain untested.

## Phase 5B · Run monitoring

Verified abnormal-exit summaries for failed scorer invocations and the separate freshness check. Four focused scheduler cases passed. The isolated development copy passed Black and Flake8, Python pytest with 188 tests in 21.67 s, and tools/test-local with 188 tests in 7.61 s. Shell syntax and git diff checks passed.

Synthetic scheduler tests exercised empty and overdue live history, invalid timestamps and mode values, successful dry-runs, a failed scorer that returned exit 17, overlapping runs and successful live recovery. Only a successful live run refreshed the watchdog timestamp. The captured notifications excluded synthetic secret markers. A network-disabled Linux run used native flock and a simulated Docker CLI to confirm missing-run, failure and recovery output.

The real Compose smoke test passed against the phase 5A image on Linux ARM64, an internal Immich stub and a temporary SQLite database. The job succeeded in dry-run, a concurrent run skipped, a simulated HTTP 503 emitted a sanitized failure with exit 1, and retry succeeded. The watchdog still alerted because no live run had succeeded. The macOS host used the same fcntl lock adapter as phase 5A. DSM scheduling and actual email delivery remain pending. A freshness check running on the NAS cannot detect an outage of the NAS itself.

## Phase 5C · SQLite recovery

Five focused recovery cases passed. In an isolated locked development copy Black left 48 files unchanged, Flake8 passed, Python pytest passed 193 tests in 21.67 s and tools/test-local passed 193 in 8.16 s. Documentation links and git diff checks passed.

Temporary deployments verified committed WAL pages, SQLite integrity and checksum validation, retention of mapped album IDs and pending additions, an isolated restore, and replacement of a valid database after preserving its newer state. Digests for the compatible and outgoing images were represented by synthetic values. The test rejected lock contention, a different library label, an existing backup destination, a corrupt bundle and missing inputs. Replaying a restored pending album update against a synthetic server removed one obsolete managed member, preserved the manual addition and made no redundant write on the second pass.

The rehearsal verified local database rollback. No actual image downgrade, live Immich write, off-NAS transfer or DSM restore duration was exercised.

## Phase 5D · Release rehearsal

Local rehearsal from 72ff13b with phase 5 working-tree changes. uv lock resolved 58 locked packages. Black and Flake8 passed. Python pytest passed 194 tests in 23.62 s and tools/test-local passed 194 in 8.41 s. The focused scheduler and SQLite recovery checks passed 10 tests. Actionlint 1.7.7 passed for the release workflow.

Built and tested v0.1.0 ARM64 on a native Linux ARM64 Docker engine. The workflow's shared candidate command passed bundled CPU inference, offline stub synchronization, retry and HTTP 503 handling, and the Compose scheduler smoke. This Mac host used the existing fcntl adapter for flock during the Compose scheduler test. A rendered synthetic digest pin retained the database mount and removed the Compose build definition. A scheduler test rejected a tag in release mode.

The image archive was saved, its local tag removed and the archive reloaded. The same configuration ID sha256:61c992d597dabba87812c49f96c270409e511c430917809e974a8c55ef7dcebb was present after reload. The image was approximately 1.85 GB unpacked. This is a local image ID. No registry manifest digest was produced. No GitHub workflow dispatch, GHCR authentication or push, AMD64 candidate run, NAS promotion or NAS rollback was performed for this rehearsal. Confirm the bundled model's redistribution terms and the NAS architecture before the first publication.

### Hosted phase 5 closeout

The [initial release rehearsal](https://github.com/ruudverheijden/immich-highlights/actions/runs/51843627078) stopped before the image build. A scheduler test searched for the text `run` anywhere in the invocation log and matched the GitHub runner's temporary path. Reproduced locally with a path containing `runner` and corrected the test to check individual command arguments. All five focused scheduler tests then passed.

For revision e023c2e, [GitHub CI](https://github.com/ruudverheijden/immich-highlights/actions/runs/51843805109) passed the Python and Docker jobs. The [release rehearsal](https://github.com/ruudverheijden/immich-highlights/actions/runs/51843805208) passed the native AMD64 build, tests, archive export and image reload with identity verification. The artifact transfer and GHCR publish job were skipped. Registry publication and NAS scheduling, email delivery, upgrade and rollback remain deployment checks.
