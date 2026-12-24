# Architecture and stage contracts

The CLI executes a single synchronous pass. [Requirements](REQUIREMENTS.md) describe intended behavior. This diagram shows the current path.

```mermaid
flowchart TD
    CLI[app.py] --> P[pipeline.py]
    P --> C[curation.py per rule]
    C --> D[Discovery and filtering]
    D --> S[Smart search and metadata]
    S --> H{Reusable inputs?}
    H -->|Yes| E[Scoring engine]
    H -->|No or forced| A[Preview and faces]
    A --> F[Semantic and technical facts]
    F --> E
    E --> V[Event estimates]
    V --> T
    E --> U[Duplicate groups]
    U --> T[Selected IDs]
    T --> G[album_generator.py]
    G --> M[Album manager]
    M --> I[Immich]
```

| Owner | Boundary |
| --- | --- |
| [app](../src/app.py), [pipeline](../src/pipeline.py) | Parse CLI flags, initialize the shared client, connection and manager, load configuration, orchestrate a pass. Permission probes are advisory. |
| [album rules](../src/album_rules.py), [discovery](../src/asset_discovery.py), [filtering](../src/filtering.py) | Derive UTC windows, normalize asset identifiers, record per-bucket eligibility. Keep timeline image restrictions in the [client](../src/immich_client.py). |
| [curation](../src/curation.py) | Coordinate one rule and request selection. [Asset processing](../src/asset_processing.py) shares metadata, faces, measurements, identical window counts and the duplicate list across rules in one pass. Each rule refreshes its content matches and scores. |
| [semantic analysis](../src/semantic_analysis.py), [technical analysis](../src/technical_analysis.py) | Normalize faces before computing portrait quality. Record user signals, detections and image measurements. Reuse image helpers from [asset analysis](../src/asset_analysis.py). |
| [scoring](../src/scoring_engine.py) | Convert facts and config into explainable scores without I/O. See [scoring contract](SCORING.md). |
| [duplicates](../src/duplicate_detection.py), [selection](../src/selection.py) | Prefer the highest score per group, then limit the survivors. The [event detector](../src/event_detection.py) supplies groups for review and optional selection. [Selection policy](SCORING.md) applies after deduplication and preserves score order among final picks. |
| [generator](../src/album_generator.py), [manager](../src/album_manager.py) | The pipeline passes the selection to the generator for synchronization. Keep scoring and candidate policy out of sync. The manager reads remote membership, journals intended additions and verifies changes before saving confirmed generator-owned IDs. |
| [database](../src/db.py), [review](../src/export_review.py) | Persist [stage state](DATA_MODEL.md). The exporter uses [review queries](../src/review_data.py) outside the service pass. |

## Failure boundaries

A corrupt preview can skip an asset. Missing detections can degrade ranking without stopping the run. A failed Immich duplicate lookup falls back to local grouping. A request failure during album generation stops subsequent rules and returns None to the CLI, which exits with status 1. Cover both degraded results and aborted passes in [tests](TESTING.md).

The same connection serves multiple rules. Keep per-rule state explicit and release database transactions before remote calls. An HTTP write and a SQLite commit can fail independently. Test retries against actual simulated membership.
