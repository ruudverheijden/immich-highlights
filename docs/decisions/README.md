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
