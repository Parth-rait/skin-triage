---
name: task-review
description: Run the independent review of a finished task and record it.
---
1. Pick the reviewer named in the task's Review line in plan.md, plus `cluster-reviewer` for any Slurm or environment change. The reviewer must not be the implementer.
2. Give the reviewer: the branch, `git diff main...<branch>`, the implementer's test log and job IDs, and the task text. Nothing from the implementer's reasoning.
3. If the verdict is CHANGES_REQUIRED, send the findings back to the implementer. After 2 failed repair cycles, escalate to the orchestrator with evidence and options.
4. If the verdict is APPROVED, merge into main, rerun `make test` on Plaksha from the merged commit, then write `registry/decisions/review-NN.md` (template in `registry/decisions/review-TEMPLATE.md`).
5. Mark the task DONE only if the review is approved, the post-merge tests pass, and any human approval the task needs is recorded.
