# 2026-12-20-03 Network fetches run on the login node; everything else runs in Slurm

Decided by: Opus orchestrator, after R3 finding 1. Evidence: job 23050 showed that compute nodes cannot resolve pypi.org or download.pytorch.org. Login-node internet was verified by `hpc_run` curl returning HTTP 200 (smoke test, 2026-12-20).

**Rule.**
- Only *network fetches* may run on the login node (`hpc_run`): `pip download` into a wheelhouse, dataset downloads, model-weight downloads, and `git clone`. They write only to `/scratch/$USER/triage/{wheels,raw,cache}`, run at low priority (`nice -n 19`, plus `ionice -c3` if available), and long fetches run in the background with a log file.
- **Installing, unpacking, decoding, hashing large files, tests, data processing and model work all run in Slurm jobs.**
  - The environment is built in a CPU job with `pip install --no-index --find-links /scratch/$USER/triage/wheels`.
  - Exception: the sha256 of each downloaded archive may be computed in the same login-node fetch step, because the hash is part of the download's atomic verify-then-move.
- The pip install already made on the login node on 2026-12-20 (Task 3, first attempt) is recorded as a one-off deviation. The environment will be rebuilt under this rule.

This replaces the "no pip install on the login node" line in CLAUDE.md with the more precise rule above.
