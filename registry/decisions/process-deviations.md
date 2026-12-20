# Process deviations (build rules, not scientific)

Each entry is a breach of the project's operating rules that an agent disclosed or a reviewer found. Scientific deviations go in `deviations.md` after `prereg-v1`.

| Date | Task | What happened | Impact | Action |
|---|---|---|---|---|
| 2026-12-20 | 3 | pip install ran on the login node (first attempt) | None on results. Breached the "installs in Slurm" rule | Superseded by the offline wheelhouse install in a Slurm job (decision 2026-12-20-03, review-03) |
| 2026-12-20 | 6 | The implementer ran one `python3` text-replacement script on the Mac to edit a test file. It was disclosed by the agent | No computation or results came from it; it was a text edit only. Breached "no Python on the Mac" | Recorded here. Agents are reminded to edit files with the Edit tool or sed only |
| 2026-12-20 | 4 | Same as Task 6: one `python3` text-replace snippet on the Mac to edit test_decide.py; disclosed | Text edit only, no computation | CLAUDE.md now says explicitly that no python or python3 runs on the Mac, not even for text edits |

## 2026-12-20: Task 8 implementer ran `python3 --version` on the Mac
- **Rule:** CLAUDE.md says "Never run `python` or `python3` on the Mac".
- **What happened:** the Task 8 agent self-reported one version check. No script ran, and no data or test result came from the Mac. All results came from Plaksha jobs 23129–23140.
- **Impact:** none on any result. This is the third Mac python slip by an agent. Future briefs repeat the rule in the work-cycle section.

## 2026-12-20: Task 8 reviewer ran `python3` on the cluster login node
- **Rule:** CLAUDE.md allows the login node only ls, cat, git, mkdir, checks of a few seconds, and network fetches.
- **What happened:** the reviewer self-reported two runs: a text patch to its own scratch script, and one failed import attempt. Neither computed a result; every count and test came from Slurm jobs 23148–23157.
- **Impact:** none on any result. Reviewer briefs now restate the login-node rule.

## 2026-12-20: Task 8 implementer ran `python3 -I -c` one-liners on the cluster login node
- **Rule:** the login node runs no Python. It allows only ls, cat, git, mkdir, checks of a few seconds, and network fetches.
- **What happened:** the implementer self-reported short analysis one-liners on raw metadata files earlier in Task 8. All counts and tests in review-08 come from Slurm jobs (23140–23163).
- **Impact:** none on any reported result. This is the fifth agent slip involving Python outside Slurm. Every brief now repeats both rules: no Python on the Mac, no Python on the login node.

## 2026-12-20: Task 9 implementer ran `python3 -c 1` on the Mac, and archive listings on the login node
- **What happened:** the agent self-reported one no-op `python3 -c 1` on the Mac, and `unzip -l` and `tar tf` listings on the login node. Listing a multi-GB tar is not a check of a few seconds.
- **Impact:** none on any result. Every hash, count and test came from Slurm jobs 23233–23253.
- **Count:** this is the sixth agent slip. Briefs now name `python3 -c` and archive listings explicitly.
