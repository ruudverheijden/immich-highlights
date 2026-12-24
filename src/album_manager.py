"""Reconcile generated members with Immich, preserving manual additions."""

import requests

try:
    from .db import (
        get_album_mapping,
        get_pending_additions,
        record_pending_additions,
        upsert_album_mapping,
    )
except ImportError:
    from db import (
        get_album_mapping,
        get_pending_additions,
        record_pending_additions,
        upsert_album_mapping,
    )


class AlbumManager:
    """Track only members owned by the generator in each mapped album."""

    def __init__(self, immich_client, conn=None):
        self.client = immich_client
        self.conn = conn

    def _members(self, album_id):
        album = self.client.get_album(album_id)
        assets = album.get("assets") if isinstance(album, dict) else None
        if (
            not isinstance(assets, list)
            or album.get("id", album_id) != album_id
            or any(not isinstance(a, dict) or not a.get("id") for a in assets)
        ):
            raise requests.RequestException("Cannot verify Immich album membership")
        return {asset["id"] for asset in assets}

    def ensure_album(self, name, asset_ids, description="", bucket=""):
        """Read current membership before deciding which writes are necessary."""
        asset_ids = list(dict.fromkeys(asset_ids))
        dry_run = self.client.dry_run
        mapping = get_album_mapping(self.conn, bucket) if self.conn and bucket else None
        if not mapping:
            if dry_run:
                return dict(
                    albumName=name,
                    asset_count=len(asset_ids),
                    dry_run=True,
                    updated=False,
                )
            result = self.client.create_album(name, asset_ids, description)
            if self.conn and bucket:
                album_id = result.get("id")
                if not album_id:
                    raise requests.RequestException("Missing created album ID")
                # Remember the ID even if the subsequent read fails.
                upsert_album_mapping(
                    self.conn, bucket, album_id, name, [], pending=asset_ids
                )
                if not set(asset_ids) <= self._members(album_id):
                    raise requests.RequestException("Incomplete Immich album creation")
                upsert_album_mapping(self.conn, bucket, album_id, name, asset_ids)
            return result

        album_id = mapping["album_id"]
        current = self._members(album_id)
        pending = get_pending_additions(self.conn, album_id)
        owned = (set(mapping["asset_ids"]) | pending) & current
        desired = set(asset_ids)
        additions = [a for a in asset_ids if a not in current]
        removals = sorted(owned - desired)
        result = dict(
            id=album_id,
            albumName=name,
            asset_count=len(asset_ids),
            added_asset_count=len(additions),
            removed_asset_count=len(removals),
            updated=False,
            dry_run=dry_run,
        )
        if dry_run or not desired:
            return result

        # A timeout may happen after a write. Re-read on retry and skip any
        # operations already applied, even when the new selection has changed.
        if additions:
            record_pending_additions(self.conn, album_id, pending | set(additions))
            result["add_result"] = self.client.add_assets_to_album(album_id, additions)
            current = self._members(album_id)
            if not desired <= current:
                raise requests.RequestException("Incomplete Immich album addition")

        if removals:
            result["remove_result"] = self.client.remove_assets_from_album(
                album_id, removals
            )
            current = self._members(album_id)
            if set(removals) & current or not desired <= current:
                raise requests.RequestException("Incomplete Immich album update")

        owned.update(additions)
        managed = [a for a in asset_ids if a in owned]
        if pending or set(managed) != set(mapping["asset_ids"]):
            upsert_album_mapping(self.conn, bucket, album_id, name, managed)
        result["updated"] = bool(additions or removals)
        return result
