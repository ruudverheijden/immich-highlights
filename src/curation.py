"""Select candidates for one album, including post-score duplicate suppression."""

import logging
from pathlib import Path

try:
    from .asset_discovery import get_asset_id, iter_rule_assets
    from .asset_processing import AnalysisSession, score_or_reuse_asset
    from .db import store_event_memberships
    from .event_detection import capture_time, detect_events
    from .duplicate_detection import deduplicate_scored_assets
    from .filtering import filter_album_candidates
    from .scoring_engine import DEFAULT_SCORING_CONFIG
    from .selection import select_album
    from .semantic_analysis import collect_content_filter_matches
except ImportError:
    from asset_discovery import get_asset_id, iter_rule_assets
    from asset_processing import AnalysisSession, score_or_reuse_asset
    from db import store_event_memberships
    from event_detection import capture_time, detect_events
    from duplicate_detection import deduplicate_scored_assets
    from filtering import filter_album_candidates
    from scoring_engine import DEFAULT_SCORING_CONFIG
    from selection import select_album
    from semantic_analysis import collect_content_filter_matches

logger = logging.getLogger("curation")


def curate_assets_for_rule(
    client,
    conn,
    rule,
    temp_dir: str,
    base_url: str,
    content_filters=None,
    scoring_config=DEFAULT_SCORING_CONFIG,
    force_rescore: bool = False,
    session=None,
) -> list[str]:
    """Run discovery/filtering/analysis/scoring/selection for one album rule."""
    session = session or AnalysisSession(client)
    Path(temp_dir).mkdir(parents=True, exist_ok=True)
    candidates = list(iter_rule_assets(client, rule))
    included_candidates = filter_album_candidates(conn, rule, candidates)
    candidate_asset_ids = {
        asset_id for asset in included_candidates if (asset_id := get_asset_id(asset))
    }
    content_matches = collect_content_filter_matches(
        session,
        rule,
        content_filters or [],
        candidate_asset_ids,
        logger,
    )
    scored = []
    times = {}
    penalized_candidate_count = 0
    for asset in included_candidates:
        asset_id = get_asset_id(asset)
        asset_content_matches = content_matches.get(asset_id, [])
        if asset_content_matches:
            penalized_candidate_count += 1
        result = score_or_reuse_asset(
            client,
            conn,
            asset,
            temp_dir,
            base_url,
            content_filter_matches=asset_content_matches,
            scoring_config=scoring_config,
            force_rescore=force_rescore,
            session=session,
            bucket=rule.bucket,
        )
        if result:
            scored.append(result)
            metadata, _ = session.read(asset_id)
            times[asset_id] = capture_time(asset, metadata)
    events = detect_events(times)
    logger.info(
        "Album candidates=%s, included=%s, scored=%s, "
        "candidates_with_content_penalty=%s",
        len(candidates),
        len(included_candidates),
        len(scored),
        penalized_candidate_count,
    )
    deduplicated = deduplicate_scored_assets(
        conn,
        rule.bucket,
        scored,
        enabled=scoring_config.duplicate_detection_enabled,
        threshold=scoring_config.duplicate_phash_distance_threshold,
        timestamp_enabled=scoring_config.timestamp_duplicate_detection_enabled,
        timestamp_window_seconds=scoring_config.timestamp_duplicate_window_seconds,
        timestamp_phash_threshold=scoring_config.timestamp_duplicate_phash_threshold,
        immich_duplicate_groups=(
            session.duplicates
            if (
                scoring_config.duplicate_detection_enabled
                and scoring_config.immich_duplicate_detection_enabled
            )
            else []
        ),
    )
    selected, swaps = select_album(deduplicated, rule.limit, events, scoring_config)
    store_event_memberships(conn, rule.bucket, events, selected, swaps)
    return selected
