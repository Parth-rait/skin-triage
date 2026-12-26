# Decision 2026-12-21-13: add Phase 8, pilot readiness, after Phase 5

Decided by: Parth (user), in chat, 21 December 2026: the software must be built to medical-device standard as the end point of the plan, so that it is ready for a clinical pilot. The paper still makes no clinical claim.

## What changes
- `plan.md` gains **Phase 8. Pilot readiness** (Tasks 29–35). It starts only after Phase 5 (the paper and release) is done, so it does not delay the paper or touch the study.
- Nothing in Phases 0–7 changes: no label, split, threshold, β, δ, n_min, hypothesis or registered test.
- Section 1.5 still holds for **this paper**: no clinical use and no claim about Indian patients. Phase 8 makes the software ready for a pilot; it does not run one.

## What agents can and cannot do in Phase 8
- **Agents build:** locked versioned releases, the requirements-to-tests trace, fault injection, the drift monitor and stop rule, encryption and access logs, and first drafts of the risk, usability and quality documents.
- **People must do:** sign the risk and quality documents, run usability sessions with clinicians, legal review under India's DPDP Act, ethics committee and CTRI registration, and any CDSCO application. Agents never sign, register or submit.

## Open for the supervisor (D11)
- Confirm Phase 8 fits after the paper and does not take time from Phases 0–5.
- **Licences block clinical use of the current stack.** ISIC 2019 and MILK10k are CC-BY-NC, and PanDerm is CC-BY-NC-ND for academic research only and is already barred from the app. A non-commercial hospital pilot may be allowed; anything beyond that needs a different data and weights route. Check with the licence holders before Phase 8 starts.
- A pilot needs a hospital partner and Indian biopsy-proven data (D9). Phase 8 does not replace that.
