# Scoring and ranking experiments

[ScoringConfig](../src/scoring_engine.py) defines built-in weights. [scoring.toml.example](../scoring.toml.example) supplies the Docker configuration. Record the actual file or defaults used. Phase 2B aligned the built-in thresholds with the packaged configuration. The historical audit records the earlier difference.

The engine adds configured components to the base score, retains the raw sum and clamps the displayed score to 0–100. Inspect raw values when scores saturate. A face, a YOLO person detection and an Immich rating are distinct facts. High sharpness and large-image bonuses require a detected person. Without one, the portrait bonus is capped at four points. A small or blurry photo still receives its normal penalty. Pass person_present by keyword to the helpers.

## How whole-frame measurements affect ranking

Use an 8-bit grayscale copy reduced proportionally to a maximum side of 640 pixels. Smaller images are never enlarged. Measure Laplacian variance, histogram entropy and Canny edge density on this copy. Keep original preview dimensions, pHash, face crops and subject/background measurements independent.

| Component | Default behavior for a photo without detected people or faces |
| --- | --- |
| low_entropy | Subtract 8 below 6 bits of grayscale entropy. Limited-tone graphics can otherwise earn high contrast scores. |
| high_edge_density | Subtract 5 when over 20% of pixels are edges using Canny thresholds 80 and 160. Repeated detail can otherwise look like a sharp subject. |

The penalties can combine. Set either weight to zero to disable it. Mist, snow, minimalist compositions and busy scenery can trigger these heuristics. The [phase 2C comparison](golden-phase2c.csv) is a tuning result on the original fixtures. Generalization to a personal library remains unverified. In particular, the dog portrait shares the cutoff score with five other fixtures. Its selection depends on input order.

Smart search ranks matches within a query. Preserve every label for review. Choose the lowest rank number across matching filters and bound that single penalty by content_filter_min_penalty. Discard matches outside the original candidate set even when the context widens.

## Comparison protocol

1. Identify both revisions, local edits, model digest, confidence, preview source, manifest and config. Compare identical fixtures. Use the same detector mode on both sides when evaluating weights.
2. Run `./tools/test-local --golden` before and after the change. For an explicit config supply `--scoring-config scoring.toml.example`. The built-in defaults apply without that option.
3. Record top selections, moved fixtures, false inclusions, missed accepts and ties. Compare the component breakdown for surprising changes. Test equal scores with permuted order.
4. Exercise duplicate grouping separately. The evaluator reports pHash groups after selecting its top results. The service deduplicates before selection.
5. Keep the [historical CSV](golden-baseline.csv) immutable. Append the new comparison to [verification](VERIFICATION.md) and identify any changed fixture or label. Use separate holdout examples before adopting a preference learned from this set.

| Metric | Interpretation |
| --- | --- |
| Accept recall | Selected accepted fixtures divided by all accepted fixtures |
| Reject leakage | Number of selected fixtures marked reject |
| Spearman | Agreement between personal and computed ranks, with averaged tied ranks. Informational |

The [manifest](../tests/golden_images/manifest.toml) owns the thresholds. At phase 0 the top ten required three of four accepts and allowed one reject. A one-photo change moves recall by 25 percentage points. Preserve the thresholds while diagnosing failures.

## Optional event diversity

The [selector](../src/selection.py) starts from stable descending score order after duplicate suppression. With diversity enabled, inspect remaining candidates in rank order. Only consider an unrepresented known event above or at the configured floor. Among represented events with multiple picks, consider each last-ranked member within the configured drop. Choose the largest eligible group, breaking ties by the lowest-ranked member. Each swap introduces one new event and preserves the best representative of every existing event. Unassigned photos keep their membership. Stop when no swap can meet the limits.

The floor applies to incoming photos only. The loss limit applies per swap and total loss can accumulate. This greedy policy prioritizes coverage over minimizing total loss. A second photo from an already represented event cannot enter through this rule. The review reconstructs the baseline from swaps, so both policies use the same candidates and album size.
