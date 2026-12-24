"""Semantic/user metadata analysis, face facts, and content-filter matching."""

from datetime import timedelta
from functools import lru_cache
import logging
from pathlib import Path

from PIL import Image

try:
    from .asset_analysis import (
        compute_best_face_quality,
        get_asset_exif,
        get_exif_exposure_seconds,
        get_exif_iso,
        has_location,
        is_edited,
        is_favorite,
        normalize_immich_faces,
        normalize_rating,
    )
    from .asset_discovery import get_asset_id
    from .scoring_engine import DEFAULT_SCORING_CONFIG
except ImportError:
    from asset_analysis import (
        compute_best_face_quality,
        get_asset_exif,
        get_exif_exposure_seconds,
        get_exif_iso,
        has_location,
        is_edited,
        is_favorite,
        normalize_immich_faces,
        normalize_rating,
    )
    from asset_discovery import get_asset_id
    from scoring_engine import DEFAULT_SCORING_CONFIG


CONTENT_FILTER_MAX_CONTEXT_DAYS = 365
logger = logging.getLogger("semantic_analysis")


@lru_cache(maxsize=1)
def _build_detector():
    """Only successful constructions are cached in this single-process worker."""
    from ultralytics import YOLO

    weights = Path(__file__).resolve().parents[1] / "yolov8n.pt"
    if not weights.is_file():
        raise FileNotFoundError(weights)
    return YOLO(str(weights))


def _load_yolo_model():
    try:
        return _build_detector()
    except Exception as exc:
        logger.warning("Unable to load YOLO model: %s", type(exc).__name__)
        return None


def detect_people_with_yolo(
    pil_image,
    max_size: int = 640,
    confidence_threshold: float = 0.5,
    *,
    strict: bool = False,
) -> list[dict]:
    """Use a lightweight YOLO model to detect people on CPU-only systems."""
    if pil_image is None:
        return []

    try:
        import numpy as np
    except ImportError:
        if strict:
            raise
        return []

    try:
        image = pil_image.convert("RGB")
        original_width, original_height = image.size
        scale = min(1.0, max_size / max(original_width, original_height))
        if scale < 1.0:
            resized = image.resize(
                (
                    max(1, int(original_width * scale)),
                    max(1, int(original_height * scale)),
                ),
                Image.Resampling.LANCZOS,
            )
        else:
            resized = image

        model = _load_yolo_model()
        if model is None:
            if strict:
                raise RuntimeError("YOLO model unavailable during evaluation")
            logger.warning("YOLO detector is unavailable; no labels will be produced")
            return []

        results = model(
            np.array(resized),
            imgsz=max_size,
            stream=False,
            conf=confidence_threshold,
            device="cpu",
            max_det=50,
            verbose=False,
        )
        detections = []
        for result in results:
            for box in result.boxes:
                x1, y1, x2, y2 = box.xyxy[0].tolist()
                label = result.names[int(box.cls[0])]
                confidence = float(box.conf[0])
                detections.append(
                    {
                        "label": label,
                        "confidence": confidence,
                        "x": int(x1 / scale) if scale < 1.0 else int(x1),
                        "y": int(y1 / scale) if scale < 1.0 else int(y1),
                        "width": (
                            int((x2 - x1) / scale) if scale < 1.0 else int(x2 - x1)
                        ),
                        "height": (
                            int((y2 - y1) / scale) if scale < 1.0 else int(y2 - y1)
                        ),
                    }
                )
        if not detections:
            logger.debug("YOLO produced no detections for this image")
        return detections
    except Exception as exc:
        if strict:
            raise
        logger.warning("YOLO detection failed: %s", type(exc).__name__)
        return []


def get_asset_exif_for_storage(meta: dict) -> dict:
    """Return EXIF plus useful asset-level datetime fields for review exports."""
    exif = dict(get_asset_exif(meta) if isinstance(meta, dict) else {})
    for key in ("localDateTime", "fileCreatedAt", "createdAt"):
        if key in meta and key not in exif:
            exif[key] = meta[key]
    return exif


def analyze_semantic_metadata(
    asset_meta: dict,
    pil_image,
    immich_faces: list[dict] | None = None,
    content_filter_matches: list[dict] | None = None,
    content_filter_penalty: int = 0,
    person_detector=None,
    confidence_threshold: float = 0.5,
) -> dict:
    """Collect semantic/user facts from Immich metadata and face boxes."""
    details = {}
    try:
        details["faces"] = normalize_immich_faces(immich_faces or [], pil_image.size)
        details["face_count"] = len(details["faces"])
        details["face_quality"] = compute_best_face_quality(pil_image, details["faces"])
    except Exception:
        details["faces"] = []
        details["face_count"] = 0
        details["face_quality"] = 0

    if person_detector is None:
        person_detector = detect_people_with_yolo
    try:
        try:
            yolo_detections = person_detector(
                pil_image,
                confidence_threshold=confidence_threshold,
            )
        except TypeError:
            yolo_detections = person_detector(pil_image)
        details["yolo_detections"] = yolo_detections or []
        details["yolo_labels"] = [
            detection.get("label")
            for detection in details["yolo_detections"]
            if detection.get("label")
        ]
        if not details["yolo_labels"]:
            logger.debug("YOLO labels were empty for this asset")
        person_detections = [
            detection
            for detection in details["yolo_detections"]
            if detection.get("label") in {None, "person"}
        ]
        details["person_detections"] = person_detections
        details["person_count"] = len(details["person_detections"])
        details["person_present"] = details["person_count"] > 0
    except Exception:
        details["yolo_detections"] = []
        details["yolo_labels"] = []
        details["person_detections"] = []
        details["person_count"] = 0
        details["person_present"] = False

    details.update(
        metadata_facts(asset_meta, content_filter_matches, content_filter_penalty)
    )
    return details


def metadata_facts(asset_meta, content_filter_matches, content_filter_penalty):
    """Refresh mutable metadata and window-specific labels without reading pixels."""
    details = {}
    details["exif"] = get_asset_exif(asset_meta)
    details["rating"] = normalize_rating(
        details["exif"].get("rating", asset_meta.get("rating"))
    )
    details["iso"] = get_exif_iso(details["exif"])
    details["exposure_seconds"] = get_exif_exposure_seconds(details["exif"])
    details["has_location"] = has_location(details["exif"])
    details["is_favorite"] = is_favorite(asset_meta)
    details["is_edited"] = is_edited(asset_meta)
    details["content_filter_matches"] = content_filter_matches or []
    details["content_labels"] = [
        match["label"] for match in details["content_filter_matches"]
    ]
    details["content_filter_penalty"] = content_filter_penalty
    return details


def faces_match(inputs, immich_faces):
    """Face quality and portrait metrics depend on preview-space boxes."""
    size = inputs.get("dimensions")
    if not isinstance(size, (list, tuple)) or len(size) != 2 or not all(size):
        return False
    return normalize_immich_faces(immich_faces, size) == inputs.get("faces", [])


def content_filter_state(
    matches: list[dict],
    scoring_config=DEFAULT_SCORING_CONFIG,
) -> tuple[list[str], int]:
    """Return labels and the penalty from the strongest smart-search match."""
    labels = [match["label"] for match in matches]
    if not matches:
        return labels, 0

    # A photo can appear in multiple smart-search filters. Stacking every
    # penalty overreacts to similar queries, so the score uses only the filter
    # where Immich ranked the photo highest. Rank 1 is strongest.
    strongest_match = min(matches, key=lambda match: match.get("rank", 999999))
    return labels, max(
        scoring_config.content_filter_min_penalty,
        strongest_match["penalty"],
    )


def content_filter_search_windows(rule):
    """Yield widening context windows used to make smart-search filters reliable."""
    # Immich smart search returns ranked results, not confidence scores. If we
    # ask for the "best" screenshot-like photos inside a tiny album window, the
    # last returned items may simply be the least-bad matches. Widening the
    # context gives Immich enough photos to make the top results meaningful.
    album_days = max(1, (rule.taken_before - rule.taken_after).days)
    days = album_days
    yielded = set()
    while True:
        window_days = max(album_days, min(days, CONTENT_FILTER_MAX_CONTEXT_DAYS))
        if window_days not in yielded:
            yielded.add(window_days)
            yield rule.taken_before - timedelta(days=window_days), rule.taken_before
        if window_days >= CONTENT_FILTER_MAX_CONTEXT_DAYS:
            return
        days *= 2


def content_filter_context_window(client, rule, content_filter, log=logger):
    """Find the smallest widened window with enough photos for smart search."""
    last_window = None
    last_count = 0
    for taken_after, taken_before in content_filter_search_windows(rule):
        count = client.count_assets(
            taken_after=taken_after.isoformat(),
            taken_before=taken_before.isoformat(),
        )
        last_window = (taken_after, taken_before)
        last_count = count
        if count >= content_filter.min_search_pool:
            return taken_after, taken_before, count
    return (*last_window, last_count) if last_window else (None, None, 0)


def collect_content_filter_matches(
    client,
    rule,
    content_filters,
    candidate_asset_ids: set[str],
    log=logger,
) -> dict[str, list[dict]]:
    """Run configured smart searches and index filter matches by asset id."""
    matches_by_asset_id = {}
    for content_filter in content_filters:
        taken_after, taken_before, pool_count = content_filter_context_window(
            client,
            rule,
            content_filter,
            log,
        )
        if pool_count < content_filter.min_search_pool:
            continue
        for rank, asset in enumerate(
            client.iter_smart_search_assets(
                query=content_filter.query,
                page_size=min(content_filter.max_results, 1000),
                max_assets=content_filter.max_results,
                taken_after=taken_after.isoformat(),
                taken_before=taken_before.isoformat(),
            ),
            start=1,
        ):
            asset_id = get_asset_id(asset)
            if not asset_id:
                continue
            if asset_id not in candidate_asset_ids:
                continue
            matches_by_asset_id.setdefault(asset_id, []).append(
                {
                    "label": content_filter.label,
                    "query": content_filter.query,
                    "penalty": content_filter.penalty,
                    "rank": rank,
                }
            )
    log.info("Content filters matched %s unique assets", len(matches_by_asset_id))
    return matches_by_asset_id
