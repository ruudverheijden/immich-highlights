# Decision log

Record a choice when it affects persistent data, external behavior, deployment or scoring comparability. Use a new numbered Markdown file, link the requirement and mark the status proposed, accepted or superseded. Preserve previous decisions by linking their successors.

## 0001 · Separate historical evidence from current acceptance

Accepted for the phase 1 workflow. The phase 0 comparison changed both detector mode and scoring rules. A single green or red test count cannot explain that difference. Keep the audit and baseline CSV as historical snapshots. Append dated measurements to [verification](../VERIFICATION.md) and maintain current status in [requirements](../REQUIREMENTS.md). This requires recording the evaluator mode in future SCORE-02 comparisons.

## Future entry template

- Date, status, owner and requirement IDs
- Problem and evidence
- Alternatives and evaluation criteria
- Decision and consequences
- Verification, rollback and related decisions

## 0002 · One-shot CPU image and external scheduling

Accepted in phase 2A for RUN-01, RUN-02, RUN-03 and QA-01. The service already processes one complete set of rules per invocation. Compose now leaves it stopped. The operator owns scheduling, overlap prevention and alerting. This keeps failures visible to task schedulers and avoids an extra background process. Sites using a previous restart policy must stop the previous service before upgrading.

Linux uses the PyTorch CPU index only for torch and torchvision. The explicit headless OpenCV wheel supplies cv2. uv excludes the GUI dependency requested transitively by Ultralytics to avoid two packages installing the same module. Recheck that override on detector upgrades. Use locked uv sync for installation. The bundled model is resolved from the source tree and tested without network access.

The independent Docker job verifies packaging even when the scoring gate fails. See [verification](../VERIFICATION.md) and [rollback](../OPERATIONS.md).

## 0003 · Track generated membership separately from manual additions

Phase 2B implementation choice for SYNC-01 and SYNC-02. Local mappings describe managed members. Reading the server before writes costs one request per mapped selection but makes external drift observable. Preserve pre-existing manual members even when currently selected. Keep the existing empty-selection behavior to avoid clearing an album when inputs are missing.

Journal new IDs before adding to a known album. Verify membership after each batch, including successful HTTP responses. Add before removing so a failed addition leaves the previous selection available. The next run reconciles interrupted changes. Simulations leave both the journal and mappings untouched. Treat the stored album ID as authoritative. Never match a new album to an existing one by name alone. An ambiguous create without a known ID needs [operator review](../OPERATIONS.md).

## 0004 · Refresh mutable facts on each scoring pass

Phase 2B implementation choice for CACHE-01 and CACHE-02. A checksum identifies file contents. Fetch metadata and faces per candidate even on warm runs. Reuse image measurements and YOLO detections when the checksum and normalized faces match. Recompute current content and metadata inputs for each rule. This trades an extra face request on cache hits for detecting changes without always downloading a preview. Use force-rescore after changing detector weights.

Use the existing Docker example as the common default for duplicate thresholds. A parity test compares all scoring defaults. Explicit user configuration takes precedence.

## 0005 · Measure whole-frame sharpness at a common scale

Phase 2C choice for SCORE-02. Large originals and small previews gave different Laplacian responses. Use the detector's 640-pixel maximum side for whole-frame measurements. Preserve existing face and portrait crop metrics. Add two configurable, independently reported penalties for low grayscale entropy and high edge density outside detected portraits.

Use the presence of the new technical facts to invalidate older measurements once. Keep the original ranking gate, measured preferences and detector threshold. Freeze scoring inputs separately from the live evaluation to distinguish analysis drift from weight changes. See [verification](../VERIFICATION.md) for individual effects and known tradeoffs.

## 0006 · Share measurements within a pass and score each rule independently

For DATA-01, store matched labels and penalties separately from score outputs, keyed by bucket and asset. Replace candidate rows when a bucket runs. Keep shared metadata and the legacy cache for compatibility. Historical global scores cannot reconstruct previous windows.

Reuse the first metadata, faces and preview measurements for each asset in one synchronous pass. This uses memory proportional to distinct candidates and defers concurrent library edits until the next pass. Reuse a successfully loaded detector for the process. A failed initialization remains retryable. Duplicate reads happen on demand and a failed lookup uses local grouping for that pass.

## 0007 · Measure event coverage before changing selection

For SEL-02, group scored candidates per rule before duplicate suppression. Use the original EXIF capture time, then fileCreatedAt and localDateTime. Ignore upload time. Convert explicit offsets to UTC and compare floating timestamps separately. Allow a 90-minute gap and a six-hour span, inclusive. The span caps chains of consecutive photos. Unknown times remain eligible and count separately. A single dated candidate counts as one event.

These provisional thresholds need validation. They can merge nearby activities or split a long visit. No GPS, face identity, additional API calls or scoring weights are needed. Recompute ordinals each run. Compare representation against the local selection after deduplication and limiting, independently of remote writes.

For the next phase compare identical candidate sets and album sizes. Seek more represented events and fewer picks from the dominant event on concentrated examples. Check for quality regressions on independently labeled photos before changing defaults.

## 0008 · Make bounded event diversity opt-in

SEL-01 and SEL-02 share one stable score ranking. Apply diversity after deduplication and preserve the original score and components for review. Keep the existing default until independent evaluation supports a change. The provisional floor of 50 matches the default base score. A five-point drop is smaller than one default rating step. Neither value establishes photographic quality. Store the paired replacements per bucket so a dry-run can explain changes without contacting Immich again.

## 0009 · Freeze the comparison before collecting preferences

For DATA-02, use a read-only SQLite snapshot of a completed bucket and existing local preview files. Generate both selections with the same post-deduplication candidates, tie order and pick count. Retain suppressed photos in the blind questionnaire to separate upstream exclusions from selection misses. Bind the answer file to the randomized study and reject incomplete ratings. Manual events remain optional and separate from inferred groups. Keep existing browser labels from scored reports out of the blind comparison to avoid exposing prior judgements.

## 0010 · Keep stable score order after blind validation

For SEL-02, retain candidate order for equal scores, time-based event grouping and the current duplicate representative rules. YOLO subject area improved some picks in the initial window. The duplicate benefit reversed in the second window. The ranking tie rule with diversity gained one five-star pick in the second window and lost one in the third, where it also increased concentration. Two GPS variants left album membership unchanged in the windows tested. See [the three comparisons](../MOMENT_SELECTION_RESEARCH.md).

## 0011 · Preserve SQLite state before replacing a live database

Use SQLite's backup API under the scheduler's advisory lock so committed WAL pages travel with the album mappings and pending additions. Store a checksum and library label in a manifest written after validation. Restore to a new deployment for rehearsals. Replacing an existing database requires a separate preservation bundle. Image pinning and Immich membership reconciliation stay explicit steps because database restoration cannot replay or undo remote changes.

## 0012 · Publish the tested image and pin its digest on the NAS

Build and exercise one architecture per release workflow run. Keep candidate and publish permissions separate. The optional publishing job loads the tested archive, checks the configuration ID and verifies it again after pulling the pushed manifest by digest. NAS deployments use that digest through an optional Compose overlay that removes the local build definition. An explicit pull and preflight precede an operator-approved switch.
