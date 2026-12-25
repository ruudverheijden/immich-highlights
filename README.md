# Immich Photo Highlight Scoring Service (MVP)

This service creates rolling highlight albums in Immich. It searches your Immich
library for recent photos, scores the candidates, and creates or updates albums
such as `Highlights: Last Week`, `Highlights: Last Month`, and
`Highlights: Last Year`.

The default setup is meant to run as a Docker container. You only need an Immich
URL, an API key, and a small persistent database folder.

## Quick Start With Docker

> **Upgrading from an older version** — Back up the database before the
> first run. If a previous simulation changed the local membership records,
> follow the [recovery guide](docs/OPERATIONS.md) before enabling writes.

1. Copy the example environment file:

```bash
cp .env.example .env
```

2. Edit `.env` and set at least:

```env
IMMICH_API_URL=http://your-immich-host:2283
IMMICH_API_KEY=your_immich_api_key_here
SCORER_DRY_RUN=true
```

Use the same Immich base URL you open in your browser. Do not add `/api`; the
service adds that internally.

3. Build the CPU image and run one simulation. This command keeps the test
database inside the disposable container. It reads your Immich library and
prints results to the terminal.

```bash
docker compose build photo-scorer
docker compose run --rm -e SCORER_DRY_RUN=true -e SCORER_DB_PATH=/tmp/trial.db photo-scorer
```

4. Review the selected photos and confirm the server URL. When ready to
create or update albums, set `SCORER_DRY_RUN=false` in `.env` and run once
with the persistent database.

```bash
docker compose run --rm photo-scorer
```

5. For regular updates, schedule that last command from the project directory
with your NAS task scheduler or cron. Prevent overlapping runs. A completed
pass exits with 0, including an empty selection. Failed generation returns
a nonzero status. See [scheduling and upgrades](docs/OPERATIONS.md).

## What It Creates

By default the service creates these generated albums:

- `Highlights: Last Week` for photos taken in the last 7 days
- `Highlights: Last Month` for photos taken in the last 30 days
- `Highlights: Last Year` for photos taken in the last 365 days

Each run asks Immich for image assets in the configured date ranges, excludes
non-timeline and deleted assets, scores the candidates, stores score details in
SQLite, and syncs each generated album to the current top results.

The generated album mapping is stored locally, so reruns update the same Immich
albums instead of creating new albums every time. The service reads each
mapped album before updating it. It adds missing selections, verifies the
result, then removes obsolete generated members. Other members stay in place,
even if temporarily selected. An empty selection leaves the album untouched.
Removing a photo from a generated album does not delete it from your library.

Dry-runs report planned changes and refresh the local analysis cache. They
leave album membership and mapping records unchanged. Use the existing
database for a realistic preview of updates to mapped albums.

```bash
docker compose run --rm -e SCORER_DRY_RUN=true photo-scorer
```

## API Key Permissions

Create a dedicated Immich API key for this service. The key needs these
permissions for the default Docker setup:

- `asset.read` to list metadata and download image previews
- `asset.statistics` to count photos for content-filter search windows
- `asset.view` to read asset metadata
- `album.create` to create generated highlight albums
- `album.read` to read existing generated albums
- `album.update` to update album metadata
- `albumAsset.create` to add assets to generated albums
- `albumAsset.delete` to remove assets from generated albums on reruns
- `duplicate.read` to use Immich's built-in duplicate groups as a scoring-time
  duplicate signal
- `face.read` to use Immich's own face detections for face-based scoring

Optional permissions that are currently not required for the default flow:

- `album.statistics`
- `archive.read`
- `memory.read`
- `person.read`
- `person.statistics`
- `tag.create`, `tag.read`, `tag.update`
- `user.read`
- `asset.update`

The service performs a lightweight permission check at startup and logs failed
checks. If you only want to test without writes, keep `SCORER_DRY_RUN=true`.

## Basic Configuration

Most users only need `.env`.

- `IMMICH_API_URL`
  The Immich base URL as opened in your browser, without `/api`. Example:
  `http://10.1.2.3:2283`.

- `IMMICH_API_KEY`
  A dedicated Immich API key. Keep this secret and do not commit `.env`.

- `SCORER_DRY_RUN`
  Controls whether the service writes albums to Immich. Use `true` while
  testing; set to `false` when you want real albums to be created. Must be
  exactly `true` or `false`. Default: `true`.

- `SCORER_DB_PATH`
  Path to the SQLite database. In Docker this should usually stay
  `/app/db/scorer.db`, with `./db` mounted as a volume. Default:
  `./db/scorer.db`.

- `SCORER_LOG_LEVEL`
  Python logging level, such as `INFO`, `DEBUG`, `WARNING`, or `ERROR`.
  Default: `INFO`.

- `SCORER_MAX_ASSETS`
  Default candidate limit for rules that omit `max_candidates`. The bundled
  rules explicitly set 100. Override those values in your mounted albums.toml.
  The environment default must be between 1 and 1000.

## Persistent Data

Compose persists SQLite state. Logs go to the console and previews stay in the container.

```yaml
volumes:
  - ./db:/app/db
```

The important one is `./db`. It contains the SQLite database with processed
asset checksums, scores, detailed scoring inputs, and generated album mappings.
Keep this folder if you want reruns to update existing generated albums and
avoid reprocessing unchanged photos.

## Incremental Scanning

The service is incremental for the expensive image-analysis work. Every run
still asks Immich for the current album candidates and fetches metadata for each
candidate, because it needs to know which photos are in the configured time
windows and whether their checksums changed.

Each candidate also gets a face lookup. When the checksum and normalized
face boxes match, the service reuses preview analysis, including person
detections. It refreshes ratings, favorites, edits, exposure, location and
content matches and applies current scoring weights. These changes do not
require downloading a new preview.

A missing checksum, changed face data or incomplete cached inputs can cause
a new download. After replacing detector weights, force a rescan to refresh
detections. A change to the edited flag alone updates the scoring bonus.

To force a full rescan of the current candidates, run the scorer with
`--force-rescore`. This ignores cached asset scores and re-downloads/re-analyzes
the previews for photos that are currently in the configured album windows. It
keeps the local generated album mappings, so existing Immich highlight albums
are updated instead of forgotten.

With Docker Compose, check your write mode and database first. For a simulation
use the disposable database override from the quick start.

```bash
docker compose run --rm photo-scorer python app.py --force-rescore
```

For local development:

```bash
python src/app.py --force-rescore
```

A forced pass downloads and measures each distinct candidate once, even
when several albums include it. Each rule still calculates its own score.

## Advanced Configuration Files

The Docker image includes default config files inside the container:

- `/app/albums.toml`
- `/app/content_filters.toml`
- `/app/scoring.toml`

You can run the service without creating any of these files yourself. To
override one, copy the matching example file and mount it into the container.

```bash
cp albums.toml.example albums.toml
cp content_filters.toml.example content_filters.toml
cp scoring.toml.example scoring.toml
```

Then uncomment the matching mount in `docker-compose.yml`:

```yaml
volumes:
  - ./albums.toml:/app/albums.toml:ro
  - ./content_filters.toml:/app/content_filters.toml:ro
  - ./scoring.toml:/app/scoring.toml:ro
```

You can override the paths with environment variables:

- `SCORER_ALBUM_CONFIG_PATH`
  Path to the TOML file that defines generated time-based albums. If the file is
  missing, the built-in default albums are used. Docker default:
  `/app/albums.toml`.

- `SCORER_CONTENT_FILTER_CONFIG_PATH`
  Path to the TOML file that defines optional smart-search content filters. If
  the file is missing, the built-in default filters are used. Docker default:
  `/app/content_filters.toml`.

- `SCORER_SCORING_CONFIG_PATH`
  Path to the TOML file that defines scoring weights and thresholds. If the file
  is missing, the built-in defaults are used. Docker default:
  `/app/scoring.toml`.

Other advanced environment variables:

- `SCORER_TEMP_DIR`
  Directory for temporary preview images downloaded from Immich while scoring.
  Files are removed after each asset is processed. Compose uses container-local storage. Must not be empty. Default: `/tmp/scorer`.

- `SCORER_BUCKET`
  Legacy label from the original single-album flow. The current generated album
  flow uses each album's `bucket` from `albums.toml`. Must not be empty.
  Default: `MVP`.

## Custom Albums

Generated albums are configured in `albums.toml`. This is the main file most
users customize:

```toml
[[albums]]
name = "Highlights: Last Week"
bucket = "last-week"
window_days = 7
limit = 15
max_candidates = 100
enabled = true
```

Each `[[albums]]` entry creates one rolling time-window album:

- `name`: the Immich album name
- `bucket`: stable internal id used to update the same generated album later
- `window_days`: how far back Immich should search by taken date
- `limit`: maximum number of top-scoring photos to put in the album
- `max_candidates`: maximum number of Immich search results to score for this
  album
- `enabled`: set to `false` to keep the config entry but skip the album

## Content Filters

Content filters are configured in `content_filters.toml`. Most users can keep
the default file unchanged.

Each `[[content_filters]]` entry runs an Immich smart search to find content
that should be penalized, such as screenshots, receipts, documents, or photos of
screens. Assets found by those searches get labels in `score_details_json` and
receive the configured score penalty.

- `label`: label stored in scoring details, such as `screenshot`
- `query`: Immich smart-search query to run
- `penalty`: score adjustment for matching assets, usually negative
- `max_results`: maximum ranked smart-search results to fetch per filter run.
  Immich does not expose a similarity score here, so lower values keep labels
  limited to the strongest results.
- `min_search_pool`: minimum number of photos Immich should be able to compare
  before the filter is trusted. If the album window is smaller than this, the
  service automatically widens the search context and then only applies matches
  that are also in the original album candidates.
- `enabled`: set to `false` to keep the config entry but skip the filter

To disable content filters entirely, create `content_filters.toml` with this
top-level setting:

```toml
content_filters = []
```

Content filters are intentionally more careful than a direct Immich smart
search. Immich returns ranked matches, but it does not expose an absolute
confidence score. If a filter searches a small album window, Immich can still
return the "best" results even when none are truly good matches.

To reduce false positives, the service uses this flow:

1. Build the normal album candidate list from the album's `window_days`.
2. For each content filter, start smart search with the same date window.
3. If that window has fewer than `min_search_pool` photos, automatically widen
   the search context until there are enough photos to compare.
4. Run Immich smart search in that wider context.
5. Apply the penalty only to smart-search results that also appear in the
   original album candidates.

A photo may match multiple content filters. All labels are stored for review,
but the score uses only the penalty from the filter where Immich ranked that
photo highest. This avoids stacking several penalties for one similar-looking
photo.

Smart-search queries are semantic, not strict keyword filters. A query with
multiple words is treated as one natural-language phrase. It is not an `AND`
search where every word must be present, and it is not a plain `OR` search
where any single word is enough. Immich ranks photos by how similar they are to
the whole query.

For predictable filters, keep queries short and specific. Prefer separate
filters when you want separate concepts:

```toml
[[content_filters]]
label = "computer-screen"
query = "computer screen"
penalty = -20
max_results = 15
min_search_pool = 500
enabled = true

[[content_filters]]
label = "phone-screen"
query = "phone screen"
penalty = -20
max_results = 15
min_search_pool = 500
enabled = true
```

Use `max_results` as the strictness knob. A high value fetches deeper ranked
results and can label weak matches; a low value only labels the strongest
matches. Use `min_search_pool` as the reliability knob. Start with
`max_results = 10` to `25` and `min_search_pool = 500`, export the review HTML,
and tune from there.

## Scoring Config

Whole-photo sharpness is measured on a grayscale copy up to 640 pixels on
the longest side. The first run after upgrading reanalyzes older cached
candidates once to collect the new measurements. Allow time for downloads.
Album IDs are preserved. Later weight changes reuse the refreshed cache.

Two optional penalties reduce the ranking of images with very few effective
gray levels or unusually dense edges. Both skip photos with a detected
person or face. If minimalist photos or detailed landscapes rank too low,
set `low_entropy_penalty` or `high_edge_density_penalty` to 0 under
`[technical_quality]`. See [the comparison](docs/SCORING.md).

Local defaults now match the Docker example for duplicate detection. Without
an override, pHash distance changes from 6 to 10, burst duration from 2 to 5
seconds and burst distance from 10 to 14. Set the previous values explicitly
to keep the earlier local behavior. Docker defaults are unchanged.

Scoring weights and thresholds are configured in `scoring.toml`. Start with
`scoring.toml.example`, run the service, inspect the review export, and adjust
values until the ranking matches your own taste.

The scoring config is intentionally not stored in the database. Cached photos
store normalized scoring inputs, so rerunning the service can recalculate scores
with the latest config without downloading every unchanged image again.

The file has five sections.

- `[weights]`: general bonuses such as favorites, ratings, faces, location, and
  portrait-like photos
- `[technical_quality]`: blur, resolution, ISO, exposure, contrast, and
  brightness thresholds
- `[content_filters]`: the minimum content-filter penalty cap
- `[duplicate_detection]`: whether duplicate suppression is enabled, whether to
  use Immich's built-in duplicate groups as a read-only signal, and how visually
  close two photos must be before one is held back from the album. Timestamp-based
  duplicate detection is also configured here, but timestamp proximity is only
  used together with pHash similarity to avoid false positives.
- `[selection]` controls optional event diversity after duplicate removal.

Example:

```toml
[weights]
base_score = 50
favorite_bonus = 20
rating_step = 15

[technical_quality]
blur_low_threshold = 50
blur_low_penalty = -20
blur_high_threshold = 200
blur_high_bonus = 10

[content_filters]
content_filter_min_penalty = -50

[duplicate_detection]
duplicate_detection_enabled = true
immich_duplicate_detection_enabled = true
duplicate_phash_distance_threshold = 10
timestamp_duplicate_detection_enabled = true
timestamp_duplicate_window_seconds = 5
timestamp_duplicate_phash_threshold = 14
```

Numeric fields must be numbers, and duplicate toggles must be TOML booleans
(`true` or `false`). Unknown field names fail fast at startup so typos do not
silently change behavior.

## Review Export

The review export is a development/tuning tool. It writes `review/index.html`
from the local SQLite database so you can compare calculated scores with your
own judgement.

Run it locally:

```bash
python src/export_review.py
```

For a specific rule, run `python src/export_review.py --bucket last-week`.
Use the bucket from your album configuration. This ranks scored candidates
before applying `--limit` and shows that rule's labels and penalties. The
default report shows the latest score per photo with per-album status rows.
Run curation once after upgrading to populate the new tables. Dry-run works
for scores and leaves confirmed membership unchanged.

### Optional event diversity

By default, the highest scoring photos after duplicate removal fill the album.
To give more events a place, edit the existing section in your mounted
`scoring.toml`, or add it if missing.

```toml
[selection]
event_diversity_enabled = true
event_min_score = 50
event_max_score_drop = 5
```

Try a dry-run first. A new event can replace an extra photo from a repeated
event. Its photo must score at least 50 and be within five points of the
photo it replaces. The best photo of each represented event stays. Photos
without a usable time keep their original selection status. Set the drop to
zero for ties only. Set the switch to false to restore score-only selection
on the next pass. Both numeric settings accept integers from 0 to 100.

When replacements occur, the bucket report marks the affected photos.
The Event diversity card shows the original event count, the largest
original group in the selection and how many score points the swaps cost.
Compare these with the Event coverage card. A live run can change membership.

### Event coverage

After a normal run or dry-run, open the report for one bucket. The Event
coverage card compares estimated events among scored candidates with events
represented by local picks. It also shows the largest number of picks from
one event. A photo without a usable capture time is counted separately.
Local picks show the selection before sync. Album membership shows the last
confirmed state. The summary covers the whole bucket even with `--limit`.

Event numbers are temporary within each album. A gap over 90 minutes or a
span over six hours starts a new event. Event estimates affect selection only when diversity
is enabled. Individual scores stay unchanged. Candidate limits can hide parts of a time window.

Labels you enter in the report are stored only in your browser's local storage.
The export downloads thumbnails to `review/thumbnails/` using `IMMICH_API_KEY`,
so the report does not depend on browser authentication or remote thumbnail
URLs. Use `--no-download-thumbnails` if you prefer direct Immich thumbnail URLs.

### Blind preference check

Compare score-only and diverse picks using a completed bucket and its local
thumbnails. The [blind review guide](docs/PREFERENCE_VALIDATION.md) shows how
to rate photos in random order, mark real events and identify missed favorites.
This developer tool runs offline and leaves your albums unchanged.

## Local Development

See the [project guide](docs/README.md) for requirements, architecture,
agent workflows and release checks. After installing the dev dependencies,
run `./tools/test-local` for isolated checks or `./tools/test-local --golden`
for the ranking report. [Verification](docs/VERIFICATION.md) records known failures.

Docker is the recommended way to run the service as an end user. For local
development, use `uv` to manage the Python environment and dependencies:

```bash
python -m pip install uv==0.12.0
uv sync --locked --extra dev
```

Copy and configure `.env`:

```bash
cp .env.example .env
```

Optional local overrides:

```bash
cp albums.toml.example albums.toml
cp content_filters.toml.example content_filters.toml
cp scoring.toml.example scoring.toml
```

Run once:

```bash
uv run --locked --extra dev python src/app.py
```

Run checks:

```bash
./tools/test-local
./tools/test-docker
```

Run the golden-image scoring benchmark:

```bash
./tools/test-local --golden
```

For a repeatable comparison of weights on the same recorded inputs, use
`./tools/test-local --golden --replay tests/golden_images/facts.json`.

The benchmark uses checked-in fixture images with human scores in
`tests/golden_images/manifest.toml`. Add more `[[image]]` entries and
matching files under `tests/golden_images/images/` to tune scoring
against known examples. The pytest suite also runs this benchmark as a quality
gate. See [testing](docs/TESTING.md) to refresh the snapshot after fixture changes.

## Developer Notes

### Pipeline Architecture

The application is being structured as a modular photo curation pipeline. The
current implementation has an explicit pipeline spine in `src/pipeline.py`:

1. Create shared context: SQLite connection, Immich client, album manager
2. Verify API permissions
3. Load album, content-filter, and scoring configuration
4. Run curation stages that select asset IDs for each album
5. Sync the selected asset IDs to Immich albums

The current implementation separates the main album flow into stage modules:

- `src/asset_discovery.py`: rule-scoped Immich candidate discovery helpers
- `src/filtering.py`: per-album candidate filtering decisions stored in SQLite
- `src/curation.py`: coordinates discovery, filtering, analysis, scoring, and
  selection for one album rule
- `src/technical_analysis.py`: objective image facts such as blur, brightness,
  contrast, perceptual hash, and portrait quality
- `src/semantic_analysis.py`: Immich/user facts, face metadata, location,
  content-filter labels, and content-filter matching
- `src/event_detection.py`: group scored candidates by capture time for review
- `src/duplicate_detection.py`: pHash near-duplicate grouping after scoring
- `src/selection.py`: album asset selection from scored candidates
- `src/album_generator.py`: final Immich album create/update sync

`src/album_generator.py` now consumes already-selected asset IDs and keeps album
creation/update behavior isolated from analysis and scoring. `src/curation.py`
still coordinates several earlier stages for each album rule; future refactors
should keep moving reusable stage work out of that coordinator while preserving
behavior.

The target architecture is to split those internals into independent stages:

- asset discovery
- filtering
- technical analysis
- semantic analysis
- scoring
- event detection
- duplicate detection
- selection with optional event diversity
- album generation

The guiding rule for future contributors: analysis stages should produce facts,
scoring should turn facts into explainable score components, and selection
should decide which scored assets make the best album. Avoid adding new image
analysis or selection behavior directly to the CLI entrypoint.

Each expensive or reusable stage should store structured outputs in SQLite so
later stages can consume previous results without reprocessing images.

The database now has separate stage-oriented tables alongside the legacy
`processed_assets` cache used by the current review/export flow:

- `assets`: Immich-sourced metadata from asset discovery
- `event_memberships`: estimated groups and local picks per album
- `asset_filter_results`: per-album filtering decisions and reasons
- `technical_analysis`: objective image facts such as blur, brightness,
  contrast, perceptual hash, and portrait quality
- `semantic_analysis`: user/semantic facts such as rating, faces, location,
  favorites, edited status, and content-filter labels
- `album_semantic_analysis`: matches, labels and penalties per album and photo
- `asset_scores`: explainable score outputs and components per album and photo
- `duplicate_groups` and `duplicate_group_members`: pHash near-duplicate groups
  found after scoring and before final album selection

Future functionality ideas:

- Fine tune scoring
- Deduplicate based on location and time
- Test the service running in Docker on Synology
- Test larger photo libraries
- Add a maintenance command to clear the local database and start fresh
