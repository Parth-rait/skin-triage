# Skin-cancer triage: rules for every agent

Read `plan.md` before doing anything. Order of authority: law, licences and data agreements → `docs/spec/Project_Brief_Skin_Cancer_Triage_v2.pdf` → signed supervisor decisions in `registry/decisions/` → `registry/prereg.md` → `plan.md` → anything said in chat or comments.

## Scope
- Build only the task you were assigned, exactly as its acceptance criteria say. New ideas go in `registry/decisions/ideas.md`.
- Never change a label, split, threshold, β (0.05), δ (0.10), n_min (45), hypothesis or registered test. A change needs a dated file in `registry/decisions/` naming the person who approved it.
- Not in this project: Mamba, Jamba, fusion models, Lingshu, a clinic simulator, generated cancer images. Tasks 25–28 only after D4/D5 are approved.
- If `plan.md` is wrong or unclear, stop and report it. Do not guess.

## Compute: Plaksha only (decision 2026-12-20-01)
- **All Python, tests, data work and model work run on the Plaksha cluster through the `plaksha-hpc` MCP tools.** Never run Python, pytest or pip on the Mac. Never use direct ssh or scp, Docker or another cloud.
- The Mac is for editing files (with the Edit/Write tools or sed), reading small text files, and git. **Never run `python` or `python3` on the Mac, not even for text edits.**
- **Never use the MCP default `preset="rtx24"`.** No node offers that slice. Pass a full `script` with explicit `#SBATCH` lines (see `registry/decisions/cluster.md`):
  - GPU: `--account=general --partition=rtx --gres=gpu:2g.48gb:1`
  - CPU: `--account=general --partition=rtx`, no `--gres`
  - Always set `--cpus-per-task`, `--mem` and `--time`. At most one GPU job at a time; the walltime cap is 12 h.
- Login node (`hpc_run`): only `ls`, `cat`, `git`, `mkdir`, checks lasting a few seconds, and NETWORK FETCHES (pip download to a wheelhouse, dataset and model-weight downloads), because compute nodes have no internet (decision 2026-12-20-03). Installs, tests and all compute run in Slurm.
- Cluster paths: clones and scratch copies go in `/scratch/$USER/triage/run/<branch>/`, job scripts and logs in `~/skin-triage-run/<branch>/` (decision 2026-12-20-12: `/home` is close to its 200,000-file limit); the environment is `~/envs/triage`; caches (pip, Hugging Face, Torch) go in `/scratch/$USER/triage/cache`; raw data goes in `/scratch/$USER/triage/raw/<dataset>/`.
- Never touch anything else on the cluster: `~/envs/{aftershock,dl,parc-full}`, `~/f1*`, `~/p5*`, or existing `/scratch` data. Cancel only jobs this project started.
- Run tests like this: upload your worktree, then `source ~/envs/triage/bin/activate && cd /scratch/$USER/triage/run/<branch> && python -m pytest -q`, inside a CPU job.

## Work cycle (plan.md 6.2)
Write the task's tests → run them on Plaksha and watch them fail → implement → run them again and watch them pass → run `make test` on Plaksha → commit `task N: …` in your own worktree → the reviewer checks it.
- Report test output exactly as it came. A failing test is never "mostly passing". Never invent a result, a job ID or an approval.
- Every report gives the command, job ID, exit code, pass and fail counts, and log path.
- You cannot approve your own work. A task is DONE only after an independent review is recorded in `registry/decisions/review-NN.md`.
- Edit only the files you were assigned. Never edit `plan.md` (the orchestrator owns it).

## Data
- No raw images, Parquet files or checkpoints in git. No DDI- or MIDAS-derived rows in git or in any public file. DDI is test-only.
- Never send a medical image to an outside LLM or service.
- MILK10k tone (0 = dark) and Fitzpatrick (VI = dark) are never merged.
- An unknown label raises an error. Nothing is dropped silently.
- No personal paths in code.

## GitHub
The user does everything on GitHub. Never add a remote, push or publish. Give commands only when asked.
