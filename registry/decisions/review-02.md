# Review 02: Task 2, Repository

| Field | Value |
|---|---|
| Implementer (agent / model) | task-implementer role, general-purpose subagent, Haiku (`claude-haiku-5-5`, self-reported) |
| Reviewer (agent / model) | `code-reviewer`, Haiku. Independent context; it did not write the code |
| Human reviewer | Not required for R2 (plan: `/code-review`) |
| Branch / merge commit | `worktree-agent-ad7a002ba4cd5384b`: 1b962c1 → 2fb869d → e62c521 → c5d738a. Merged into main as **f25842b** |
| Files changed | pyproject.toml, Makefile, README.md, configs/study.yaml, .github/workflows/ci.yml, src/triage/{__init__,config,records}.py, the package markers, tools/check_tracked.py, tests/test_{config,records,repo_hygiene}.py |
| Tests run | Plaksha CPU jobs (rtx partition, cn02). Failing-first stub run: job 23053, "40 failed, 1 skipped". Final implementer runs: 23072 (worktree) and 23073 (fresh clone), "114 passed". Reviewer's fresh clone: 23075, "114 passed in 0.35s"; check_tracked "45 tracked files, no violations"; EXIT=0 |
| Post-merge regression | job 23076, see the end of this file |
| Verdict | **APPROVED by the orchestrator after escalation.** See the ruling below |

## Review history
- **Cycle 0, CHANGES_REQUIRED (job 23057).** Found 4 high and 4 medium issues: exemptions for docs/ and docs/spec/ that were too broad, case-sensitive registry checks, missing extensions, Decision fields with defaults and no finiteness check, and a branch based on the old .gitignore.
- **Cycle 1, CHANGES_REQUIRED (jobs 23061, 23062).** Raw-path versus normalised-path sniffing was bypassable with a trailing space, a tab or a backslash. Binary formats renamed to .txt still passed.
- **Cycle 2, CHANGES_REQUIRED (job 23068).** The check became an allowlist. Remaining gaps: base64-embedded images, homoglyph and zero-width paths, and PDFs allowed anywhere.
- **Escalation.** After two normal cycles the orchestrator set the threat model in decision `2026-12-20-02` and authorised one final narrow cycle.
- **Final verification (job 23075).** Items (a), (c), (d) and (e) pass. On (b) the reviewer asked for a threshold below 2,000 characters.

## Orchestrator ruling on the last open item
The implementation matches the decided rule (a base64 run of 2,000 characters or more). The reviewer's 64-character proposal is **rejected** for two reasons:
1. Every SHA-256 line in `registry/checksums/` is a 64-character run of the base64 alphabet, so it would fail.
2. A small image deliberately embedded as base64 is obfuscation, which decision `2026-12-20-02` places outside T2.4.

This is recorded as a limitation, not hidden.

## Remaining limitations
- A deliberately base64-embedded image shorter than 2,000 characters (about 1.5 KB) is not detected.
- No check of content against DDI/MIDAS row IDs → Task 9.
- No scan of git history → Task 24.
- Images inside PDFs are not inspected → R14 and R23.
- GitHub CI has not run (no remote; the user owns GitHub). A fresh clone passing `make test` on Plaksha stands in for it (decision `2026-12-20-01`).
- In the stub run, "1 skipped" could not be reproduced. The current suite has no skip markers, and the reviewer's `-rs` run showed 0 skips.

## Post-merge regression
Job **23076** (CPU, rtx, cn02, ExitCode 0:0), a fresh clone of main at f25842b from a git bundle. Log: `~/skin-triage-run/main/slurm-23076.out`.
`114 passed in 0.41s`, then `check_tracked: 47 tracked files, no violations`, then `EXIT=0`.

**Task 2 status: DONE.** "A fresh clone passes `make test`" is met on Plaksha. The GitHub CI run stays **BLOCKED_HUMAN** until the user adds a remote (decision 2026-12-20-01).
