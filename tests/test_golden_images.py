"""Golden-image evaluation tests for human-scored fixture photos."""

from pathlib import Path

from tools.evaluate_golden_images import evaluate_manifest, render_report

MANIFEST = Path("tests/golden_images/manifest.toml")


def test_golden_images_match_human_scoring_preferences():
    """The scoring pipeline should rank the fixture set like the manifest."""
    evaluation = evaluate_manifest(MANIFEST)

    assert evaluation.passed, render_report(evaluation)
    assert evaluation.top_accept_recall >= evaluation.min_top_accept_recall
    assert evaluation.reject_leak_count <= evaluation.max_reject_leak_count


def test_replay_is_independent_of_inference_and_checks_cutoff(monkeypatch):
    from tools import evaluate_golden_images as golden
    from src.selection import select_top_scored_assets

    def unexpected(*args, **kwargs):
        raise AssertionError("Replay called the detector")

    monkeypatch.setattr(golden, "detect_people_with_yolo", unexpected)
    evaluation = evaluate_manifest(MANIFEST, replay=MANIFEST.with_name("facts.json"))
    assert evaluation.passed, render_report(evaluation)
    assert "frozen facts" in render_report(evaluation)
    # Worst case at the boundary: rejects first and accepts last among tied scores.
    ordered = sorted(
        evaluation.results, key=lambda r: r.image.expected_tier, reverse=True
    )
    tiers = {r.image.asset_id: r.image.expected_tier for r in ordered}
    selected = select_top_scored_assets(
        [(r.image.asset_id, r.app_score) for r in ordered], len(evaluation.selected_ids)
    )
    labels = [tiers[key] for key in selected]
    assert labels.count("reject") <= evaluation.max_reject_leak_count
    assert labels.count("accept") >= evaluation.min_top_accept_recall * list(
        tiers.values()
    ).count("accept")


def test_replay_rejects_stale_measurements(tmp_path):
    import pytest

    snapshot = tmp_path / "stale.json"
    snapshot.write_text('{"fixtures_sha256":"old"}')
    with pytest.raises(ValueError, match="do not match"):
        evaluate_manifest(MANIFEST, replay=snapshot)


def test_live_benchmark_does_not_hide_unavailable_detector(monkeypatch):
    import pytest
    from src import semantic_analysis

    monkeypatch.setattr(semantic_analysis, "_load_yolo_model", lambda: None)
    with pytest.raises(RuntimeError, match="YOLO model unavailable"):
        evaluate_manifest(MANIFEST)
