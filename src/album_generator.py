"""Synchronize the final selection without doing analysis or ranking."""

import logging

logger = logging.getLogger("album_generator")


def sync_album_for_rule(album_manager, rule, asset_ids: list[str], base_url: str):
    """Create or update the Immich album for already-selected assets."""
    if not asset_ids:
        logger.info("No selected assets")
        return None

    result = album_manager.ensure_album(
        rule.name,
        asset_ids,
        description="Auto-generated highlights",
        bucket=rule.bucket,
    )
    if result.get("dry_run"):
        logger.info(
            "Simulated album: selected=%s additions=%s removals=%s",
            len(asset_ids),
            result.get("added_asset_count", len(asset_ids)),
            result.get("removed_asset_count", 0),
        )
        return result
    logger.info("Album synchronized: selected=%s", len(asset_ids))
    return result
