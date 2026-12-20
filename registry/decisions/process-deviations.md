# Process deviations (build rules, not scientific)

Each entry is a breach of the project's operating rules that an agent disclosed or a reviewer found. Scientific deviations go in `deviations.md` after `prereg-v1`.

| Date | Task | What happened | Impact | Action |
|---|---|---|---|---|
| 2026-12-20 | 3 | pip install ran on the login node (first attempt) | None on results. Breached the "installs in Slurm" rule | Superseded by the offline wheelhouse install in a Slurm job (decision 2026-12-20-03, review-03) |
| 2026-12-20 | 6 | The implementer ran one `python3` text-replacement script on the Mac to edit a test file. It was disclosed by the agent | No computation or results came from it; it was a text edit only. Breached "no Python on the Mac" | Recorded here. Agents are reminded to edit files with the Edit tool or sed only |
