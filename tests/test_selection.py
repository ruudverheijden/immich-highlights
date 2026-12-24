"""Compare the same post-deduplication candidates with diversity off and on."""

from dataclasses import replace
from itertools import product

import pytest

from src.selection import select_album, select_top_scored_assets
from src.scoring_engine import ScoringConfig, load_scoring_config

ENABLED = ScoringConfig(event_diversity_enabled=True)


def test_concentrated_album_preserves_best_and_skips_weak_events():
    photos = [
        ("a", 95),
        ("b", 84),
        ("c", 83),
        ("d", 82),
        ("e", 81),
        ("f", 80),
        ("g", 60),
    ]
    events = dict(zip("abcdefg", [1, 1, 1, 1, 2, 3, 4]))
    assert select_album(photos, 4, events, ScoringConfig()) == (list("abcd"), {})
    assert select_album(photos, 4, events, ENABLED) == (
        list("abef"),
        {"e": "d", "f": "c"},
    )


def test_prefer_dominant_event_then_weakest_eligible_extra():
    photos = list(zip("abcdefg", [99, 98, 90, 88, 87, 86, 85]))
    events = dict(zip("abcdefg", [1, 2, 1, 1, 2, 3, 4]))
    picks, swaps = select_album(photos, 5, events, ENABLED)
    assert picks == list("abcfg")
    assert swaps == {"f": "d", "g": "e"}


@pytest.mark.parametrize(
    "extra,new,accepted", [(55, 50, True), (56, 50, False), (50, 49, False)]
)
def test_quality_limits(extra, new, accepted):
    photos = [("a", 90), ("b", extra), ("c", new)]
    picks, _ = select_album(photos, 2, {"a": 1, "b": 1, "c": 2}, ENABLED)
    assert picks == (["a", "c"] if accepted else ["a", "b"])


def test_equal_scores_are_stable_and_unknowns_are_protected():
    config = replace(ENABLED, event_max_score_drop=0)
    photos = [(key, 80) for key in "abcdef"]
    events = {"a": 1, "b": 1, "c": None, "e": 2, "f": 3}
    assert select_album(photos, 3, events, config) == (list("ace"), {"e": "b"})
    assert select_album(photos, 3, {}, config) == (list("abc"), {})


def test_selection_invariants_over_event_assignments():
    photos = list(zip("abcde", [88, 85, 85, 82, 80]))
    for groups in product((None, 1, 2, 3), repeat=len(photos)):
        events = dict(zip("abcde", groups))
        for limit in range(7):
            base = select_top_scored_assets(photos, limit)
            picks, swaps = select_album(photos, limit, events, ENABLED)
            assert len(picks) == len(set(picks)) == len(base)
            assert picks == [k for k, _ in photos if k in picks]
            assert set(picks) - set(base) == set(swaps)
            assert set(base) - set(picks) == set(swaps.values())
            assert {events[k] for k in base} <= {events[k] for k in picks}
            for new, old in swaps.items():
                assert events[new] is not None and events[old] is not None
                assert events[new] not in {events[k] for k in base}
                assert dict(photos)[old] - dict(photos)[new] <= 5


@pytest.mark.parametrize(
    "setting",
    [
        "event_min_score = -1",
        "event_max_score_drop = 101",
        "event_min_score = 5.5",
        "event_diversity_enabled = 1",
        "event_min_score = true",
        "base_score = 30",
    ],
)
def test_invalid_selection_config(tmp_path, setting):
    path = tmp_path / "scoring.toml"
    path.write_text("[selection]\n" + setting)
    with pytest.raises(ValueError, match="selection"):
        load_scoring_config(path)
