# Decision 2026-12-20-12: working copies go on /scratch, logs stay in /home

Decided by: Opus orchestrator. Operations only; no scientific definition changes.

- **What happened:** on 20 December the `/home` limit of 200,000 files was reached. Job 23315 failed at once (exit 0:53) and later uploads failed with `OSError: Failure`. The Task 10 implementer's own clones and mutant copies had used the last free files. It removed its non-log files under `~/skin-triage-run/task10/runs/`.
- **After the cleanup (19:10):** 186,832 files used. This project holds about 41,000: 23,650 in `~/skin-triage-run` and 17,057 in `~/envs/triage`. The rest belongs to other work and is never touched.

**Rule from now on**
1. Fresh clones, mutant copies and test scratch go in `/scratch/$USER/triage/run/<branch>/`. They can be rebuilt from git, so losing them does no harm.
2. `~/skin-triage-run/<branch>/` keeps only job scripts, logs and small results.
3. An agent deletes its own clones and mutant copies when its job is finished, and keeps every log.
4. Before a job that writes more than 1,000 files to `/home`, check `hpc_usage`. Stop and report if fewer than 5,000 files are free.
5. Clones left in `/home` by closed tasks are removed when those tasks are merged. Logs cited in review records stay where they are.
