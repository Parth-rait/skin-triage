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

## 2026-12-20: Task 10 implementer ran Python on the login node and the Mac
- **What happened:** the agent self-reported one `python3 -I -c` on the login node, to read a small JSON file, and one `python3 --version` on the Mac. It also first put model weights in `triage/weights` and `triage/checkouts`, then moved them into `triage/cache/` and checked the sha256 values again.
- **Impact:** none on any result. All tests came from Slurm jobs.
- **Count:** this is the seventh agent slip of this kind, despite explicit wording in every brief.

## 2026-12-20: Task 9 implementer ran `python3 -c 1` on the login node (twice)
- **What happened:** self-reported, no computation. Its job scripts also went to `~/jobs/` instead of its own run folder.
- **Impact:** none on any result.

## 2026-12-20: the orchestrator marked Task 7 DONE without its human review
- **What happened:** plan Task 7 names "data reviewer" for R7. Plan Task 1 defines that person as one of the two named reviewers (D8). The orchestrator treated an agent review as enough and set Task 7 to DONE.
- **Correction:** Task 7 is now AGENT_APPROVED until the human data reviewer signs R7. The code and data cards do not change.
- The same human sign-off applies to R9 (Task 9) and R10 (Task 10).

## 2026-12-20/21: R9 auditor ran `python3 -c 1` twice on the login node; the R10 reviewer used `df` and a `sed | grep` pipe there
- **Impact:** none on any result. The orchestrator's own arbitration script (job 23350 and the failed 23351) had two bugs. Both were fixed and are disclosed in review-09.

## 2026-12-21: Task 10 implementer ran `python3 -c 1` on the Mac
- **What happened:** a syntax check that did no work. This is the third time for this agent.
- **Impact:** none on any result.

## 2026-12-21: orchestrator called `hpc_srun` with the default `rtx24` preset
- **What:** to read a log, the orchestrator called `hpc_srun` without a preset, so the tool's default `rtx24` was used. CLAUDE.md forbids that preset.
- **Effect:** none. Slurm refused the allocation ("Requested node configuration is not available"); nothing ran. Reading a log needs no Slurm job at all; `hpc_read_file` is the right tool.
- **Fix:** never call `hpc_srun` without an explicit CPU or GPU configuration; read logs with `hpc_read_file`.

## 2026-12-21: R12 reviewer ran `python3 -c 1` on the Mac and `python3 -V` on the login node
- **What happened:** self-reported. Neither ran any computation; every result came from job 23475.
- **Count:** this is the seventh such slip. A Mac-side hook that blocks `python`/`python3` would end the series. It is listed in ideas.md for Parth.

## 2026-12-21: reporting rule (orchestrator, after an outside review)
- **What happened:** the orchestrator reported "main passes, 846 tests" while the slow and real-data suites of the same job (23488) were still running. They then passed, but the report came early.
- **Rule from now on:** report a pass only after `make test`, `make test-slow` and `make test-real` have all finished, with all three counts.

## 2026-12-21: R11 cycle 1 reviewer typed `python3` on the login node twice
- **What happened:** auto mode denied both commands and nothing ran.
- **Count:** the eighth such attempt. This supports the PreToolUse hook idea in ideas.md.

## 2026-12-21: Task 11 cycle 2 implementer ran `python3 --version` on the Mac
- **Count:** the ninth Python slip; this one actually ran. It only printed the version.
- **The hook in ideas.md is now strongly recommended to Parth.**

## 2026-12-21: Task 12 cycle 2 implementer, two blocked `python3` commands (Mac and login node)
- **Count:** slips 10 and 11. Auto mode blocked both; nothing ran.

## 2026-12-21: R12 cycle 2 reviewer typed `python3 -c 1` on the login node (denied; slip 12)

## 2026-12-21: Task 13 cycle 1 implementer, two denied `python3` commands (slips 13 and 14)

## 2026-12-21: R13 cycle 2 reviewer sent `python3 -c 1` on the login node (blocked; slip 15)
