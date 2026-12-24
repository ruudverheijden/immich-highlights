"""Tests for Immich album create/update bookkeeping."""

import pytest
import requests

from src.album_manager import AlbumManager
from src.db import get_album_mapping, init_db, upsert_album_mapping


class FakeImmichClient:
    """Capture album writes without calling Immich."""

    def __init__(self):
        self.members = {"a1", "a2"}
        self.dry_run = False
        self.created = []
        self.updated = []
        self.removed = []

    def get_album(self, album_id):
        return {"id": album_id, "assets": [{"id": a} for a in self.members]}

    def create_album(self, name, asset_ids, description=""):
        self.members = set(asset_ids)
        self.created.append(
            {"name": name, "asset_ids": asset_ids, "description": description}
        )
        return {"id": "new-album", "albumName": name, "assetCount": len(asset_ids)}

    def add_assets_to_album(self, album_id, asset_ids):
        self.members.update(asset_ids)
        self.updated.append({"album_id": album_id, "asset_ids": asset_ids})
        return [{"id": asset_id, "success": True} for asset_id in asset_ids]

    def remove_assets_from_album(self, album_id, asset_ids):
        self.members.difference_update(asset_ids)
        self.removed.append({"album_id": album_id, "asset_ids": asset_ids})
        return [{"id": asset_id, "success": True} for asset_id in asset_ids]


def test_ensure_album_creates_and_stores_new_bucket_mapping(tmp_path):
    """First run for a bucket should create an Immich album and store its id."""
    conn = init_db(str(tmp_path / "test.db"))
    client = FakeImmichClient()
    manager = AlbumManager(client, conn)

    result = manager.ensure_album(
        "Highlights: monthly",
        ["a1", "a2"],
        description="Generated",
        bucket="monthly",
    )

    assert result["id"] == "new-album"
    assert client.created == [
        {
            "name": "Highlights: monthly",
            "asset_ids": ["a1", "a2"],
            "description": "Generated",
        }
    ]
    assert client.updated == []
    assert get_album_mapping(conn, "monthly")["asset_ids"] == ["a1", "a2"]


def test_ensure_album_skips_update_when_assets_are_already_mapped(tmp_path):
    """Second run with the same assets should not call Immich unnecessarily."""
    conn = init_db(str(tmp_path / "test.db"))
    upsert_album_mapping(
        conn, "monthly", "album-1", "Highlights: monthly", ["a1", "a2"]
    )
    client = FakeImmichClient()
    manager = AlbumManager(client, conn)

    result = manager.ensure_album(
        "Highlights: monthly",
        ["a1", "a2"],
        description="Generated",
        bucket="monthly",
    )

    assert result["id"] == "album-1"
    assert not result["updated"]
    assert client.created == []
    assert client.updated == []
    assert client.removed == []
    assert get_album_mapping(conn, "monthly")["asset_ids"] == ["a1", "a2"]


def test_ensure_album_syncs_existing_bucket_album(tmp_path):
    """Later runs should add new assets and remove stale generated assets."""
    conn = init_db(str(tmp_path / "test.db"))
    upsert_album_mapping(
        conn, "monthly", "album-1", "Highlights: monthly", ["a1", "a2"]
    )
    client = FakeImmichClient()
    manager = AlbumManager(client, conn)

    result = manager.ensure_album(
        "Highlights: monthly",
        ["a2", "a3"],
        description="Generated",
        bucket="monthly",
    )

    assert result["id"] == "album-1"
    assert result["updated"]
    assert result["added_asset_count"] == 1
    assert result["removed_asset_count"] == 1
    assert result["add_result"] == [{"id": "a3", "success": True}]
    assert result["remove_result"] == [{"id": "a1", "success": True}]
    assert client.created == []
    assert client.updated == [{"album_id": "album-1", "asset_ids": ["a3"]}]
    assert client.removed == [{"album_id": "album-1", "asset_ids": ["a1"]}]
    assert get_album_mapping(conn, "monthly")["asset_ids"] == ["a2", "a3"]


def test_simulation_then_real_sync_and_repeat():
    conn = init_db(":memory:")
    upsert_album_mapping(conn, "b", "id", "name", ["old"])
    client = FakeImmichClient()
    client.members = {"old", "manual"}
    client.dry_run = True
    manager = AlbumManager(client, conn)
    before = get_album_mapping(conn, "b")
    result = manager.ensure_album("name", ["new", "manual"], bucket="b")
    assert get_album_mapping(conn, "b") == before
    assert result["dry_run"] and not result["updated"]
    assert client.members == {"old", "manual"}
    assert not client.updated and not client.removed
    assert manager.ensure_album("fresh", ["new"], bucket="fresh")["dry_run"]
    assert not client.created and not get_album_mapping(conn, "fresh")
    client.dry_run = False
    manager.ensure_album("name", ["new", "manual"], bucket="b")
    assert get_album_mapping(conn, "b")["asset_ids"] == ["new"]
    assert not manager.ensure_album("name", ["new"], bucket="b")["updated"]
    assert client.members == {"manual", "new"}
    assert len(client.updated) == len(client.removed) == 1


def test_partial_addition_retries_only_missing_then_removes_stale(monkeypatch):
    conn = init_db(":memory:")
    upsert_album_mapping(conn, "b", "id", "name", ["old"])
    client = FakeImmichClient()
    client.members = {"old"}
    manager = AlbumManager(client, conn)
    add = client.add_assets_to_album

    def partial(album_id, ids):
        add(album_id, ids[:1])
        return [{"id": ids[1], "success": False}]

    monkeypatch.setattr(client, "add_assets_to_album", partial)
    with pytest.raises(requests.RequestException):
        manager.ensure_album("name", ["a", "b"], bucket="b")
    assert client.members == {"old", "a"}
    assert get_album_mapping(conn, "b")["asset_ids"] == ["old"]
    monkeypatch.setattr(client, "add_assets_to_album", add)
    manager.ensure_album("name", ["a", "b"], bucket="b")
    assert client.updated[-1]["asset_ids"] == ["b"]
    assert client.members == {"a", "b"}
    assert get_album_mapping(conn, "b")["asset_ids"] == ["a", "b"]


def test_timeout_after_add_survives_restart_and_changed_selection(
    tmp_path, monkeypatch
):
    path = str(tmp_path / "test.db")
    conn = init_db(path)
    upsert_album_mapping(conn, "b", "id", "name", ["old"])
    client = FakeImmichClient()
    client.members = {"old", "manual"}

    def lost_response(album_id, ids):
        client.members.update(ids)
        raise requests.Timeout()

    monkeypatch.setattr(client, "add_assets_to_album", lost_response)
    with pytest.raises(requests.Timeout):
        AlbumManager(client, conn).ensure_album("name", ["new"], bucket="b")
    assert client.members == {"old", "new", "manual"}
    conn.close()
    conn = init_db(path)
    AlbumManager(client, conn).ensure_album("name", ["old"], bucket="b")
    assert client.members == {"old", "manual"}
    assert get_album_mapping(conn, "b")["asset_ids"] == ["old"]


def test_partial_removal_and_retry(monkeypatch):
    conn = init_db(":memory:")
    upsert_album_mapping(conn, "b", "id", "name", ["a1", "a2"])
    client = FakeImmichClient()
    manager = AlbumManager(client, conn)
    remove = client.remove_assets_from_album
    monkeypatch.setattr(
        client, "remove_assets_from_album", lambda album, ids: remove(album, ids[:1])
    )
    with pytest.raises(requests.RequestException):
        manager.ensure_album("name", ["new"], bucket="b")
    assert client.members == {"a2", "new"}
    assert get_album_mapping(conn, "b")["asset_ids"] == ["a1", "a2"]
    manager.ensure_album("name", ["new"], bucket="b")
    assert client.removed[-1]["asset_ids"] == ["a2"]
    assert client.members == {"new"}
    assert get_album_mapping(conn, "b")["asset_ids"] == ["new"]


def test_create_then_incomplete_read_does_not_duplicate_album(monkeypatch):
    conn = init_db(":memory:")
    manager = AlbumManager(FakeImmichClient(), conn)
    with monkeypatch.context() as patch:
        patch.setattr(manager.client, "get_album", lambda _: {"assetCount": 1})
        with pytest.raises(requests.RequestException):
            manager.ensure_album("name", ["new"], bucket="b")
    assert get_album_mapping(conn, "b")["asset_ids"] == []
    manager.ensure_album("name", ["new"], bucket="b")
    assert len(manager.client.created) == 1
    assert get_album_mapping(conn, "b")["asset_ids"] == ["new"]


def test_repair_missing_member_even_when_legacy_mapping_looks_current():
    conn = init_db(":memory:")
    upsert_album_mapping(conn, "b", "id", "name", ["new"])
    client = FakeImmichClient()
    client.members = {"unknown"}
    AlbumManager(client, conn).ensure_album("name", ["new"], bucket="b")
    assert client.members == {"unknown", "new"}
    assert not client.removed
