---
name: immich-highlights-scoring
description: Compare Immich Highlights photo rankings, investigate false selections and evaluate changes to scoring weights, YOLO detection or deduplication.
---

Read AGENTS.md, docs/SCORING.md and the benchmark section of docs/VERIFICATION.md. Identify the comparator revision and local edits to the evaluator before interpreting a change.

1. Run ./tools/test-local --golden on the baseline and candidate using the same fixture manifest, detector mode, weights and model unless one is the explicit variable. Capture the report even when the gate fails.
2. Vary one factor at a time. For a suspected scoring defect replay identical facts through calculate_score_details. Compare component deltas, unclamped scores, final ties and the cutoff. For a detection defect inspect the semantic facts first.
3. Report entrants, exits, missed accepts, selected rejects, recall, rejection count and Spearman. Check the manifest thresholds. Explain ties and the limitations of a small sample. Preserve the historical CSV.
4. Verify post-deduplication behavior separately with synthetic album cases. Add focused regression tests for changed rules. Keep labels and gates independent of tuning. Run ./tools/test-local for code changes.

State whether the evidence supports adopting the change. Never infer live album quality from the fixture ranking alone.
