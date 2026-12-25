# Research for moment-based photo selection

This note supports [SEL-02](REQUIREMENTS.md) and the [phase 4C evaluation](PREFERENCE_VALIDATION.md). It records public findings, exploratory measurements and comparisons across three rated windows.

## Findings from public sources

- Apple Photos Memories uses significant people, places and events to curate collections. Apple also describes a separate choice of key photo, influenced in one published example by recognizable views of a place. This suggests separating the decision to feature an event, the photos that represent it, and its cover. Apple's publications describe parts of its system. [Apple on recognizing people in Photos](https://machinelearning.apple.com/research/recognizing-people-photos) · [Apple on iconic scenes and key photos](https://machinelearning.apple.com/research/scenes-differential-privacy)
- Research on personal collections treats coverage of sub-events and personal relevance as distinct from photographic quality. A wide shot can establish where a moment happened while a group shot can show who was there. Pairwise ratings can help evaluate which image best represents a burst. [Photo selection from personal collections](https://www.iti.gr/~bmezaris/publications/hmmp%40icme2015_1_preprint.pdf) · [Photo Aesthetics Ranking with Attributes and Content Adaptation](https://arxiv.org/abs/1606.01621)
- NIMA learns a distribution of human quality or aesthetic ratings from benchmarks. Its output could serve as a generic quality feature for comparison. Personal ratings are still needed to evaluate which memories a user prefers. [NIMA](https://arxiv.org/abs/1709.05424)

## Vision signals to evaluate

| Signal | Proposed use |
| --- | --- |
| YOLOv8 boxes already computed on previews | Estimate subject prominence from the area of the largest person box relative to the preview. Keep the ratio as a measured fact. Evaluate it as a bounded preference within near-ties or within a duplicate group. |
| Existing object tags and Immich contextual search | Use corroborating cues such as a cake, food or sports equipment to diversify scenes within an event. Use GPS proximity as grouping evidence when available. [Immich search](https://docs.immich.app/features/searching/) |
| YOLO segmentation or pose | Run a separate trial if boxes prove too coarse. Segmentation can isolate the subject for sharpness measurements. Pose can provide body landmarks for framing. [Ultralytics YOLOv8 tasks](https://docs.ultralytics.com/models/yolov8/) |
| YOLO-World or image embeddings | Evaluate open-vocabulary object queries if the current labels and contextual search miss useful details. Consider image-feature similarity for scene coverage if metadata and current signals leave gaps. [YOLO-World](https://docs.ultralytics.com/models/yolo-world/) · [DINOv2](https://arxiv.org/abs/2304.07193) |

## Local exploratory check

Using cached detections from the 100 rated previews, the largest detected person box as a fraction of image area had Spearman 0.53 across the window, 0.24 among photos with a detected Immich face, and 0.30 among four- and five-star photos. Person count had Spearman −0.27 in that last subset. Photos without a YOLO person received zero for both measurements. These are exploratory associations from one window. Larger boxes may also reflect tighter crops, including cropped group photos. Generalization and the change to actual album picks remain untested.

## Evaluation plan

1. Compare time-only event groups with time plus GPS proximity and then add one visual context signal. Keep time and missing-metadata fallbacks. Measure false splits, false merges and how many annotated events the selection covers.
2. Within each set of candidates, compare the current selector with a selector that uses subject prominence for near-ties and duplicate choices. Freeze event groups, candidate cap and album size for this comparison. Rate representative pairs independently where a difference matters.
3. On a new window, compare five-star recall, one- and two-star selections, manually confirmed event coverage, and time per preview on CPU. Keep the existing golden gate as a separate regression check.

## Phase 4C.5 · Results on the rated window

Both trials used the same 100 cached previews and the reconstructed facts from the original month window. The replay matched the stored time groups, the five duplicate exclusions and the ordered picks from both policies. The window had 66 usable GPS points. Of the 58 photos with manual event codes, 28 had GPS. Four manual codes were available, so repeated event types may have combined separate occasions.

For location, keep the 90-minute default gap and six-hour maximum span. Test a new boundary when consecutive GPS-tagged captures are more than 2 km apart and at least 10 minutes apart. In the second variant also allow a gap up to three hours when consecutive points lie within 250 m. Missing GPS falls back to time. Distances are great-circle distances. The study treats each manual code as one event and evaluates unordered pairs of manually coded photos.

| Grouping | Detected events | Correct same-event pairs | False merges | False splits | Pairwise F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Time only | 32 | 89 | 22 | 353 | 0.322 |
| Time with distant-location split | 32 | 89 | 22 | 353 | 0.322 |
| Time with split and nearby-location bridge | 31 | 131 | 22 | 311 | 0.440 |

One bridge accounted for the entire measured gain. Album membership stayed the same with either policy. Each selection still represented all four manual codes. The diverse selection's detected event count moved from 19 to 18 because of the merge.

For the YOLO trial, use the largest detected person-box area divided by preview area. A missing person gets zero. Use it only after equal displayed scores and preserve existing order on a further tie. Apply the rule separately to candidate order and representatives within existing duplicate groups. The latter keeps group membership fixed. Keep original time groups and the 30-pick limit.

| YOLO rule | Standard mean stars | Standard picks rated one or two | Diverse mean stars | Diverse picks rated one or two |
| --- | ---: | ---: | ---: | ---: |
| Current | 4.00 | 1 | 4.00 | 1 |
| Ranking ties only | 4.07 | 0 | 4.00 | 1 |
| Duplicate representatives only | 4.03 | 1 | 4.03 | 1 |
| Both | 4.10 | 0 | 4.03 | 1 |

Every configuration chose nine of the 15 five-star photos. One of five duplicate representatives changed, replacing a three-star pick with a four-star pick under both policies. The ranking tie trial replaced the one-star pick with a three-star pick in the standard selection. The diverse selection instead exchanged two three-star picks. With both YOLO rules the standard selection represented 16 inferred events instead of 17 and still covered all four manual codes.

The preference and grouping results come from the same exploratory study used to identify the signals. Validate on a separate annotated window before changing defaults. The replay used cached detections and did not measure new inference. No service code or golden evaluator changed.

## Independent window · Phase 4C.5 follow-up

Evaluated a second set of 100 photos from the preceding 30-day window. Verified zero overlap in asset IDs and checksums with the first study. The same selection rules were frozen before ratings. All 100 answers matched the new study. Of these, 63 had a manual event code across four codes. There were 15 five-star photos.

| Grouping | Detected events | Correct same-event pairs | False merges | False splits | Pairwise F1 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Time only | 21 | 520 | 69 | 691 | 0.578 |
| Time with distant-location split | 21 | 520 | 69 | 691 | 0.578 |
| Time with split and nearby-location bridge | 20 | 521 | 69 | 690 | 0.579 |

One bridge accounted for the one additional correct pair. Both location variants preserved album membership in both policies.

| YOLO rule | Standard mean stars | Standard five-star picks | Diverse mean stars | Diverse five-star picks |
| --- | ---: | ---: | ---: | ---: |
| Current | 3.93 | 6 | 3.83 | 7 |
| Ranking ties only | 3.93 | 6 | 3.87 | 8 |
| Duplicate representatives only | 3.90 | 6 | 3.80 | 7 |
| Both | 3.90 | 6 | 3.83 | 8 |

All standard variants selected zero one- or two-star photos and covered three manual event codes. All diverse variants selected two one- or two-star photos and covered four codes. Ranking ties alone added one five-star pick to the diverse album in place of a four-star pick. It also increased its largest manually coded event from 23 to 25 picks. The duplicate rule changed three of eight representatives. Two changes lost one star each and one was neutral. One downgrade made it into both albums. This reverses the duplicate rule's gain in the first window.

These results support leaving the current defaults in place. The nearby-location bridge improved pair agreement in both samples, with no change to the selected photos. A larger event study with more distinct manual events would help assess its scope. Subject area merits a separate trial as a ranking tie rule with diversity enabled. The evidence for using it to choose duplicate representatives is mixed.

## Third window · YOLO ranking ties with diversity enabled

Compared two frozen 30-photo selections from a third 100-photo window. Candidate IDs and checksums did not overlap with the first two studies. Both policies used diversity and the same duplicate exclusions. The only change was the stable secondary order on person-box area for equal final scores. The user rated the 40 photos in the union of both selections. Twenty picks were shared. All 40 answers matched the new study and included an event code.

| Policy | Mean stars | Five-star picks | One- or two-star picks | Manual event codes | Largest manual group |
| --- | ---: | ---: | ---: | ---: | ---: |
| Current diversity | 4.47 | 17 | 0 | 5 | 11 |
| Diversity with YOLO ranking ties | 4.43 | 16 | 0 | 5 | 15 |

Both policies represented 11 detected events. The largest detected group grew from 9 to 10. The five-star counts are comparable at equal album size. Recall for all 100 candidates cannot be estimated from the 40 rated photos. The observed one-photo gain in the second window did not replicate. Keep the existing ranking order by default.

## Phase 4C conclusion

| Trial | Blind ratings | What the comparison showed |
| --- | ---: | --- |
| First window | 100 of 100 candidates | GPS recovered 42 same-code pairs through one merge. YOLO increased the mean rating of the standard album from 4.00 to 4.10 when used for both ranking ties and duplicate representatives. |
| Second window | 100 of 100 candidates | GPS recovered one pair. YOLO ranking ties added one five-star pick with diversity, while the largest manual group grew from 23 to 25. The duplicate rule lowered the mean for both policies. |
| Third window | 40 unique picks from two 30-photo selections | With diversity enabled, YOLO ranking ties reduced five-star picks from 17 to 16. The largest manual group grew from 11 to 15. Both selections covered the same five manual codes. |

The default remains stable score order, with candidate order resolving equal scores. Keep the existing duplicate rules and time-based grouping. Diversity remains optional. Location grouping improved pair agreement in the first two windows without changing album membership. The two YOLO experiments showed gains that did not repeat in subsequent windows.

Each window used 100 candidates from a larger library window. Candidate coverage beyond that cap remains unmeasured. The third review covered the union of both selections and supports direct comparison of pick counts and spread at 30 slots. Five-star recall across all 100 candidates cannot be inferred for that window.
