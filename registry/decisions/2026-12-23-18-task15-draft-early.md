# Decision 2026-12-23-18: Task 15 is drafted before Task 11 is finished

Decided by: Opus orchestrator. This changes the schedule only; no scientific definition changes.

- **The plan's rule:** Task 15 needs Tasks 4 to 6, 9 to 14 and the supervisor. Task 11 waits for the Fitzpatrick17k-C images and decision 15, both outside the agents' control.
- **Allowed now:** `src/triage/study/lock.py` with tests T15.1 and T15.2; the H2 direction check (out-of-fold miss rates on ISIC `train`, combined with PAD-UFES-20 cancer COUNTS); the H1 power recomputation from final counts and ISIC miss rates; a completed DRAFT of `registry/prereg.md`.
- **Not allowed:** reading, computing or printing anything from MILK10k or PAD-UFES-20 scores; creating the tag `prereg-v1`, in this repository or in a clone that could be mistaken for it (tests use throwaway repositories); removing the word DRAFT; uploading anything; filling in a decision that belongs to the supervisor.
- Every open decision appears in the draft as OPEN, with its options, the proposal and what changes under each.
- Tagging still needs Tasks 11 and 14 finished, decisions signed with dates, and the statistics reviewer.
