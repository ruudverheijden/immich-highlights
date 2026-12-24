# Immich Highlights • Phase 0 technical audit

24 December 2026 · Local branch `feature/migrate-to-uv` · [Measurements and reproduction](VERIFICATION.md) · [Golden rankings](golden-baseline.csv)

**Hold the current Docker release.** First make the target server and runtime predictable, then protect album state. The local scoring experiment improves ranking on the fixture set but still exceeds the rejection budget. Preserve it separately from infrastructure fixes.

This review covers the repository, local experiments, simulated Immich responses and an isolated Docker build. No personal library, live server, production database or remote CI run was inspected. “Observed” means a local experiment demonstrated the behavior. “Code” means the conclusion follows from source inspection. “Conditional” identifies an assumption that still needs validation.

## What exists today

Four commits after local main introduce uv and its lockfile, update the build and documentation, and adjust lint and tests. Earlier commits added timestamp-assisted duplicate detection (`67d8cca`), Immich duplicate groups (`ee74019`), person detection (`123fa1b`) and human preferences (`3710dd5`, `f2abea4`). These are useful boundaries for regressions. Commit messages establish history, but do not establish which behavior was deployed.

| Stage | Current contract and consequence |
| --- | --- |
| Startup | [app.py](../src/app.py) parses one flag and runs once. [pipeline.py](../src/pipeline.py) opens SQLite, builds the client, probes permissions and loads configuration. Even failed critical probes are advisory. |
| Discovery | [album_rules.py](../src/album_rules.py) builds rolling UTC windows. [asset_discovery.py](../src/asset_discovery.py) delegates pagination. The example uses 100 candidates for each of 7, 30 and 365 days and selects up to 15. A year with more than 100 photos is sampled only from the first results. |
| Filtering | [immich_client.py](../src/immich_client.py) appends /api and restricts metadata and smart searches to timeline images with deleted items excluded. [filtering.py](../src/filtering.py) records acceptance per bucket for assets with IDs. Missing IDs are skipped. |
| Analysis | [curation.py](../src/curation.py) fetches metadata per candidate. On cache misses it downloads a preview, obtains faces and runs semantic and technical analysis. [asset_analysis.py](../src/asset_analysis.py) still contains older combined helpers. Image dimensions used for scoring describe the preview. |
| Semantics | [semantic_analysis.py](../src/semantic_analysis.py) widens sparse smart-search contexts while intersecting matches with candidate IDs. All labels survive. Only the best rank supplies the capped penalty. YOLO failure can look like an image without people. |
| Scoring | [scoring_engine.py](../src/scoring_engine.py) computes explainable components from facts. Valid cached inputs can be rescored with new weights. Preserve this separation. |
| Deduplication | [duplicate_detection.py](../src/duplicate_detection.py) favors high scores, compares pHashes and requires visual similarity for timestamp bursts. Immich groups supplement local detection. Groups are persisted per bucket. |
| Selection | [selection.py](../src/selection.py) sorts descending and truncates. Input order resolves ties. Event detection and diversity are future features. |
| Delivery | [album_generator.py](../src/album_generator.py) also invokes curation. [album_manager.py](../src/album_manager.py) diffs against local mappings. Empty selections skip synchronization, leaving existing members in place. |
| Review | [export_review.py](../src/export_review.py) is a standalone development tool with database queries, preview handling and HTML rendering. Keep it outside normal runs. |

## P0 • Resolve before deployment

| ID and evidence | Impact | Acceptance test for the repair |
| --- | --- | --- |
| 01 · Observed · [Compose](../docker-compose.yml) hardcodes the server despite README instructions to edit .env. | A supplied API key can be sent to a different host, even during read-only discovery. No such request was made in this audit. | Require an explicit URL. Render Compose with a dummy value and prove it reaches the client unchanged. Fail before any request if absent. |
| 02 · Observed · [Dockerfile](../Dockerfile) installs into /app/.venv and calls system Python. | The documented container entrypoint cannot import its dependencies. The tracked model also has no COPY step. | Start the default command against a local stub, test --help and force-rescore, import OpenCV and run one offline inference from the intended model. |
| 03 · Observed · [ensure_album](../src/album_manager.py) commits desired IDs after simulated changes to an existing album. | A later real run can skip required writes. The top-level result also loses the dry-run flag. New simulated albums lack an ID and follow a different path. | With A mapped, simulate B, retain A, then actually sync B once against a fake client. Repeat B with zero writes. For previously affected installations compare server state before trusting the mapping again. Preserve album IDs. |
| 04 · Code and simulated timeout · [pipeline](../src/pipeline.py) catches request failures during generation and returns None. The CLI ignores the result. Compose restarts a one-shot command. | A failed run can appear successful, skip subsequent rules and restart without the scheduled delay. The interval variable is unused. | Use a one-shot job with external scheduling unless a resident scheduler is required. Verify one pass, exit 0 on success and nonzero on request failure. Prevent concurrent runs sharing a database and preview paths. |

## P1 • Correctness and repeatability

| ID | Evidence and consequence | Next check or change |
| --- | --- | --- |
| 05 · Cache | Observed stale favorite and rating after metadata changed with identical bytes. [recalculate_cached_score](../src/curation.py) reads old semantic inputs. Incomplete inputs can fall back to the old score despite the README promising reanalysis. | Refresh metadata-only facts without downloading a preview. Version pixel and model facts separately. Test changes to ratings, edits, faces, model availability, weights and missing inputs. Keep force-rescore independent of album identity. |
| 06 · Album state | Code. Removes precede additions. A failure between calls leaves remote state uncertain. Successful HTTP responses are trusted without checking individual results. External changes are invisible to the local diff. | Simulate partial success, deletion, manual additions and retry. Define ownership of manually added photos and the empty selection policy before removing anything. Record only confirmed changes. |
| 07 · Pagination | Conditional. Both iterators shrink the last page. With offset computed from page number and size, a 4+2 request repeats items. Default metadata windows fit one page. | Hold size constant and truncate locally. Verify against the deployed Immich version, including nonmultiples over 1,000 and smart-search ranking. |
| 08 · Quality gate | Observed. The committed evaluator disables person detection. Local edits enable YOLO, raise confidence and change three helpers at once. Positional configuration callers can silently bind to person_present. | Keep an isolated scoring test with fixed facts and a separate pinned inference benchmark. Preserve positional compatibility or use explicit keywords. Decide the intended bonus behavior with and without people. Keep current thresholds during investigation. |
| 09 · CI | Code. [CI](../.github/workflows/ci.yml) syncs uv but installs and invokes global pytest and flake8. It excludes tools from lint and lacks format, build and startup checks. Pre-commit uses different tool versions. | Install from the locked environment and use its interpreter throughout. Run the same checks locally and in CI. Include a network-isolated container smoke test. |
| 10 · Configuration | Observed. Docker example and Python defaults differ for pHash distance (10 vs 6), burst seconds (5 vs 2) and burst distance (14 vs 10). Code accepts duplicate enabled buckets and normalizes boolean case and whitespace despite strict project instructions. | Test parity or document intentional differences. Reject conflicting buckets before writes. Align parser, tests and documented boolean contract. |
| 11 · Data scope | Code. [db.py](../src/db.py) keys technical and semantic records by asset. Scores support buckets but upsert_processed_asset writes global scores. Labels and penalties can differ by window. | Run overlapping rules in both orders. Verify each review explains its own ranking. Keep shared image facts separate from bucket-specific matches and outputs. Preserve processed_assets until review migration is verified. |

## Operations, privacy and maintainability

- **Storage.** SQLite also stores EXIF, face facts, labels, score details and album IDs. Filtering commits a batch, analysis commits per photo, duplicate groups are replaced per rule and mappings commit separately. There is no single remote and local transaction. The schema reserves sync_log. Back up mappings before resets and test recovery against a disposable copy.
- **Exposure.** INFO logs include filenames, asset URLs, face counts and labels. Non-JSON errors include up to 200 response characters. Prefer counts and categories by default. Keep reviews, logs, database backups and previews private. Temporary files are cleaned in a finally block, but crashes and concurrent runs need explicit handling.
- **Repository.** Both root and fixture .DS_Store files are tracked. There is no .dockerignore. Limit future build contexts to required files. The audit used a separate minimal context. Confirm provenance and redistribution terms for fixtures and weights before publishing images or test data. No license clearance was performed.
- **Scaling.** Metadata is requested even on cache hits. Overlapping rules repeat lookups and duplicate-group requests. The detector constructs YOLO for every preview despite its load-once docstring. Reuse a model per run and measure memory and output parity. Profile pairwise pHash and burst comparisons before increasing candidate limits.
- **Boundaries.** Move rule orchestration toward pipeline.py, preserve pure scoring and keep album synchronization focused on IDs. Split the review exporter only after output tests protect it. Introduce event coverage after measuring candidate-window coverage. A diverse selector cannot recover unseen photos.

## Suggested first pull requests

1. Configure the correct server, fix interpreter and model paths, test a full offline container pass and establish one-shot scheduling and exit status.
2. Protect existing mappings in dry-run and add reconciliation tests for interrupted writes. Test real writes only with an explicitly designated disposable album.
3. Refresh mutable metadata and separate rule-specific state. Benchmark cold, warm and forced runs on the same fixtures.
4. Align CI with uv and separate scoring changes from the detector experiment. Re-evaluate the [baseline](VERIFICATION.md) before changing weights.

Phase 1 can link these IDs to requirements and verification records. Keep product choices about empty albums, manual additions and selection diversity explicit.
