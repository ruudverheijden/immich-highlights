"""Private study snapshots use synthetic identifiers and temporary SQLite only."""

import json
import re
import pytest

from src.db import (
    init_db,
    upsert_asset_score,
    upsert_asset_filter_result,
    store_event_memberships,
    replace_duplicate_groups,
)
from src.scoring_engine import ScoringConfig
from tools.validate_preferences import evaluate, prepare


@pytest.fixture
def library(tmp_path):
    db = tmp_path / "local.db"
    conn = init_db(db)
    (tmp_path / "thumbnails").mkdir()
    keys = ["private-a", "private-b", "private-c", "private-d"]
    for key in keys:
        conn.execute("INSERT INTO assets(asset_id) VALUES (?)", (key,))
        upsert_asset_filter_result(conn, key, "week", True, "accepted")
        upsert_asset_score(conn, key, {"score": 80}, "week")
        (tmp_path / "thumbnails" / f"{key}.jpg").write_bytes(b"fixture")
    replace_duplicate_groups(
        conn,
        "week",
        [
            dict(
                group_id="group",
                representative_asset_id=keys[0],
                members=[dict(asset_id=k) for k in keys[:2]],
            )
        ],
    )
    store_event_memberships(
        conn,
        "week",
        dict(zip(keys, [1, 1, 1, 2])),
        [keys[0], keys[3]],
        {keys[3]: keys[2]},
    )
    conn.close()
    return db


def test_frozen_review_uses_original_order_suppression_and_swaps(library, tmp_path):
    before = library.read_bytes()
    page = prepare(library, "week", tmp_path, ScoringConfig(), 4)
    assert library.read_bytes() == before
    body = page.read_text()
    assert "<select" not in body
    assert "★" in body and "Feest" in body and "Uitje" in body
    assert body.count('class="stars"') == 4
    assert body.count('class="events"') == 4
    assert "https://" not in body and "baseline" not in body
    order = re.findall(r"thumbnails/private-(.).jpg", body)
    assert sorted(order) == list("abcd")
    snapshot = page.with_suffix(".json").read_text()
    assert "private-" not in snapshot
    data = json.loads(snapshot)
    assert [order[i] for i in data["baseline"]] == ["a", "c"]
    assert [order[i] for i in data["diverse"]] == ["a", "d"]
    labels = {"a": (5, "A"), "b": (4, "A"), "c": (1, "B"), "d": (5, "B")}
    answers = dict(
        study=data["study"],
        ratings=[dict(score=labels[k][0], event=labels[k][1]) for k in order],
    )
    result = evaluate(data, answers)
    assert result["preferred_suppressed"] == 1
    assert result["cap_reached"] and result["replacements"] == 1
    assert result["score_only"]["mean_rating"] == 3
    assert result["score_only"]["rejects"] == 1
    assert result["diverse"]["mean_rating"] == 5
    assert result["diverse"]["missed"] == 1
    assert result["diverse"]["missed_photo_numbers"] == [order.index("b") + 1]
    assert result["suppressed_favorite_numbers"] == [order.index("b") + 1]
    assert result["event_comparison"] == dict(
        comparable_photos=4, correct_pairs=1, false_merges=2, false_splits=1
    )


def test_missing_inputs(library, tmp_path):
    with pytest.raises(ValueError, match="complete curation"):
        prepare(library, "missing", tmp_path, ScoringConfig())
    with pytest.raises(ValueError, match="cap"):
        prepare(library, "week", tmp_path, ScoringConfig(), 2)
    (tmp_path / "thumbnails/private-b.jpg").write_bytes(b"")
    with pytest.raises(ValueError, match="thumbnails"):
        prepare(library, "week", tmp_path, ScoringConfig())


@pytest.mark.parametrize("bad", [0, 6, True, None, "5", 1.3])
def test_ratings_require_matching_and_complete_study(library, tmp_path, bad):
    page = prepare(library, "week", tmp_path, ScoringConfig())
    data = json.loads(page.with_suffix(".json").read_text())
    answers = dict(study=data["study"], ratings=[dict(score=3)] * 4)
    assert evaluate(data, answers)["event_comparison"]["comparable_photos"] == 0
    with pytest.raises(ValueError, match="another study"):
        evaluate(data, dict(answers, study="other"))
    with pytest.raises(ValueError, match="one rating"):
        evaluate(data, dict(answers, ratings=[]))
    with pytest.raises(ValueError, match="Rate every"):
        evaluate(data, dict(answers, ratings=[dict(score=bad)] * 4))
