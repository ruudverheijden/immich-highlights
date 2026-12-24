"""Share run-local reads and reuse pixel facts across album windows."""

from functools import cached_property, cache
import logging
from tempfile import TemporaryDirectory
from pathlib import Path

from PIL import Image, UnidentifiedImageError

try:
    from .asset_discovery import get_asset_id, get_asset_checksum, get_asset_taken_at
    from .db import get_processed_asset, get_scoring_inputs, upsert_processed_asset
    from .scoring_engine import DEFAULT_SCORING_CONFIG, calculate_score_details
    from .semantic_analysis import (
        analyze_semantic_metadata,
        content_filter_state,
        faces_match,
        metadata_facts,
        get_asset_exif_for_storage,
    )
    from .technical_analysis import analyze_technical_image, checksum_file
except ImportError:
    from asset_discovery import get_asset_id, get_asset_checksum, get_asset_taken_at
    from db import get_processed_asset, get_scoring_inputs, upsert_processed_asset
    from scoring_engine import DEFAULT_SCORING_CONFIG, calculate_score_details
    from semantic_analysis import (
        analyze_semantic_metadata,
        content_filter_state,
        faces_match,
        metadata_facts,
        get_asset_exif_for_storage,
    )
    from technical_analysis import analyze_technical_image, checksum_file

logger = logging.getLogger(__name__)


class AnalysisSession:
    """One pass over a library. Album state and write operations are never cached."""

    def __init__(self, client):
        self.client = client
        self.facts = {}
        self.measurements = {}
        # Cache on the instance so the next run sees new metadata and counts.
        self.count_assets = cache(lambda **window: client.count_assets(**window))

    def iter_smart_search_assets(self, **query):
        return self.client.iter_smart_search_assets(**query)

    @cached_property
    def duplicates(self):
        try:
            return self.client.list_duplicates()
        except Exception as exc:
            logger.warning(
                "Using local duplicate detection only: %s", type(exc).__name__
            )
            return []

    def read(self, asset_id):
        if asset_id not in self.facts:
            self.facts[asset_id] = (
                self.client.get_asset_metadata(asset_id),
                self.client.get_asset_faces(asset_id) or [],
            )
        return self.facts[asset_id]


def recalculate_cached_score(conn, cached, asset_id, faces, facts, scoring_config):
    """Use cached pixel facts only if they still describe the current preview."""
    inputs = get_scoring_inputs(conn, asset_id)
    if not inputs or "person_present" not in inputs:
        # Older semantic rows omitted YOLO facts. Recover them from the review cache.
        inputs = cached.get("score_details", {}).get("inputs")
    # Pre-normalization caches measured sharpness at the source resolution.
    if (
        not inputs
        or any(
            inputs.get(k) is None
            for k in ("person_present", "gray_entropy", "edge_density")
        )
        or not faces_match(inputs, faces)
    ):
        return None
    try:
        return calculate_score_details({**inputs, **facts}, scoring_config)
    except KeyError, TypeError, ValueError:
        logger.debug("Incomplete analysis, refreshing preview")
        return None


def analyze_preview(
    client, asset_id, temp_dir, meta, faces, matches, penalty, checksum
):
    """Measure a downloaded preview in a private directory removed on exit."""
    with TemporaryDirectory(dir=temp_dir) as directory:
        path = str(Path(directory) / "preview")
        client.download_asset_preview(asset_id, path)
        with Image.open(path) as image:
            semantic = analyze_semantic_metadata(
                meta,
                image,
                immich_faces=faces,
                content_filter_matches=matches,
                content_filter_penalty=penalty,
            )
            technical = analyze_technical_image(image, faces=semantic["faces"])
        return {**technical, **semantic}, checksum or checksum_file(path)


def score_or_reuse_asset(
    client,
    conn,
    asset,
    temp_dir,
    base_url,
    content_filter_matches=None,
    scoring_config=DEFAULT_SCORING_CONFIG,
    force_rescore=False,
    *,
    session=None,
    bucket="global",
):
    """Refresh rule-specific facts even when sharing unchanged image analysis."""
    asset_id = get_asset_id(asset)
    if not asset_id:
        return None
    session = session or AnalysisSession(client)
    meta, faces = session.read(asset_id)
    checksum = get_asset_checksum(asset, meta)
    matches = content_filter_matches or []
    _, penalty = content_filter_state(matches, scoring_config)
    score = None
    if asset_id in session.measurements:
        # Force refresh once per distinct candidate, then rescore each window.
        inputs, checksum = session.measurements[asset_id]
        score = calculate_score_details(
            {**inputs, **metadata_facts(meta, matches, penalty)}, scoring_config
        )
    elif checksum and not force_rescore:
        cached = get_processed_asset(conn, asset_id)
        if cached and cached["checksum"] == checksum:
            score = recalculate_cached_score(
                conn,
                cached,
                asset_id,
                faces,
                metadata_facts(meta, matches, penalty),
                scoring_config,
            )
    if score is None:
        try:
            inputs, checksum = analyze_preview(
                client, asset_id, temp_dir, meta, faces, matches, penalty, checksum
            )
        except UnidentifiedImageError:
            logger.warning("Skipping unsupported image")
            return None
        score = calculate_score_details(inputs, scoring_config)
    session.measurements[asset_id] = (score["inputs"], checksum)
    upsert_processed_asset(
        conn,
        asset_id,
        checksum,
        score["score"],
        get_asset_exif_for_storage(meta),
        score["inputs"]["rating"],
        score,
        taken_at=get_asset_taken_at(asset, meta),
        album_bucket=bucket,
    )
    return asset_id, score["score"]
