# AGENTS.md

Guidance for coding agents and contributors working on this repository.

This is an Immich photo curation service. It searches Immich, analyzes local
previews, scores photo candidates, selects ranked highlights, and creates or
updates generated albums. The default user experience is Docker-first; local
Python commands are mainly for development and tuning.

## Working agreement

- Start with `git status -sb` and inspect relevant changes and tests. Preserve
  concurrent work. Keep infrastructure changes separate from scoring experiments.
- Use [the project guide](docs/README.md) to find requirements and evidence.
  Pick one observable outcome and its requirement ID. Reproduce bugs before
  fixing them where possible. Keep branches and commits focused. Review the
  full diff and stage only intended paths when preparing a commit.
- Use `$immich-highlights-qa` for regression work,
  `$immich-highlights-scoring` for ranking experiments and
  `$immich-highlights-release` for release preparation.
- Use synthetic responses and temporary SQLite databases. See
  [privacy](docs/PRIVACY.md) before live integration work. Dry-run still
  requests private data and refreshes cached analysis. Preserve confirmed
  mappings and pending sync state in dry-run.

## Definition of done

1. Link the change to a requirement or reported behavior. Add regression
   coverage for fixes and tests at the lowest meaningful level for new behavior.
2. Run the checks below. Compare failures with the same starting snapshot.
   Report unresolved failures explicitly. Keep failed gates visible.
3. Update requirements and user or operator docs for changed behavior.
   Record consequential design choices in docs/decisions.
4. Record durable verification in docs/VERIFICATION.md only after execution.
   Separate automated, simulated and live evidence. Include skipped checks.
5. Hand off the diff summary, test results and residual risk. Release readiness
   also requires the checks in docs/OPERATIONS.md.

## Entry Points

- App entrypoint: `src/app.py`
- Docker runs `python app.py` from `/app/src`
- Do not reintroduce `src/scorer.py`
- Scoring logic belongs in `src/scoring_engine.py`
- Orchestration belongs in `src/pipeline.py`
- CLI parsing belongs in `src/app.py`

## Architecture Boundaries

Keep the pipeline modular:

1. Asset discovery
2. Filtering
3. Technical analysis
4. Semantic analysis
5. Scoring
6. Event detection (per album)
7. Duplicate detection
8. Selection (optional bounded event diversity)
9. Album generation

Rules:

- Analysis stages produce facts.
- Scoring turns facts into explainable score components.
- Selection chooses assets for albums.
- Album generation only syncs selected asset IDs to Immich.
- Move reusable behavior out of coordinators and into stage modules.

Current modules:

- `src/pipeline.py`: pipeline spine
- `src/asset_processing.py`: run-local reads and preview reuse
- `src/review_data.py`: development review queries and summaries
- `src/curation.py`: per-album candidate selection
- `src/album_generator.py`: final Immich album sync
- `src/asset_discovery.py`: Immich metadata synchronization
- `src/filtering.py`: candidate exclusion decisions and reasons
- `src/technical_analysis.py`: objective image facts
- `src/semantic_analysis.py`: user, location, face, and content facts
- `src/event_detection.py`: capture-time grouping for review and selection
- `src/duplicate_detection.py`: post-scoring visual duplicate groups
- `src/selection.py`: diversity and final album asset selection

## Database Rules

Keep `processed_assets` for the legacy cache/review export until migration is
complete.

Stage tables:

- `assets`: Immich metadata
- `asset_filter_results`: per-album filtering decisions
- `technical_analysis`: blur, brightness, contrast, pHash, portrait quality
- `semantic_analysis`: ratings, faces, location, favorites, edits, content labels
- `album_semantic_analysis`: labels, matches and penalty per bucket and asset
- `asset_scores`: score outputs only
- `selection_swaps`: per-bucket replacements relative to score-only selection
- `event_memberships`: bucket-local groups and local picks before sync
- `duplicate_groups`, `duplicate_group_members`: post-scoring duplicate groups

Do not put scoring inputs in `asset_scores`. Inputs belong in
`technical_analysis` or `semantic_analysis`. `asset_scores` should contain only
score outputs such as `score`, `raw_score`, and `components_json`.

No migrations exist yet; local database resets are acceptable during
development.

## Processing Rules

Normal runs should reuse cached analysis for unchanged assets.

`--force-rescore` must:

- bypass cached scores for current candidates
- re-download and re-analyze previews
- preserve album mappings so existing generated albums are updated

## Immich API Rules

- `IMMICH_API_URL` is configured without `/api`
- `ImmichClient` appends `/api`
- Search payloads must restrict to:
  - `type = "IMAGE"`
  - `visibility = "timeline"`
  - `withDeleted = False`
- Do not add later video filtering unless the API filter is no longer sufficient.
- Content filters use Immich smart search and must respect album date windows.

## Config Rules

Docker includes:

- `/app/albums.toml`
- `/app/content_filters.toml`
- `/app/scoring.toml`

Rules:

- Boolean env vars must be exactly `true` or `false`.
- Scoring config lives in `scoring.toml`, not the database.
- Rerunning the service should apply scoring config changes.
- Keep `scoring.toml.example` comments human-readable and explanatory.

## Content Filters

Content filters are semantic labels first and scoring penalties second.

If a time window has too few photos, widen the search context, but only apply
matches that are also original album candidates.

If multiple filters match one photo:

- keep all labels for review
- apply only the penalty from the best-ranked matching filter
- cap by `content_filter_min_penalty`

## Scoring Rules

Keep `src/scoring_engine.py` limited to scoring. It must not perform image
analysis, API calls, database writes, album selection, or deduplication.

Scoring helpers should stay small, explainable, and individually testable.

Score details may remain in `processed_assets` for legacy cache/review flow. Do
not duplicate raw EXIF in score details.

## Deduplication Rules

Deduplication is post-scoring selection, not scoring.

Use pHash from `technical_analysis`. Keep the highest-scoring representative
from visually similar groups.

Timestamp duplicate detection may confirm bursts, but must never group on
timestamp alone. It also requires photos to be within the configured seconds
window and pHash threshold.

## Review Export

`src/export_review.py` is a development/tuning tool only. Keep it out of normal
service flow.

## README Style

Keep README end-user first:

1. Docker quick start
2. What the service creates
3. Permissions and basic config
4. Advanced config overrides
5. Developer/local usage
6. Architecture notes

## Testing

Follow [the test guide](docs/TESTING.md). Use `./tools/test-local` for an
isolated check of the working files. Before finishing code changes, run
the following in a clean development environment without personal settings
or on an isolated copy with the same virtual environment:

```bash
.venv/bin/black .
.venv/bin/flake8 .
.venv/bin/python -m pytest
```

Use `.venv/bin/python -m pytest`, not `.venv/bin/pytest`.

Add or update tests for behavior changes, especially CLI flags, Immich API
payloads, database writes, scoring helpers, and pipeline boundaries.
