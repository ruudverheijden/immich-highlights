"""Choose album members after duplicate suppression without changing scores."""


def select_top_scored_assets(
    scored_assets: list[tuple[str, int]], limit: int
) -> list[str]:
    """Stable score ranking, including the original order at ties."""
    ranked = sorted(scored_assets, key=lambda item: item[1], reverse=True)
    return [key for key, _ in ranked[:limit]]


def select_album(scored_assets, limit, events, config):
    """Return local picks and a mapping from each newcomer to its displaced pick."""
    ranked = select_top_scored_assets(scored_assets, len(scored_assets))
    baseline = ranked[:limit]
    if not config.event_diversity_enabled or len(baseline) < 2 or len(ranked) <= limit:
        return baseline, {}

    scores = dict(scored_assets)
    represented = {events.get(key) for key in baseline}
    # Only the weakest remaining member of a repeated event can be displaced.
    members = {}
    for key in baseline:
        event = events.get(key)
        if event is not None:
            members.setdefault(event, []).append(key)
    positions = {key: i for i, key in enumerate(baseline)}
    swaps = {}
    for key in ranked[limit:]:
        if scores[key] < config.event_min_score:
            break
        event = events.get(key)
        if event is None or event in represented:
            continue
        eligible = (
            group
            for group in members.values()
            if len(group) > 1
            and scores[group[-1]] - scores[key] <= config.event_max_score_drop
        )
        group = max(
            eligible, key=lambda group: (len(group), positions[group[-1]]), default=None
        )
        if group is None:
            # All later candidates have equal or lower scores.
            break
        swaps[key] = group.pop()
        represented.add(event)

    chosen = set(baseline).difference(swaps.values()).union(swaps)
    return [key for key in ranked if key in chosen], swaps
