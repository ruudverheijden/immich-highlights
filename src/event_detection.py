"""Estimate events from capture times without changing album selection."""

from datetime import datetime, timedelta, UTC

MAX_GAP = timedelta(minutes=90)
MAX_SPAN = timedelta(hours=6)


def capture_time(asset, metadata):
    """Prefer original EXIF, then Immich capture fields. Ignore upload dates."""
    sources = []
    for record in (metadata, asset):
        exif = record.get("exifInfo") or record.get("exif")
        if isinstance(exif, dict):
            sources.append(exif)
        sources.append(record)
    for field in (
        "dateTimeOriginal",
        "DateTimeOriginal",
        "fileCreatedAt",
        "localDateTime",
    ):
        for source in sources:
            raw = source.get(field)
            if not isinstance(raw, str):
                continue
            value = raw.strip()
            if len(value) < 16 or value[10] not in " T":
                continue
            try:
                instant = datetime.fromisoformat(
                    value[:10].replace(":", "-") + value[10:]
                )
                return instant.astimezone(UTC) if instant.tzinfo else instant
            except ValueError, OverflowError:
                continue
    return None


def detect_events(times):
    """Assign bucket-local ordinals. Keep floating and absolute clocks separate."""
    groups = dict.fromkeys(times)
    number = 0
    for aware in (True, False):
        ordered = sorted(
            (instant, key)
            for key, instant in times.items()
            if instant is not None and (instant.tzinfo is not None) == aware
        )
        start = previous = None
        for instant, key in ordered:
            if (
                start is None
                or instant - previous > MAX_GAP
                or instant - start > MAX_SPAN
            ):
                number += 1
                start = instant
            groups[key] = number
            previous = instant
    return groups
