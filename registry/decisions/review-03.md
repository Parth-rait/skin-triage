# Review 03: Task 3, Cluster environment

| Field | Value |
|---|---|
| Implementer (agent / model) | hpc-engineer role, general-purpose subagent, Haiku (self-reported `claude-haiku-5-5`) |
| Reviewer (agent / model) | `cluster-reviewer`, Haiku, independent context |
| Human reviewer | R3 asks for the data and code reviewer, who is **not yet named** (Task 1, D8). Pending |
| Branch / merge commit | `worktree-agent-ac905a9e42d7d52ea`: 2c3d6de → e587730 → 00fe3b2 → 4e4f1ab. Merged into main as **46d65ec** |
| Files | env/{setup_cluster.sh, fetch_wheels.sh, requirements-cluster.txt, constraints.txt, freeze.txt, test_setup_guard.sh}, slurm/{install_env.sh, smoke.sh, smoke_test.py}, registry/decisions/cluster.md (Task 3 sections) |
| Verdict | **APPROVED pending GPU.** The environment part is approved. T3.1–T3.3 have not run |

## Evidence
- **Environment:** `~/envs/triage`, built with `--system-site-packages` on top of `module load python` (Python 3.13.5, torch 2.13.0+cu130 at `/opt/ohpc/...`).
- **Pins:** 45 exact `==` pins. torchvision **0.28.0+cu130** was chosen because its wheel METADATA has `Requires-Dist: torch==2.13.0`. 0.27.1 requires 2.12.1 and 0.29.x require 2.14 or later.
- **Offline rebuild:** a wheelhouse at `/scratch/$USER/triage/wheels` (45 wheels, 185 MB, fetched on the login node under decision 2026-12-20-03). Install job **23074** ran offline into `/scratch/$USER/triage/envtest/triage`. Its `pip freeze --local` is **identical** to the live env (reviewer job 23077, diff rc 0). A rerun is idempotent.
- **T3.2 (CPU):** `torch.__file__` is under `/opt/ohpc/`. No `torch` or `nvidia-*` in the venv site-packages. `pip check` is clean. Jobs 23052, 23069 and 23077.
- **T3.3 (CPU only):** efficientnet_b3 forward and backward runs on CPU (job 23069). On GPU: **not run**.
- **T3.4:** 16,984 to 17,017 files, under the 30,000 limit.
- **ENV_DIR guard:** only `~/envs/triage`, or one level under `/scratch/$USER/triage/envtest/`. Non-empty non-venv directories are refused. Implementer test job 23083 and reviewer bypass job 23087 refused every attack: symlinks, `..`, wheels, raw, cache, other envs.
- The other envs (`aftershock`, `dl`, `parc-full`) were not modified.

## Review cycles
1. Login-node pip install, no rebuild-from-nothing inside Slurm, unpinned versions, hard-coded python3.13 → fixed. Decision 2026-12-20-03.
2. No ENV_DIR guard → fixed.
3. Guard accepted any directory under `/scratch/.../triage` → final narrow fix, authorised by the orchestrator. Approved.

## Open
- **GPU smoke job 23054** (`gpu:2g.48gb:1`) has been PENDING (Resources) since 15:12. The scheduler estimated a 22:27 start. T3.1 (CUDA available), T3.2 on GPU, T3.3 on GPU and the torchvision `nms` check stay **NOT RUN** until it completes. Task 3 is not DONE until then.
- Deviation: the first install, on 2026-12-20, ran pip on the login node. It is superseded by the offline procedure above.
- Human R3 (the data and code reviewer) is pending, because D8 is not yet decided.

## Post-merge regression
Job **23089** (CPU, rtx), a fresh clone of main at 46d65ec. Log: `~/skin-triage-run/main/logs/main-regress-46d65ec-23089.out`.
`114 passed in 0.47s`, `check_tracked: 57 tracked files, no violations`, `EXIT=0`. Guard test: `FAILURES=0`, `GUARD TEST OK`. (make printed a clock-skew warning; this is harmless.)

## GPU smoke test ran (job 23054, 20 December 2026)
- COMPLETED 0:0, started 19:35:07 on cn02, 9 s, time limit 10 min, peak memory 1.3 GB. Log: `~/skin-triage-run/logs/triage-smoke-23054.out` (sha256 `178c7a5b…e487f6f`).
- GPU: NVIDIA RTX PRO 6000 Blackwell Server Edition, MIG 2g.48gb slice. Driver 610.43.02.
- **T3.1 PASS:** CUDA available, torch 2.13.0+cu130.
- **T3.2 PASS:** torch loads from `/opt/ohpc/`, inside the GPU job.
- **T3.3 PASS:** EfficientNet-B3 forward and backward on the GPU, all gradients finite.
- **T3.4 PASS:** 17,057 files, limit 30,000.
- **torchvision `nms` on the GPU: PASS.**
- Agent status: **APPROVED**; the "pending GPU" condition is met. The human data and code reviewer (D8) must still sign R3, so Task 3 is not DONE.
