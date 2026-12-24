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
