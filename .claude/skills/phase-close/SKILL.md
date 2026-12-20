---
name: phase-close
description: Close a plan.md phase only on evidence.
---
Write `reports/phase_closures/phase-N.md` containing: the tasks and commits, review files, test results from the merged main, HPC job IDs and resources used, storage used, human approvals (or that they are missing), open limitations, and any critical or high issues. Refuse to close the phase if any task is not DONE, any review is not APPROVED, a required human approval is missing, or a critical or high issue is open. Then update the status board in plan.md section 0.3.
