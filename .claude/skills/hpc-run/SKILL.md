---
name: hpc-run
description: Run tests or a job on Plaksha the project way.
---
1. Upload the worktree: `hpc_upload(local=<worktree>, remote=~/skin-triage-run/<branch>)`. Do not upload `.git` objects you don't need. A `git bundle` is fine.
2. Submit a job with a full `script`, never the default preset:
   ```
   #!/bin/bash
   #SBATCH --account=general --partition=rtx
   #SBATCH --cpus-per-task=4 --mem=8G --time=00:20:00
   #SBATCH --job-name=<task>-<what> --output=%x-%j.out --error=%x-%j.err
   module load python
   source ~/envs/triage/bin/activate
   export PIP_CACHE_DIR=/scratch/$USER/triage/cache/pip HF_HOME=/scratch/$USER/triage/cache/hf TORCH_HOME=/scratch/$USER/triage/cache/torch
   cd ~/skin-triage-run/<branch> && python -m pytest -q 2>&1 | tee pytest.log
   ```
   For a GPU add `#SBATCH --gres=gpu:2g.48gb:1`. Only one GPU job at a time.
3. Set `workdir` to `~/skin-triage-run/<branch>`. Wait with `hpc_job_info`, then read `hpc_job_logs`.
4. Report the job ID, node, exit code, the pass/fail summary line exactly as printed, and the log path.
