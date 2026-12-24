"""Development-only review queries for rule-specific score and content facts."""

from collections import Counter
import json
import sqlite3


def _has_context(conn):
    return (
        conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' "
            "AND name='album_semantic_analysis'"
        ).fetchone()
        is not None
    )


def ranked_candidates(conn, bucket, limit):
    """Apply the album context before ordering and limiting the export."""
    if bucket is None:
        rows = conn.execute(
            "SELECT asset_id, score, rating, score_details_json, "
            "processed_at, exif_json "
            "FROM processed_assets ORDER BY score DESC, processed_at DESC LIMIT ?",
            (limit if limit is not None else -1,),
        )
        for key, score, rating, details, when, exif in rows:
            yield key, score, rating, parse_json(details, {}), when, parse_json(
                exif, {}
            )
        return

    if not _has_context(conn):
        raise ValueError("Run curation with album-scoped scoring before using --bucket")
    rows = conn.execute(
        """SELECT p.asset_id, s.score, p.rating, p.score_details_json, s.calculated_at,
                  p.exif_json, s.raw_score, s.components_json, c.content_labels_json,
                  c.content_filter_matches_json, c.content_filter_penalty
           FROM asset_scores s JOIN album_semantic_analysis c
               USING(asset_id,album_bucket)
           JOIN processed_assets p USING(asset_id)
           WHERE s.album_bucket = ? ORDER BY s.score DESC, s.rowid LIMIT ?""",
        (bucket, limit if limit is not None else -1),
    )
    for (
        key,
        score,
        rating,
        details,
        when,
        exif,
        raw,
        components,
        labels,
        matches,
        penalty,
    ) in rows:
        inputs = json.loads(details)["inputs"]
        inputs.update(
            content_labels=json.loads(labels),
            content_filter_matches=json.loads(matches),
            content_filter_penalty=penalty,
        )
        yield key, score, rating, dict(
            score=score, raw_score=raw, components=json.loads(components), inputs=inputs
        ), when, parse_json(exif, {})


def membership_scores(conn):
    if not _has_context(conn):
        return {}
    return {
        (key, bucket): dict(score=score, labels=json.loads(labels))
        for key, bucket, score, labels in conn.execute(
            """SELECT asset_id, album_bucket, score, content_labels_json
               FROM asset_scores JOIN album_semantic_analysis
               USING(asset_id,album_bucket)"""
        )
    }


def bucket_stats(cur, bucket):
    """Keep legacy aggregate summaries available to older review databases."""
    if bucket is None or not _has_context(cur.connection):
        return None
    rows = cur.execute(
        """SELECT score, content_labels_json FROM asset_scores
           JOIN album_semantic_analysis
               USING(asset_id,album_bucket)
           WHERE album_bucket=?""",
        (bucket,),
    ).fetchall()
    if not rows:
        return None
    scores = [row[0] for row in rows]
    labels = [json.loads(row[1]) for row in rows]
    return (
        dict(
            count=len(scores),
            average=round(sum(scores) / len(scores), 1),
            highest=max(scores),
            lowest=min(scores),
        ),
        dict(sorted(Counter(label for group in labels for label in group).items())),
        sum(bool(group) for group in labels),
    )


def parse_json(value, fallback):
    """Parse a JSON string from SQLite without leaking decode errors to callers."""
    if not value:
        return fallback
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return fallback


def query_single_value(cur, sql: str, params=(), default=0):
    """Return one scalar query value with a safe default."""
    cur.execute(sql, params)
    row = cur.fetchone()
    if not row or row[0] is None:
        return default
    return row[0]


def placeholders(values: list[str]) -> str:
    """Return SQLite placeholders for a non-empty list."""
    return ",".join("?" for _value in values)


def unique_asset_ids_for_bucket(cur, bucket: str | None) -> list[str]:
    """Return candidate asset ids for one album bucket or all buckets."""
    if bucket is None:
        cur.execute("SELECT DISTINCT asset_id FROM asset_filter_results")
    else:
        cur.execute(
            "SELECT DISTINCT asset_id FROM asset_filter_results WHERE album_bucket = ?",
            (bucket,),
        )
    return [row[0] for row in cur.fetchall()]


def count_for_assets(
    cur, table_name: str, asset_ids: list[str], where: str = ""
) -> int:
    """Count rows in a stage table for a known asset set."""
    if not asset_ids:
        return 0
    sql = (
        f"SELECT COUNT(*) FROM {table_name} "
        f"WHERE asset_id IN ({placeholders(asset_ids)})"
    )
    if where:
        sql += f" AND {where}"
    return query_single_value(cur, sql, asset_ids)


def score_stats_for_assets(cur, asset_ids: list[str]) -> dict:
    """Return score count and range for a known asset set."""
    if not asset_ids:
        return {"count": 0, "average": 0, "highest": 0, "lowest": 0}
    cur.execute(
        "SELECT COUNT(*), AVG(score), MAX(score), MIN(score) "
        "FROM processed_assets "
        f"WHERE asset_id IN ({placeholders(asset_ids)})",
        asset_ids,
    )
    count, average, highest, lowest = cur.fetchone()
    return {
        "count": count or 0,
        "average": round(average or 0, 1),
        "highest": highest or 0,
        "lowest": lowest or 0,
    }


def content_label_counts(cur, asset_ids: list[str]) -> dict[str, int]:
    """Count content-filter labels from semantic analysis for a known asset set."""
    if not asset_ids:
        return {}
    cur.execute(
        "SELECT content_labels_json FROM semantic_analysis "
        f"WHERE asset_id IN ({placeholders(asset_ids)})",
        asset_ids,
    )
    counts = {}
    for (labels_json,) in cur.fetchall():
        labels = parse_json(labels_json, [])
        if not isinstance(labels, list):
            continue
        for label in labels:
            counts[str(label)] = counts.get(str(label), 0) + 1
    return dict(sorted(counts.items()))


def content_labeled_asset_count(cur, asset_ids: list[str]) -> int:
    """Count assets that have at least one content-filter label."""
    if not asset_ids:
        return 0
    cur.execute(
        "SELECT content_labels_json FROM semantic_analysis "
        f"WHERE asset_id IN ({placeholders(asset_ids)})",
        asset_ids,
    )
    count = 0
    for (labels_json,) in cur.fetchall():
        labels = parse_json(labels_json, [])
        if isinstance(labels, list) and labels:
            count += 1
    return count


def filter_reason_counts(cur, bucket: str | None) -> dict[str, int]:
    """Count filtering reasons for one album bucket or all buckets."""
    if bucket is None:
        cur.execute("SELECT reason, COUNT(*) FROM asset_filter_results GROUP BY reason")
    else:
        cur.execute(
            "SELECT reason, COUNT(*) FROM asset_filter_results "
            "WHERE album_bucket = ? GROUP BY reason",
            (bucket,),
        )
    return {str(reason): count for reason, count in cur.fetchall()}


def duplicate_stats(cur, bucket: str | None) -> dict:
    """Count duplicate groups and suppressed members."""
    if bucket is None:
        cur.execute("SELECT group_id, reason FROM duplicate_groups")
    else:
        cur.execute(
            "SELECT group_id, reason FROM duplicate_groups WHERE album_bucket = ?",
            (bucket,),
        )
    groups = cur.fetchall()
    if not groups:
        return {"groups": 0, "suppressed": 0, "reasons": {}}

    group_ids = [group_id for group_id, _reason in groups]
    cur.execute(
        "SELECT group_id, COUNT(*) FROM duplicate_group_members "
        f"WHERE group_id IN ({placeholders(group_ids)}) GROUP BY group_id",
        group_ids,
    )
    member_counts = {group_id: count for group_id, count in cur.fetchall()}
    reasons = {}
    for _group_id, reason in groups:
        reasons[str(reason)] = reasons.get(str(reason), 0) + 1
    return {
        "groups": len(groups),
        "suppressed": sum(
            max(0, member_counts.get(group_id, 0) - 1) for group_id in group_ids
        ),
        "reasons": dict(sorted(reasons.items())),
    }


def selected_asset_count(albums: list[dict], bucket: str | None) -> int:
    """Count selected/generated album assets for one bucket or all buckets."""
    if bucket is None:
        return sum(len(album.get("asset_ids", [])) for album in albums)
    for album in albums:
        if album.get("bucket") == bucket:
            return len(album.get("asset_ids", []))
    return 0


def build_pipeline_summary_for_bucket(
    cur,
    albums: list[dict],
    bucket: str | None,
    label: str,
) -> dict:
    """Build summary cards for one album bucket or the aggregate view."""
    asset_ids = unique_asset_ids_for_bucket(cur, bucket)
    candidate_count = (
        query_single_value(cur, "SELECT COUNT(*) FROM asset_filter_results")
        if bucket is None
        else query_single_value(
            cur,
            "SELECT COUNT(*) FROM asset_filter_results WHERE album_bucket = ?",
            (bucket,),
        )
    )
    accepted_count = (
        query_single_value(
            cur,
            "SELECT COUNT(*) FROM asset_filter_results WHERE included = 1",
        )
        if bucket is None
        else query_single_value(
            cur,
            "SELECT COUNT(*) FROM asset_filter_results "
            "WHERE album_bucket = ? AND included = 1",
            (bucket,),
        )
    )
    rejected_count = candidate_count - accepted_count
    technical_count = count_for_assets(cur, "technical_analysis", asset_ids)
    semantic_count = count_for_assets(cur, "semantic_analysis", asset_ids)
    scoped = bucket_stats(cur, bucket)
    if scoped is None:
        scores = score_stats_for_assets(cur, asset_ids)
        labels = content_label_counts(cur, asset_ids)
        labeled_asset_count = content_labeled_asset_count(cur, asset_ids)
    else:
        scores, labels, labeled_asset_count = scoped
    duplicates = duplicate_stats(cur, bucket)

    stages = [
        {
            "title": "Asset Discovery",
            "metrics": {
                "Candidates found": candidate_count,
                "Unique assets": len(asset_ids),
            },
        },
        {
            "title": "Filtering",
            "metrics": {
                "Accepted": accepted_count,
                "Rejected": rejected_count,
            },
            "details": filter_reason_counts(cur, bucket),
        },
        {
            "title": "Technical Analysis",
            "metrics": {
                "Analyzed": technical_count,
                "With pHash": count_for_assets(
                    cur,
                    "technical_analysis",
                    asset_ids,
                    "phash IS NOT NULL AND phash != ''",
                ),
            },
        },
        {
            "title": "Semantic Analysis",
            "metrics": {
                "Analyzed": semantic_count,
                "With faces": count_for_assets(
                    cur,
                    "semantic_analysis",
                    asset_ids,
                    "face_count > 0",
                ),
                "With location": count_for_assets(
                    cur,
                    "semantic_analysis",
                    asset_ids,
                    "has_location = 1",
                ),
                "With rating": count_for_assets(
                    cur,
                    "semantic_analysis",
                    asset_ids,
                    "rating IS NOT NULL",
                ),
            },
        },
        {
            "title": "Content Filters",
            "metrics": {
                "Matched assets": labeled_asset_count,
                "Label hits": sum(labels.values()),
            },
            "details": labels,
        },
        {
            "title": "Scoring",
            "metrics": {
                "Scored": scores["count"],
                "Average score": scores["average"],
                "Highest score": scores["highest"],
                "Lowest score": scores["lowest"],
            },
        },
        {
            "title": "Duplicate Detection",
            "metrics": {
                "Groups": duplicates["groups"],
                "Suppressed": duplicates["suppressed"],
            },
            "details": duplicates["reasons"],
        },
        {
            "title": "Album Selection",
            "metrics": {
                "Selected": selected_asset_count(albums, bucket),
            },
        },
    ]
    if bucket is not None and has_events(cur.connection):
        stages.insert(
            -1, {"title": "Event coverage", "metrics": event_metrics(cur, bucket)}
        )
        comparison = selection_comparison(cur, bucket)
        if comparison:
            stages.insert(-1, {"title": "Event diversity", "metrics": comparison})
    return {"label": label, "stages": stages}


def load_pipeline_summaries(db_path: str, albums: list[dict]) -> dict[str, dict]:
    """Load pipeline summary cards for all albums and each album bucket."""
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    summaries = {
        "all": build_pipeline_summary_for_bucket(cur, albums, None, "All albums")
    }
    for album in albums:
        summaries[album["bucket"]] = build_pipeline_summary_for_bucket(
            cur,
            albums,
            album["bucket"],
            album["name"],
        )
    conn.close()
    return summaries


def has_events(conn):
    return (
        conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' "
            "AND name='event_memberships'"
        ).fetchone()
        is not None
    )


def event_metrics(cur, bucket):
    """Compare local picks with scored candidates in the same window."""
    total, covered, largest, unknown, picked_unknown = cur.execute(
        """SELECT COUNT(event_number),
                  COUNT(CASE WHEN picks > 0 THEN event_number END),
                  MAX(CASE WHEN event_number IS NOT NULL THEN picks END),
                  MAX(CASE WHEN event_number IS NULL THEN size END),
                  MAX(CASE WHEN event_number IS NULL THEN picks END)
           FROM (SELECT event_number, COUNT(*) AS size, SUM(selected) AS picks
                 FROM event_memberships WHERE album_bucket=? GROUP BY event_number)""",
        (bucket,),
    ).fetchone()
    return {
        "Events": total,
        "Events in local picks": covered,
        "Most picks from one event": largest or 0,
        "Unassigned": unknown or 0,
        "Unassigned picks": picked_unknown or 0,
    }


def has_swaps(conn):
    return (
        conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='selection_swaps'"
        ).fetchone()
        is not None
    )


def selection_comparison(cur, bucket):
    """Reconstruct the initial selection by reversing local swaps."""
    if not has_swaps(cur.connection):
        return {}
    rows = cur.execute(
        """SELECT s.incoming_id, s.outgoing_id, old.score - new.score
           FROM selection_swaps s
           JOIN asset_scores old ON old.album_bucket=s.album_bucket
                                AND old.asset_id=s.outgoing_id
           JOIN asset_scores new ON new.album_bucket=s.album_bucket
                                AND new.asset_id=s.incoming_id
           WHERE s.album_bucket=?""",
        (bucket,),
    ).fetchall()
    if not rows:
        return {}
    added, removed, losses = zip(*rows)
    removed = set(removed)
    added = set(added)
    counts = Counter()
    for key, event, picked in cur.execute(
        "SELECT asset_id, event_number, selected FROM event_memberships "
        "WHERE album_bucket=? AND event_number IS NOT NULL",
        (bucket,),
    ):
        if key in removed or (picked and key not in added):
            counts[event] += 1
    return {
        "Original events": len(counts),
        "Original most picks from one event": max(counts.values(), default=0),
        "Replacements": len(rows),
        "Total points lost": sum(losses),
        "Largest score drop": max(losses),
    }


def event_statuses(conn):
    if not has_events(conn):
        return {}
    statuses = {
        (key, bucket): {"event": number, "picked": bool(picked)}
        for key, bucket, number, picked in conn.execute(
            "SELECT asset_id, album_bucket, event_number, selected "
            "FROM event_memberships"
        )
    }
    if has_swaps(conn):
        for bucket, new, old in conn.execute(
            "SELECT album_bucket, incoming_id, outgoing_id FROM selection_swaps"
        ):
            statuses[new, bucket]["diversity"] = "Added for event diversity"
            statuses[old, bucket]["diversity"] = "Replaced for event diversity"
    return statuses
