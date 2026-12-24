"""Tests for curation compatibility exports and final album generation behavior."""

from datetime import datetime, timezone
from PIL import Image

from src.album_generator import sync_album_for_rule
from src.pipeline import generate_album_for_rule
from src.asset_processing import score_or_reuse_asset
from src.semantic_analysis import collect_content_filter_matches, content_filter_state
from src.album_rules import AlbumRule, ContentFilter
from src.db import get_processed_asset, init_db, upsert_processed_asset
from src.scoring_engine import ScoringConfig


class FakeClient:
    """Small Immich client double for album-generator tests."""

    def __init__(self, count_results=None, smart_results=None):
        self.iter_calls = []
        self.smart_calls = []
        self.count_calls = []
        self.metadata_calls = []
        self.preview_calls = []
        self.count_results = list(count_results or [])
        self.smart_results = smart_results or [{"id": "a2"}]

    def iter_assets(self, page_size, max_assets, taken_after=None, taken_before=None):
        self.iter_calls.append(
            {
                "page_size": page_size,
                "max_assets": max_assets,
                "taken_after": taken_after,
                "taken_before": taken_before,
            }
        )
        return iter(
            [
                {"id": "a1", "checksum": "checksum-1"},
                {"id": "a2", "checksum": "checksum-2"},
            ]
        )

    def get_asset_metadata(self, asset_id):
        self.metadata_calls.append(asset_id)
        return {"id": asset_id, "checksum": f"checksum-{asset_id[-1]}"}

    def iter_smart_search_assets(
        self,
        query,
        page_size,
        max_assets,
        taken_after=None,
        taken_before=None,
    ):
        self.smart_calls.append(
            {
                "query": query,
                "page_size": page_size,
                "max_assets": max_assets,
                "taken_after": taken_after,
                "taken_before": taken_before,
            }
        )
        return iter(self.smart_results)

    def count_assets(self, taken_after=None, taken_before=None):
        self.count_calls.append(
            {
                "taken_after": taken_after,
                "taken_before": taken_before,
            }
        )
        if self.count_results:
            return self.count_results.pop(0)
        return 500

    def download_asset_preview(self, asset_id, dest_path):
        self.preview_calls.append(asset_id)
        Image.new("RGB", (800, 600), color=(120, 120, 120)).save(
            dest_path, format="JPEG"
        )
        return dest_path

    def get_asset_faces(self, asset_id):
        return []


class FakeAlbumManager:
    """Capture generated album requests without calling Immich."""

    def __init__(self):
        self.calls = []

    def ensure_album(self, name, asset_ids, description="", bucket=""):
        self.calls.append(
            {
                "name": name,
                "asset_ids": asset_ids,
                "description": description,
                "bucket": bucket,
            }
        )
        return {"id": "album-1", "albumName": name, "asset_count": len(asset_ids)}


def make_rule():
    return AlbumRule(
        name="Highlights: Last Week",
        bucket="last-week",
        taken_after=datetime(2026, 6, 18, tzinfo=timezone.utc),
        taken_before=datetime(2026, 6, 25, tzinfo=timezone.utc),
        limit=1,
        max_candidates=50,
    )


def seed_analysis(conn, asset_id, face_quality):
    inputs = dict(
        dimensions=[800, 600],
        blur_variance=100,
        gray_entropy=7,
        edge_density=0.1,
        face_count=0,
        face_quality=face_quality,
        person_present=False,
    )
    upsert_processed_asset(
        conn,
        asset_id,
        f"checksum-{asset_id[-1]}",
        50,
        {},
        None,
        {"score": 50, "inputs": inputs},
    )


def test_incomplete_cache_reanalyzes_once(tmp_path, monkeypatch):
    conn = init_db(":memory:")
    upsert_processed_asset(conn, "a1", "checksum-1", 88, {}, None, {"score": 88})
    client = FakeClient()
    monkeypatch.setattr(
        "src.semantic_analysis.detect_people_with_yolo", lambda *a, **kw: []
    )
    for _ in range(2):
        result = score_or_reuse_asset(client, conn, {"id": "a1"}, str(tmp_path), "")
        assert result[1] != 88
    assert client.preview_calls == ["a1"]


def test_generate_album_for_rule_queries_immich_then_selects_top_cached_asset(tmp_path):
    """Album generation should search Immich first and rank cached scores."""
    conn = init_db(str(tmp_path / "test.db"))
    seed_analysis(conn, "a1", 0)
    seed_analysis(conn, "a2", 20)
    client = FakeClient()
    album_manager = FakeAlbumManager()

    result = generate_album_for_rule(
        client,
        conn,
        album_manager,
        make_rule(),
        str(tmp_path),
        "http://immich.local",
    )

    assert result["id"] == "album-1"
    assert client.iter_calls == [
        {
            "page_size": 50,
            "max_assets": 50,
            "taken_after": "2026-06-18T00:00:00+00:00",
            "taken_before": "2026-06-25T00:00:00+00:00",
        }
    ]
    assert album_manager.calls == [
        {
            "name": "Highlights: Last Week",
            "asset_ids": ["a2"],
            "description": "Auto-generated highlights",
            "bucket": "last-week",
        }
    ]


def test_sync_album_for_rule_only_updates_immich_album():
    """The final album stage should consume selected ids without scoring."""
    album_manager = FakeAlbumManager()

    result = sync_album_for_rule(
        album_manager,
        make_rule(),
        ["a2", "a1"],
        "http://immich.local",
    )

    assert result["id"] == "album-1"
    assert album_manager.calls == [
        {
            "name": "Highlights: Last Week",
            "asset_ids": ["a2", "a1"],
            "description": "Auto-generated highlights",
            "bucket": "last-week",
        }
    ]


def test_collect_content_filter_matches_scopes_smart_search_to_rule_window():
    """Configured content filters should label assets through Immich smart search."""
    client = FakeClient()
    filters = [
        ContentFilter(
            label="screenshot",
            query="screenshot",
            penalty=-40,
            max_results=25,
        )
    ]

    matches = collect_content_filter_matches(client, make_rule(), filters, {"a2"})

    assert client.count_calls == [
        {
            "taken_after": "2026-06-18T00:00:00+00:00",
            "taken_before": "2026-06-25T00:00:00+00:00",
        }
    ]
    assert client.smart_calls == [
        {
            "query": "screenshot",
            "page_size": 25,
            "max_assets": 25,
            "taken_after": "2026-06-18T00:00:00+00:00",
            "taken_before": "2026-06-25T00:00:00+00:00",
        }
    ]
    assert matches == {
        "a2": [
            {"label": "screenshot", "query": "screenshot", "penalty": -40, "rank": 1}
        ]
    }


def test_collect_content_filter_matches_expands_small_search_pool():
    """Smart-search filters need enough context to avoid weak ranked matches."""
    client = FakeClient(count_results=[100, 250, 600])
    filters = [
        ContentFilter(
            label="screenshot",
            query="screenshot",
            penalty=-40,
            max_results=25,
            min_search_pool=500,
        )
    ]

    matches = collect_content_filter_matches(client, make_rule(), filters, {"a2"})

    assert [call["taken_after"] for call in client.count_calls] == [
        "2026-06-18T00:00:00+00:00",
        "2026-06-11T00:00:00+00:00",
        "2026-05-28T00:00:00+00:00",
    ]
    assert client.smart_calls[0]["taken_after"] == "2026-05-28T00:00:00+00:00"
    assert matches["a2"][0]["rank"] == 1


def test_collect_content_filter_matches_skips_when_context_stays_too_small():
    """Filters should not run when even the widest context is too small."""
    client = FakeClient(count_results=[20, 40, 80, 160, 320, 400, 450])
    filters = [
        ContentFilter(
            label="screenshot",
            query="screenshot",
            penalty=-40,
            max_results=25,
            min_search_pool=500,
        )
    ]

    matches = collect_content_filter_matches(client, make_rule(), filters, {"a2"})

    assert matches == {}
    assert client.smart_calls == []
    assert client.count_calls[-1]["taken_after"] == "2025-06-25T00:00:00+00:00"


def test_collect_content_filter_matches_only_labels_album_candidates():
    """Expanded smart-search context should not penalize non-candidate assets."""
    client = FakeClient(smart_results=[{"id": "outside"}, {"id": "a2"}])
    filters = [
        ContentFilter(
            label="receipt",
            query="receipt",
            penalty=-30,
            max_results=25,
        )
    ]

    matches = collect_content_filter_matches(client, make_rule(), filters, {"a2"})

    assert matches == {
        "a2": [{"label": "receipt", "query": "receipt", "penalty": -30, "rank": 2}]
    }


def test_content_filter_state_uses_best_ranked_penalty_only():
    """Multiple content labels should not stack penalties for one photo."""
    labels, penalty = content_filter_state(
        [
            {"label": "paperwork", "penalty": -25, "rank": 12},
            {"label": "product-photo", "penalty": -20, "rank": 1},
            {"label": "shopping", "penalty": -15, "rank": 3},
        ]
    )

    assert labels == ["paperwork", "product-photo", "shopping"]
    assert penalty == -20


def test_content_filter_state_uses_configured_penalty_cap():
    """The scoring config controls how hard content filters can penalize."""
    labels, penalty = content_filter_state(
        [{"label": "screenshot", "penalty": -80, "rank": 1}],
        ScoringConfig(content_filter_min_penalty=-25),
    )

    assert labels == ["screenshot"]
    assert penalty == -25


def test_score_or_reuse_asset_recalculates_cached_inputs_with_config(tmp_path):
    """Changing scoring config should update cached scores on the next run."""
    conn = init_db(str(tmp_path / "test.db"))
    score_details = {
        "score": 50,
        "inputs": {
            "blur_variance": 250,
            "gray_entropy": 7,
            "edge_density": 0.1,
            "person_present": False,
            "dimensions": [800, 800],
            "face_count": 0,
            "face_quality": 0,
            "rating": 3,
            "iso": 200,
            "exposure_seconds": None,
            "has_location": False,
            "is_favorite": False,
            "is_edited": False,
            "content_labels": [],
            "content_filter_penalty": 0,
        },
    }
    upsert_processed_asset(conn, "a1", "checksum-1", 50, {}, None, score_details)
    client = FakeClient()

    result = score_or_reuse_asset(
        client,
        conn,
        {"id": "a1", "checksum": "checksum-1"},
        str(tmp_path),
        "http://immich.local",
        scoring_config=ScoringConfig(base_score=30, blur_high_bonus=0),
    )

    row = get_processed_asset(conn, "a1")
    assert result == ("a1", 30)
    assert row["score"] == 30
    assert client.preview_calls == []


def test_score_or_reuse_asset_force_rescore_ignores_cached_score(tmp_path):
    """A manual full rescan should re-analyze even unchanged cached photos."""
    conn = init_db(str(tmp_path / "test.db"))
    upsert_processed_asset(conn, "a1", "checksum-1", 99, {}, None, {"score": 99})
    client = FakeClient()

    result = score_or_reuse_asset(
        client,
        conn,
        {"id": "a1", "checksum": "checksum-1"},
        str(tmp_path),
        "http://immich.local",
        force_rescore=True,
    )

    row = get_processed_asset(conn, "a1")
    assert result == ("a1", row["score"])
    assert client.preview_calls == ["a1"]
    assert row["score"] != 99
    assert "blur_variance" in row["score_details"]["inputs"]


def test_score_or_reuse_asset_rescores_when_content_filter_state_changes(tmp_path):
    """Cached images must be rescored when new content labels alter the score."""
    conn = init_db(str(tmp_path / "test.db"))
    upsert_processed_asset(
        conn,
        "a2",
        "checksum-2",
        90,
        {},
        None,
        {
            "score": 90,
            "inputs": {
                "content_labels": [],
                "content_filter_penalty": 0,
            },
        },
    )
    client = FakeClient()

    result = score_or_reuse_asset(
        client,
        conn,
        {"id": "a2", "checksum": "checksum-2"},
        str(tmp_path),
        "http://immich.local",
        content_filter_matches=[
            {"label": "receipt", "query": "receipt", "penalty": -30, "rank": 1}
        ],
    )

    row = get_processed_asset(conn, "a2")
    assert result == ("a2", row["score"])
    assert client.preview_calls == ["a2"]
    assert row["score_details"]["inputs"]["content_labels"] == ["receipt"]
    assert row["score_details"]["inputs"]["content_filter_penalty"] == -30


def test_score_or_reuse_asset_stores_content_filter_penalty(tmp_path):
    """Smart-search labels should be visible in score details and affect score."""
    conn = init_db(str(tmp_path / "test.db"))
    client = FakeClient()

    result = score_or_reuse_asset(
        client,
        conn,
        {"id": "a2", "checksum": "checksum-2"},
        str(tmp_path),
        "http://immich.local",
        content_filter_matches=[
            {"label": "screenshot", "query": "screenshot", "penalty": -40, "rank": 1}
        ],
    )

    row = get_processed_asset(conn, "a2")
    assert result == ("a2", row["score"])
    assert row["score_details"]["inputs"]["content_labels"] == ["screenshot"]
    assert row["score_details"]["inputs"]["content_filter_penalty"] == -40
    assert row["score_details"]["components"]["content_filter_penalty"] == -40


def test_warm_metadata_detection_and_forced_scoring(tmp_path, monkeypatch):
    from src.db import get_album_mapping, upsert_album_mapping

    conn = init_db(":memory:")
    upsert_album_mapping(conn, "b", "album", "test", ["a1"])
    client = FakeClient()
    meta = {"checksum": "same", "exifInfo": {"rating": 1}}
    client.get_asset_metadata = lambda _: meta
    monkeypatch.setattr(
        "src.semantic_analysis.detect_people_with_yolo",
        lambda *args, **kwargs: [{"label": "person"}],
    )

    def run(**kwargs):
        return score_or_reuse_asset(
            client, conn, {"id": "a1"}, str(tmp_path), "", **kwargs
        )[1]

    first = run()
    assert run() == first
    meta.update(isFavorite=True, isEdited=True, exifInfo={"rating": 5, "iso": 6400})
    warm = run()
    assert warm > first
    row = get_processed_asset(conn, "a1")
    assert row["rating"] == row["exif"]["rating"] == 5
    assert row["score_details"]["inputs"]["person_present"]
    assert row["score_details"]["inputs"]["is_edited"]
    assert row["score_details"]["inputs"]["iso"] == 6400
    assert client.preview_calls == ["a1"]
    assert run(force_rescore=True) == warm
    assert client.preview_calls == ["a1", "a1"]
    assert get_album_mapping(conn, "b")["album_id"] == "album"
    meta.clear()
    meta["checksum"] = "same"
    run()
    assert get_processed_asset(conn, "a1")["rating"] is None
    client.get_asset_faces = lambda _: [{"x": 10, "y": 20, "width": 50, "height": 50}]
    run()
    run()
    assert len(client.preview_calls) == 3


def test_warm_window_change_preserves_person_and_refreshes_labels(
    tmp_path, monkeypatch
):
    conn = init_db(":memory:")
    client = FakeClient()
    monkeypatch.setattr(
        "src.semantic_analysis.detect_people_with_yolo",
        lambda *args, **kwargs: [{"label": "person"}],
    )
    args = (client, conn, {"id": "a1"}, str(tmp_path), "")
    cold = score_or_reuse_asset(*args)[1]
    matches = [{"label": "screen", "rank": 1, "penalty": -5}]
    assert score_or_reuse_asset(*args, content_filter_matches=matches)[1] == cold - 5
    assert get_processed_asset(conn, "a1")["score_details"]["inputs"][
        "content_labels"
    ] == ["screen"]
    assert score_or_reuse_asset(*args)[1] == cold
    assert client.preview_calls == ["a1"]


def test_pre_texture_cache_is_rebuilt_once(tmp_path, monkeypatch):
    conn = init_db(":memory:")
    seed_analysis(conn, "a1", 0)
    conn.execute(
        "UPDATE technical_analysis SET details_json = ?", ('{"dimensions":[800,600]}',)
    )
    client = FakeClient()
    monkeypatch.setattr(
        "src.semantic_analysis.detect_people_with_yolo", lambda *a, **kw: []
    )
    for _ in range(2):
        score_or_reuse_asset(client, conn, {"id": "a1"}, str(tmp_path), "")
    assert client.preview_calls == ["a1"]
    inputs = get_processed_asset(conn, "a1")["score_details"]["inputs"]
    assert inputs["gray_entropy"] == inputs["edge_density"] == 0


def test_overlapping_windows_keep_independent_scores(tmp_path, monkeypatch, caplog):
    from dataclasses import replace
    import logging
    from src import pipeline
    from src.db import get_asset_score
    from src.export_review import (
        load_processed_assets,
        load_pipeline_summaries,
        write_review_html,
    )

    monkeypatch.setattr(
        "src.semantic_analysis.detect_people_with_yolo", lambda *a, **kw: []
    )
    caplog.set_level(logging.INFO)
    week = replace(make_rule(), name="PRIVATE-week", bucket="week")
    month = replace(
        week, bucket="month", taken_after=datetime(2026, 5, 25, tzinfo=timezone.utc)
    )
    filters = [
        ContentFilter(
            label="PRIVATE-label", query="PRIVATE-query", penalty=-10, max_results=25
        )
    ]
    for rules in ([week, month], [month, week]):
        client = FakeClient()
        client.iter_assets = lambda **kwargs: iter(
            [
                {"id": "a1", "fileCreatedAt": "2026-06-01T10:00:00Z"},
                {"id": "a2", "fileCreatedAt": "2026-06-01T16:00:00Z"},
            ]
        )
        client.face_calls = []
        client.duplicate_calls = []
        client.get_asset_faces = lambda key: client.face_calls.append(key) or []
        client.list_duplicates = lambda: client.duplicate_calls.append(1) or []
        client.iter_smart_search_assets = lambda **kw: iter(
            [{"id": "a1"}] if kw["taken_after"] == week.taken_after_iso() else []
        )
        manager = FakeAlbumManager()
        db = tmp_path / (rules[0].bucket + ".db")
        conn = init_db(db)

        def run(force=False):
            pipeline.run_album_generation_stage(
                pipeline.PipelineContext(client, conn, manager),
                pipeline.PipelineConfig(rules, filters, ScoringConfig(base_score=75)),
                pipeline.PipelineOptions(force_rescore=force),
            )

        monkeypatch.setattr(pipeline, "TEMP_DIR", str(tmp_path))
        run()
        weekly = get_asset_score(conn, "a1", "week")
        monthly = get_asset_score(conn, "a1", "month")
        assert weekly and monthly
        assert weekly["score"] == monthly["score"] - 10
        assert weekly["components"]["content_filter_penalty"] == -10
        assert {call["bucket"]: call["asset_ids"] for call in manager.calls} == {
            "week": ["a2"],
            "month": ["a1"],
        }
        assert (
            client.metadata_calls
            == client.face_calls
            == client.preview_calls
            == ["a1", "a2"]
        )
        assert len(client.duplicate_calls) == 1
        assert "PRIVATE" not in caplog.text
        albums = [{"bucket": r.bucket, "name": r.name, "asset_ids": []} for r in rules]
        summaries = load_pipeline_summaries(str(db), albums)
        for bucket, expected in [("week", ["PRIVATE-label"]), ("month", [])]:
            assets = load_processed_assets(str(db), bucket=bucket)
            row = next(a for a in assets if a["asset_id"] == "a1")
            assert row["score_details"]["inputs"]["content_labels"] == expected
            assert row["score"] == get_asset_score(conn, "a1", bucket)["score"]
            stages = {s["title"]: s for s in summaries[bucket]["stages"]}
            assert stages["Content Filters"]["metrics"]["Matched assets"] == len(
                expected
            )
            assert stages["Scoring"]["metrics"]["Lowest score"] == row["score"]
            coverage = stages["Event coverage"]["metrics"]
            assert coverage["Events"] == 2
            assert coverage["Events in local picks"] == 1
        run()
        assert len(client.preview_calls) == 2
        run(True)
        assert len(client.preview_calls) == 4
        assert len(client.metadata_calls) == len(client.face_calls) == 6
        assert len(client.duplicate_calls) == 3

        assert (
            load_processed_assets(str(db), limit=1, bucket="week")[0]["asset_id"]
            == "a2"
        )
        for bucket in ("week", "month"):
            report = write_review_html(
                str(db),
                "https://example.invalid",
                str(tmp_path / f"{bucket}.html"),
                bucket=bucket,
                download_thumbnails=False,
            )
            picked = 2 if bucket == "week" else 1
            assert f"Event: {picked} · Local pick: yes" in report.read_text()
            assert ("PRIVATE-label" in report.read_text()) == (bucket == "week")

        client.iter_assets = lambda **kwargs: iter([])
        rules = [week]
        run()
        assert load_processed_assets(str(db), bucket="week") == []
        assert len(load_processed_assets(str(db), bucket="month")) == 2
        conn.close()


def test_diverse_album_and_review_revert_on_warm_config_change(tmp_path):
    from dataclasses import replace
    from src.scoring_engine import load_scoring_config
    from src.export_review import write_review_html
    from src.review_data import selection_comparison

    db = tmp_path / "diverse.db"
    conn = init_db(db)
    client = FakeClient()
    manager = FakeAlbumManager()
    rule = replace(make_rule(), limit=2)
    for key in ("a1", "a2", "a3"):
        seed_analysis(conn, key, 0)
    client.iter_assets = lambda **kwargs: iter(
        [
            {"id": "a1", "fileCreatedAt": "2026-06-20T08:00:00Z"},
            {"id": "a2", "fileCreatedAt": "2026-06-20T08:10:00Z"},
            {"id": "a3", "fileCreatedAt": "2026-06-20T18:00:00Z"},
        ]
    )
    path = tmp_path / "scoring.toml"
    for enabled in (False, True, False):
        path.write_text(
            "[weights]\nbase_score = 80\n[selection]\n"
            f"event_diversity_enabled = {str(enabled).lower()}\n"
        )
        generate_album_for_rule(
            client,
            conn,
            manager,
            rule,
            str(tmp_path),
            "",
            scoring_config=load_scoring_config(path),
        )
        assert manager.calls[-1]["asset_ids"] == ["a1", "a3" if enabled else "a2"]
        comparison = selection_comparison(conn.cursor(), rule.bucket)
        if enabled:
            assert comparison["Original events"] == 1
            assert comparison["Original most picks from one event"] == 2
            assert comparison["Replacements"] == 1
            assert comparison["Total points lost"] == 0
        else:
            assert not comparison
        report = write_review_html(
            str(db),
            "https://example.invalid",
            str(tmp_path / "report.html"),
            bucket=rule.bucket,
            download_thumbnails=False,
        )
        html = report.read_text()
        assert ("Added for event diversity" in html) == enabled
        assert ("Replaced for event diversity" in html) == enabled
    assert client.preview_calls == []
    conn.close()
