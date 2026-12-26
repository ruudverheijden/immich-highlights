# Product requirements

The service curates rolling albums in an existing Immich library. The default installation targets Docker. Local tools support development and preference tuning.

Status follows the latest [verification record](VERIFICATION.md). Implemented means code exists with local evidence. Partial identifies an open edge or unverified integration. Failing means a known counterexample exists. Planned items are proposals. Keep IDs stable across changes.

| ID | Observable requirement | Status | Evidence or next acceptance check |
| --- | --- | --- | --- |
| RUN-01 | Docker starts with bundled defaults and model and completes one pass without downloading weights. | Implemented | Phase 2A offline CPU inference and stub pass |
| RUN-02 | Compose forwards the configured base URL. Missing configuration must fail before credentials are sent. | Implemented | Phase 2A Compose render and missing credential tests |
| RUN-03 | A successful invocation exits zero once. Failed synchronization exits nonzero. | Implemented | Phase 2A CLI tests and phase 5A Compose scheduler success, HTTP 503 and overlap checks |
| CFG-01 | Reject invalid TOML, ambiguous enabled buckets and boolean values outside literal true and false. | Implemented | Phase 2A literal boolean and duplicate bucket tests |
| DISC-01 | Restrict metadata and smart searches to timeline images excluding deleted assets. Honor each rolling window and cap. | Implemented | test_immich_client and test_album_rules |
| DISC-02 | Pagination yields every requested candidate once across a partial last page. | Implemented | Both iterators tested with a partial numeric page |
| FILTER-01 | Widen sparse context while retaining original candidates only. Preserve all labels and apply the strongest ranked capped penalty. | Implemented | test_album_generator and semantic_analysis |
| CACHE-01 | Reuse unchanged preview analysis while applying new weights and current metadata. | Implemented | Warm metadata, face changes, labels and weight tests |
| CACHE-02 | Force-rescore downloads and analyzes current candidates again while retaining album identity. | Implemented | Unit and offline CLI tests with existing mappings |
| SCORE-01 | Explain the score from stored facts and configurable components without raw EXIF in score details. | Implemented | test_db and scoring_engine |
| SCORE-02 | Meet the checked-in manifest gates under a documented detector mode. | Implemented | Phase 2C live and frozen benchmark plus adverse tie order |
| DUP-01 | Select the best representative after scoring. Burst detection requires both time and visual similarity. | Implemented | test_duplicate_detection |
| SEL-01 | By default select up to the configured limit by descending score after deduplication. | Implemented | selection and golden ranking |
| SEL-02 | Measure distinct events and reduce overrepresentation in selected albums. | Partial | Optional diversity evaluated on annotated windows. Event and tie changes did not produce consistent gains. See [the results](MOMENT_SELECTION_RESEARCH.md) |
| SYNC-01 | Dry-run leaves server membership and confirmed local mappings unchanged. | Implemented | Simulate then apply with a recording client |
| SYNC-02 | Repeated successful syncs avoid redundant writes and interrupted changes can recover. | Partial | Existing IDs and pending additions recover after SQLite restore and replay. A lost create response without an ID still needs operator review |
| DATA-02 | Blindly rate a frozen album with stars, keyboard shortcuts and reusable event buttons and compare personal preferences and manual events at equal selection size. | Implemented | Synthetic SQLite and Chrome checks plus three completed private blind reviews. |
| DATA-01 | Review explains selections separately for intersecting album windows. | Implemented | Reversed windows, SQLite, scoped HTML and empty rerun |
| QA-01 | Local and hosted checks use the same locked environment and verify Docker startup. | Implemented | Phase 5 local checks and hosted AMD64 CI and release rehearsal |
| PRIV-01 | Keep personal data and response bodies out of routine diagnostics. | Implemented | Synthetic log markers, invalid upstream JSON and scheduler notification redaction |

The open ranking decision concerns equivalent scores. Manual members and empty selections follow decision 0003. Document decisions [here](decisions/README.md) once agreed.
