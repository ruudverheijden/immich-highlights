# Data model and recovery boundaries

[db.py](../src/db.py) defines SQLite tables at startup. Foreign keys are enabled on the initialized connection. There is no versioned migration system.

| Tables | Identity | Contents and lifetime |
| --- | --- | --- |
| assets | asset_id | Latest metadata, checksum, rating, capture time and EXIF |
| technical_analysis | asset_id | Preview facts including pHash, brightness, normalized blur, grayscale entropy, edge density and portrait quality |
| semantic_analysis | asset_id | Faces, user flags, labels, matches and additional detector facts |
| asset_filter_results | asset_id + album_bucket | Eligibility, reason and context for each rule |
| asset_scores | asset_id + album_bucket | Final score, raw score and component outputs per rule |
| album_semantic_analysis | album_bucket + asset_id | Rule-specific labels, ranked matches and penalty |
| processed_assets | asset_id | Compatibility cache with EXIF and score details used by the legacy review path |
| selection_swaps | album_bucket + incoming_id | Outgoing ID for each replacement. Cleared on bucket refresh and written with local picks. Join scores on the same bucket to compare quality |
| event_memberships | album_bucket + asset_id | Temporary event ordinal or NULL, plus the local selection flag before album sync. Replaced per processed bucket, including dry-runs |
| duplicate_groups, duplicate_group_members | group_id and group_id + asset_id | Representative, reason and members, replaced for each bucket |
| album_mappings | album_id with unique bucket | Remote identity and confirmed generator-owned member IDs |
| pending_album_additions | album_id | Intended additions recorded before a remote update, cleared on confirmed reconciliation |
| duplicates, sync_log | legacy pair and log row | Reserved or legacy structures. Do not rely on them as a completed-run ledger |

## How to change the cache

1. Trace the write through upsert_processed_asset and both readers through get_scoring_inputs and legacy score details. Keep raw EXIF outside score details.
2. Distinguish shared preview facts, mutable asset metadata and bucket-specific relevance. Two overlapping albums may have different labels for the same bytes. Reversing rule order must leave each album explainable. Use the bucket join for DATA-01. The compatibility cache and shared metadata reflect the latest processing of an asset.
3. Exercise cold, warm, changed weights, changed metadata and missing facts. Preserve album identity through force-rescore.
4. Verify review export before retiring compatibility columns. Schema initialization alone cannot evolve an existing table. Document upgrade and restore steps for persistent data.

Filtering commits a batch. Processed assets commit individually. Duplicate groups and mappings commit separately. After a partial pass, inspect the affected bucket and compare with the remote album before trusting recorded membership. Follow [operations](OPERATIONS.md) before recovery.
