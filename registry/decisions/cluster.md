# Cluster preflight — Plaksha HPC

- **Date:** 2026-12-20, about 14:56 IST
- **Checked by:** Opus orchestrator, through the `plaksha-hpc` MCP server only. No direct SSH was used.
- **Status:** read-only preflight done. A GPU smoke test is still needed (Task 3, `slurm/smoke.sh`).

## Facts verified

| Fact | Value | Source (MCP tool → command) |
|---|---|---|
| Login host | `master1` | `hpc_run` → `hostname` |
| User | `parth.rait.pg26` | `hpc_run` → `$USER` |
| Slurm associations | `general` (QOS `general,scavenger`, default `general`); `msai-ai-dl` (QOS `course`) | `hpc_usage` |
| **Account to use** | `general`. The `msai-ai-dl` course account is **off-limits** unless the user approves it | decision, see the end of this file |
| `general` QOS limits | **MaxWall 12:00:00, at most 1 GPU per user** | `hpc_run` → `sacctmgr show qos` |
| `scavenger` QOS | MaxWall 04:00:00 | same |
| `rtx` partition | DefaultTime 01:00:00, MaxTime 7-00:00:00 (capped by the QOS above) | `hpc_run` → `scontrol show partition rtx` |
| Partitions in `sinfo` | `h200`, `rtx` (default). **No `cpu` partition is listed** | `hpc_cluster_status` |
| cn01 (`h200`) | 2× `nvidia_h200_nvl`, mixed state | `hpc_cluster_status` |
| cn02 (`rtx`) | `gpu:2g.48gb:2`, mixed state | same |
| cn03 (`rtx`) | `gpu:rtx6000pro:1` (whole card), mixed state | same |
| cn04 (`rtx`) | `gpu:2g.48gb:2`, **down\*** | same |
| **The `1g.24gb` slice** | **Offered by no node.** 8 jobs from other users sit in the queue waiting for it. The guide's table (4× 24 GB slices on cn03) is out of date | `hpc_cluster_status` compared with `hpc_guide("GPU")` |
| Python module | listed as `python/3.15.5`, but `python3 --version` reports **3.13.5** (the name and the interpreter disagree) | `hpc_run` → `module -t avail python`, `python3 --version` |
| PyTorch | `2.13.0+cu130`, CUDA 13.0, loaded from `/opt/ohpc/pub/apps/python/3.13.5/lib/python3.13/site-packages/torch/` | `hpc_run` → `python3 -c "import torch; ..."` |
| NumPy | 2.5.1 | same |
| SciPy | **absent** (`ModuleNotFoundError`) | same |
| `/home` quota | 9.719 GB used of 20 GB (hard limit 21 GB); **146,327 of 200,000 files**, so about **53,600 files left** | `hpc_usage` |
| `/scratch` | 223 TB filesystem, 14% used; 302 GB is already the user's own data in `/scratch/parth.rait.pg26` | `hpc_usage`, `df -h /scratch` |
| Scratch policy | Not backed up; **purged without warning** | `hpc_guide("Storage")` |
| Our running jobs | none | `hpc_jobs` |

## Not yet verified (needs the GPU smoke job)

- GPU driver version and `nvidia-smi -L` output on cn02
- `torch.cuda.is_available()` inside a `2g.48gb` allocation
- How long the queue takes to start a `2g.48gb` job (both slices on cn02 were busy, and 2 jobs were waiting)

## Rules this sets for every job

1. **Never use the MCP default `preset="rtx24"`.** It asks for `1g.24gb`, which no node has, so the job would wait forever. Always pass a full `script` with explicit `#SBATCH` lines:
   - GPU: `--account=general --partition=rtx --gres=gpu:2g.48gb:1`
   - CPU: `--account=general --partition=rtx`, with no `--gres`
2. Only **one GPU job at a time** (QOS limit). Every GPU job must checkpoint, because the walltime cap is 12 h (this matters for Task 13).
3. Every job's `workdir` is `~/skin-triage-run/` on the cluster, so `logs/` and `jobs/` don't collect in `$HOME`.
4. Keep the pip, Hugging Face and Torch caches under `/scratch/$USER/triage/cache`. They must never count against the `/home` file quota.
5. **Never touch** these existing items: `~/envs/{aftershock,dl,parc-full}`, the `~/f1*`, `~/p5*` and other project folders, and existing data in `/scratch/$USER`.
6. Do not install anything on the login node beyond a few seconds of work. Installs run in a CPU job.

## Differences from plan.md §2.4

| plan.md | Now | Consequence |
|---|---|---|
| Python 3.13.5, PyTorch 2.13.0, CUDA 13.0 | Confirmed (the module *name* says 3.15.5) | None. The interpreter is pinned by module path |
| GPU `2g.48gb` | Confirmed, but only 2 slices are online (cn04 is down) | Expect queueing |
| `/home` about 10 GB and 54k files left | Confirmed: 10.3 GB and 53.6k files | T3.4's limit of 30k files for the environment stands |
| Not in the plan | `general` QOS: 12 h and 1 GPU | Task 10/13 jobs must be split up and resumable |

## Pending decision

- Using the `msai-ai-dl` / `course` account: **not used** unless the user says so in writing.
