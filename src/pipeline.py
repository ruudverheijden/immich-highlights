"""Top-level pipeline orchestration for one end-to-end curation run."""

import logging
from dataclasses import dataclass

import requests

try:
    from .album_generator import sync_album_for_rule
    from .curation import curate_assets_for_rule
    from .asset_processing import AnalysisSession
    from .album_manager import AlbumManager
    from .album_rules import load_album_config
    from .config import (
        ALBUM_CONFIG_PATH,
        CONTENT_FILTER_CONFIG_PATH,
        IMMICH_API_KEY,
        IMMICH_API_URL,
        SCORER_DB_PATH,
        SCORER_DRY_RUN,
        SCORER_MAX_ASSETS,
        SCORING_CONFIG_PATH,
        TEMP_DIR,
    )
    from .db import init_db
    from .immich_client import ImmichClient
    from .scoring_engine import DEFAULT_SCORING_CONFIG, load_scoring_config
except ImportError:
    from album_generator import sync_album_for_rule
    from curation import curate_assets_for_rule
    from asset_processing import AnalysisSession
    from album_manager import AlbumManager
    from album_rules import load_album_config
    from config import (
        ALBUM_CONFIG_PATH,
        CONTENT_FILTER_CONFIG_PATH,
        IMMICH_API_KEY,
        IMMICH_API_URL,
        SCORER_DB_PATH,
        SCORER_DRY_RUN,
        SCORER_MAX_ASSETS,
        SCORING_CONFIG_PATH,
        TEMP_DIR,
    )
    from db import init_db
    from immich_client import ImmichClient
    from scoring_engine import DEFAULT_SCORING_CONFIG, load_scoring_config


logger = logging.getLogger("pipeline")


@dataclass(frozen=True)
class PipelineOptions:
    """Runtime options that control one pipeline execution."""

    force_rescore: bool = False


@dataclass(frozen=True)
class PipelineConfig:
    """Resolved user configuration consumed by downstream pipeline stages."""

    album_rules: list
    content_filters: list
    scoring_config: object


@dataclass(frozen=True)
class PipelineContext:
    """Shared services created once and passed through the pipeline."""

    client: object
    conn: object
    album_manager: object


def create_pipeline_context() -> PipelineContext:
    """Create shared API/database clients for one pipeline run."""
    if not IMMICH_API_URL or not IMMICH_API_KEY:
        raise ValueError("IMMICH_API_URL and IMMICH_API_KEY are required")
    conn = init_db(SCORER_DB_PATH)
    client = ImmichClient(
        IMMICH_API_URL,
        IMMICH_API_KEY,
        dry_run=SCORER_DRY_RUN,
    )
    return PipelineContext(
        client=client,
        conn=conn,
        album_manager=AlbumManager(client, conn),
    )


def verify_permissions(client) -> None:
    """Run advisory Immich permission checks before expensive work starts."""
    try:
        perms = client.verify_permissions()
        # Asset reads and statistics are required for scoring and content-filter
        # search-window sizing; other probes are advisory diagnostics.
        critical = ["asset.read", "asset.statistics"]
        # Keep startup logs compact by aggregating only probes that did not
        # return a successful HTTP status.
        failed = [permission for permission, (ok, _) in perms.items() if ok is False]
        if failed:
            log = logger.warning if any(p in critical for p in failed) else logger.info
            log("Permission checks failed: %s", ", ".join(failed))
    except Exception as e:
        logger.warning("Permission verification failed: %s", type(e).__name__)


def load_pipeline_config() -> PipelineConfig:
    """Load album, content-filter, and scoring configuration."""
    rules, content_filters = load_album_config(
        ALBUM_CONFIG_PATH,
        CONTENT_FILTER_CONFIG_PATH,
        default_max_candidates=SCORER_MAX_ASSETS,
    )
    scoring_config = load_scoring_config(SCORING_CONFIG_PATH)
    logger.info(
        "Loaded config: albums=%s, content_filters=%s",
        len(rules),
        len(content_filters),
    )
    if not content_filters:
        logger.info(
            "No content filters configured; smart-search penalties will not be applied"
        )
    return PipelineConfig(
        album_rules=rules,
        content_filters=content_filters,
        scoring_config=scoring_config,
    )


def generate_album_for_rule(
    client,
    conn,
    album_manager,
    rule,
    temp_dir,
    base_url,
    content_filters=None,
    scoring_config=DEFAULT_SCORING_CONFIG,
    force_rescore=False,
    session=None,
):
    """Complete one rule before the next, keeping writes outside analysis."""
    selected = curate_assets_for_rule(
        client,
        conn,
        rule,
        temp_dir,
        base_url,
        content_filters=content_filters,
        scoring_config=scoring_config,
        force_rescore=force_rescore,
        session=session,
    )
    return sync_album_for_rule(album_manager, rule, selected, base_url)


def generate_albums(
    client,
    conn,
    album_manager,
    rules,
    temp_dir,
    base_url,
    content_filters=None,
    scoring_config=DEFAULT_SCORING_CONFIG,
    force_rescore=False,
):
    """Share only read-side analysis across rules in this pass."""
    session = AnalysisSession(client)
    results = []
    for index, rule in enumerate(rules, 1):
        logger.info("Processing album %s of %s", index, len(rules))
        result = generate_album_for_rule(
            client,
            conn,
            album_manager,
            rule,
            temp_dir,
            base_url,
            content_filters=content_filters,
            scoring_config=scoring_config,
            force_rescore=force_rescore,
            session=session,
        )
        if result:
            results.append(result)
    return results


def run_album_generation_stage(
    context: PipelineContext,
    config: PipelineConfig,
    options: PipelineOptions,
):
    """Run the current combined curation and album-sync stage."""
    return generate_albums(
        context.client,
        context.conn,
        context.album_manager,
        config.album_rules,
        TEMP_DIR,
        IMMICH_API_URL,
        content_filters=config.content_filters,
        scoring_config=config.scoring_config,
        force_rescore=options.force_rescore,
    )


def run_pipeline(options: PipelineOptions | None = None):
    """Run one end-to-end photo curation pipeline pass."""
    options = options or PipelineOptions()
    logger.info(
        "Starting pipeline run: dry_run=%s, max_assets=%s, " "force_rescore=%s",
        SCORER_DRY_RUN,
        SCORER_MAX_ASSETS,
        options.force_rescore,
    )
    context = create_pipeline_context()
    verify_permissions(context.client)
    config = load_pipeline_config()
    try:
        return run_album_generation_stage(context, config, options)
    except (requests.RequestException, PermissionError) as e:
        logger.error("Unable to generate highlight albums: %s", type(e).__name__)
        return None
