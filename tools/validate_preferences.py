"""Blind, offline evaluation of two selections from one frozen album window."""

import argparse
from collections import Counter
from contextlib import closing
from dataclasses import replace
import json
from pathlib import Path
import random
import re
import sqlite3
from uuid import uuid4

from src.scoring_engine import ScoringConfig, load_scoring_config
from src.selection import select_album
from tools.preference_page import render_page


def snapshot(conn, bucket, config, cap=None):
    """Use the original tie order, suppression decisions and number of local picks."""
    conn.execute("BEGIN")
    discovered = conn.execute(
        "SELECT COUNT(*) FROM asset_filter_results WHERE album_bucket=?", (bucket,)
    ).fetchone()[0]
    rows = conn.execute(
        """SELECT s.asset_id, s.score, e.event_number, e.selected
           FROM asset_scores s LEFT JOIN event_memberships e
           USING (album_bucket,asset_id)
           WHERE s.album_bucket=? ORDER BY s.rowid""",
        (bucket,),
    ).fetchall()
    if cap is not None and discovered > cap:
        raise ValueError("Candidate cap is below the recorded count")
    if not rows or any(row[3] is None for row in rows):
        raise ValueError("Run a complete curation pass for this bucket first")
    suppressed = {
        key
        for key, in conn.execute(
            """SELECT m.asset_id FROM duplicate_group_members m
           JOIN duplicate_groups g USING(group_id)
           WHERE g.album_bucket=? AND m.asset_id != g.representative_asset_id""",
            (bucket,),
        )
    }
    selected = {key for key, _, _, pick in rows if pick}
    scored = [(key, score) for key, score, _, _ in rows if key not in suppressed]
    events = {key: event for key, _, event, _ in rows}
    limit = len(selected)
    baseline, _ = select_album(scored, limit, events, ScoringConfig())
    diverse, _ = select_album(
        scored, limit, events, replace(config, event_diversity_enabled=True)
    )
    swaps = conn.execute(
        "SELECT incoming_id,outgoing_id FROM selection_swaps WHERE album_bucket=?",
        (bucket,),
    ).fetchall()
    original = selected.difference(new for new, _ in swaps).union(
        old for _, old in swaps
    )
    if not limit or original != set(baseline):
        raise ValueError("Cannot reproduce the original selection from this pass")
    keys = list(events)
    random.SystemRandom().shuffle(keys)
    index = {key: i for i, key in enumerate(keys)}
    return keys, dict(
        study=uuid4().hex,
        discovered=discovered,
        cap=cap,
        events=[events[key] for key in keys],
        suppressed=sorted(index[key] for key in suppressed if key in index),
        baseline=[index[key] for key in baseline],
        diverse=[index[key] for key in diverse],
        floor=config.event_min_score,
        drop=config.event_max_score_drop,
    )


def prepare(db, bucket, directory, config, cap=None):
    """Write a new study beside cached thumbnails without changing the database."""
    if cap is not None and cap < 1:
        raise ValueError("Candidate cap must be positive")
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        keys, data = snapshot(conn, bucket, config, cap)
    filenames = []
    for key in keys:
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", key):
            raise ValueError("Unexpected thumbnail identifier")
        file = directory / "thumbnails" / f"{key}.jpg"
        if not file.is_file() or not file.stat().st_size:
            raise ValueError("Export local thumbnails for the complete bucket first")
        filenames.append(file.name)
    name = "study-" + data["study"]
    (directory / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
    page = directory / f"{name}.html"
    page.write_text(
        render_page(data["study"], filenames),
        encoding="utf-8",
    )
    return page


def pairs(counts):
    return sum(n * (n - 1) // 2 for n in counts.values())


def evaluate(data, answers):
    """Report anonymous positions and metrics only for a fully rated study."""
    if not isinstance(data, dict) or not data.get("study") or not data.get("events"):
        raise ValueError("Expected the study snapshot first")
    for policy in ("baseline", "diverse"):
        picks = data.get(policy)
        if (
            not isinstance(picks, list)
            or not picks
            or any(
                type(i) is not int or not 0 <= i < len(data["events"]) for i in picks
            )
            or len(set(picks)) != len(picks)
            or len(picks) != len(data["baseline"])
            or set(picks).intersection(data["suppressed"])
        ):
            raise ValueError("Invalid selection in study snapshot")
    if not isinstance(answers, dict) or answers.get("study") != data["study"]:
        raise ValueError("Ratings belong to another study")
    rows = answers.get("ratings")
    if not isinstance(rows, list) or len(rows) != len(data["events"]):
        raise ValueError("Expected one rating per photo")
    ratings = []
    codes = {}
    for i, row in enumerate(rows):
        if (
            not isinstance(row, dict)
            or type(row.get("score")) is not int
            or not 1 <= row["score"] <= 5
        ):
            raise ValueError("Rate every photo from 1 to 5")
        ratings.append(row["score"])
        code = row.get("event", "")
        if not isinstance(code, str):
            raise ValueError("Use text event codes")
        if code.strip():
            codes[i] = code.strip()
    positives = {i for i, r in enumerate(ratings) if r >= 4}

    def report(indices):
        counts = Counter(codes[i] for i in indices if i in codes)
        return dict(
            picks=len(indices),
            mean_rating=round(sum(ratings[i] for i in indices) / len(indices), 2),
            kept=len(positives.intersection(indices)),
            missed=len(positives.difference(indices)),
            missed_photo_numbers=sorted(i + 1 for i in positives.difference(indices)),
            rejects=sum(ratings[i] <= 2 for i in indices),
            manual_events=len(counts),
            largest_manual_group=max(counts.values(), default=0),
            without_manual_event=sum(i not in codes for i in indices),
        )

    aligned = [
        (code, data["events"][i])
        for i, code in codes.items()
        if data["events"][i] is not None
    ]
    together = pairs(Counter(aligned))
    cap = data["cap"]
    return dict(
        discovered=data["discovered"],
        scored=len(rows),
        cap_reached=None if cap is None else data["discovered"] >= cap,
        preferred=len(positives),
        preferred_suppressed=len(positives.intersection(data["suppressed"])),
        suppressed_favorite_numbers=sorted(
            i + 1 for i in positives.intersection(data["suppressed"])
        ),
        event_floor=data["floor"],
        max_drop=data["drop"],
        replacements=len(set(data["diverse"]) - set(data["baseline"])),
        score_only=report(data["baseline"]),
        diverse=report(data["diverse"]),
        event_comparison=dict(
            comparable_photos=len(aligned),
            correct_pairs=together,
            false_merges=pairs(Counter(b for _, b in aligned)) - together,
            false_splits=pairs(Counter(a for a, _ in aligned)) - together,
        ),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    start = commands.add_parser("prepare")
    start.add_argument("--db", type=Path, default=Path("db/scorer.db"))
    start.add_argument("--bucket", required=True)
    start.add_argument("--directory", type=Path, default=Path("review"))
    start.add_argument("--max-candidates", type=int)
    start.add_argument("--scoring-config", type=Path)
    finish = commands.add_parser("compare")
    finish.add_argument("snapshot", type=Path)
    finish.add_argument("ratings", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            if args.scoring_config and not args.scoring_config.is_file():
                parser.error("Missing scoring config")
            print(
                prepare(
                    args.db,
                    args.bucket,
                    args.directory,
                    load_scoring_config(args.scoring_config),
                    args.max_candidates,
                )
            )
        else:
            print(
                json.dumps(
                    evaluate(
                        json.loads(args.snapshot.read_text()),
                        json.loads(args.ratings.read_text()),
                    ),
                    indent=2,
                )
            )
    except (ValueError, sqlite3.Error, OSError, KeyError, TypeError, IndexError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
