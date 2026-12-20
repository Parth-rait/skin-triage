# Review 09: Task 9, duplicates, splits and leak checks

- **Branch:** `worktree-agent-a7ca84a2da5b1d6d8`, HEAD 4aee794. **Implementer:** data-engineer (Haiku).
- **Agent reviewer:** leakage-auditor (Haiku), in progress. **Human data reviewer (D8):** NOT DONE, not named yet.
- **Rules applied:** provisional decisions 07, 08 and 09. Not merged.

## Implementer evidence
- Red: 23269 (31 failed, 17 passed) and 23295 (1 failed, 49 passed).
- Failed on the way: 23274 (pandas mask bug and a message wording, fixed) and 23279 (split files not committed yet).
- Pixel evidence: 23275 and 23278, same sha256 `bb229ae4ee8d…f725e5`. (The agent's written report has one wrong character in this hash; the file and `build_report.json` agree.)
- Builds A and B: 23296 and 23297, byte-identical (T9.6, decision 01).
- Final fresh clone: 23301, make test 358 passed, real T9.2 passed, COMPLETED 0:0.

## Numbers (`registry/splits/build_report.json`)
- Calibration cancers: 251 MEL, 152 BCC, 37 SCC. SCC is at least 30, so D6 is not triggered.
- H1 cancers on MILK10k: 3,292 by lesion ID. Verified matches with ISIC remove none beyond the 859 shared lesions. **3,287 by duplicate cluster**: 5 pairs of BCC lesions inside MILK10k share a photograph.
- Contradictory duplicates: 15 pairs (2 ISIC, 13 PAD-UFES-20); 30 images excluded.
- 11 ISIC patients span splits, out of 30 with more than one lesion.

## Orchestrator findings before the audit
- **O1 (must fix).** The split files carry `group` but not `cluster_id`. Decision 09 ruling 4 counts one image per duplicate cluster, and for PAD-UFES-20 `group` is the patient, so later tasks could not apply the rule. **Fix:** add `cluster_id` to the split files, rebuild twice, and add a test that PAD rows of one patient can have different clusters.
- **O2.** `image_hashes.csv` and `verified_pairs.csv` existed only on `/scratch`, which can be wiped. The orchestrator copied both to `~/skin-triage-run/persist/task9/` with matching sha256.

Both go back to the implementer together with the audit findings, as one repair cycle.
