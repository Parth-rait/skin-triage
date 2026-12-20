---
name: next-task
description: Find the next ready tasks in plan.md and assign them.
---
1. Read plan.md section 0.3 and the task ledger `registry/tasks.yaml`, and list `registry/decisions/review-*.md`.
2. Run `python tools/taskctl.py ready` on Plaksha. It lists tasks whose dependencies are DONE and that nobody has claimed.
3. If a task needs a person (access, approval, supervisor), set it to BLOCKED_HUMAN, say exactly what is needed, and skip it.
4. Run at most 3 implementers at once, each in its own worktree. Agree on shared interfaces before starting tasks in parallel. No two tasks may own the same file.
5. Record the claim in `registry/tasks.yaml`: owner, branch, files, state CLAIMED.
