# Decision 2026-12-24-21: target score files are closed until registration

Decided by: Opus orchestrator. A protective step; no file content changed, and it is reversible.

- **What:** read permission removed (`chmod 000`) from every MILK10k and PAD-UFES-20 score file: 60 on the cluster (`scores*`, `scores-v3-finetuned`, and the Task 13 folder on /scratch) and 14 in the Mac backup.
- **Why:** decision 18 forbids reading them before the tag `prereg-v1`. Two agents had already come close: one hashed 12 of them. The scanner that looks for direct reads knows names only, and the lock review got past it. A closed file stops an honest mistake whatever the code looks like.
- **Not affected:** ISIC scores, all features, labels, splits and the checksum lists. The lock copies target checksums from the lists and does not open the files before the tag.
- **Limit:** the owner can undo it. It protects against mistakes, not intent.
- **To reopen, only after the tag exists and the lock passes:** `~/skin-triage-run/main/target-scores-closed-2026-12-24.txt` lists each file with its former mode. The person who registers the study does this, records it, and then the lock checks every checksum before any result is read.
