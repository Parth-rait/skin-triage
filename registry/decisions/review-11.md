# Review 11: Task 11, quality gate

## Implementation (ac91424, branch worktree-agent-ad4b06645c83d0f4a): code ready for review; gate not ready for use
- Files: `src/triage/scoring/gate.py`, `configs/gate.yaml`, `tests/scoring/test_gate.py`, `slurm/gate.sh`.
- **Implementer jobs** (CPU; logs in `~/skin-triage-run/task-11-gate/logs/`):
  - 23426 red: 22 failed, 1 passed, 2 skipped. FAILED 1:0, as expected.
  - 23428 green: 23 passed, 2 skipped.
  - 23429 ISIC train fit: tar checksum checked, 17,570 train images, 0 failures, 7,761 non-train rows never decoded.
  - 23444 fresh clone: make test 869 passed, 4 skipped, 18 deselected; 146 tracked files clean.
- **Fitted on ISIC train** (cluster file `isic2019_train_fit.json`): short side ≥ 450 px; blur ≥ 3.83; black share ≤ 0.398; white share ≤ 0.00042. Joint rejection 2.9%.
- **Pending:**
  - the clinical reference (no Fitzpatrick17k images yet);
  - the ISIC scope reference (DINOv2 ISIC features were not ready when the fit ran; they are now);
  - T11.3 (photo source needs Parth's approval) and T11.5;
  - the cut-off method questions in provisional decision 15.
- **Rule notes from the implementer:** a `tar -tf | head` listing of the 9.7 GB tar on the login node; background `sleep` on the Mac while waiting. Nothing downloaded; no GPU used.
- Sent to `safety-reviewer` for R11 on the code. The fitted values will be re-reviewed once decision 15 is settled.
