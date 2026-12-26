# Decision 2026-12-23-19: what the photo-quality gate must withstand

Decided by: Opus orchestrator, after the safety review of the Task 11 follow-ups. An engineering decision, in line with decision 2026-12-20-02. It changes no measure, cut-off or definition. The human reviewer (D8) sees it with R11.

**In scope: the gate must never wrongly return PASS because of**
- any photo or byte string;
- any configuration or reference FILE: wrong, damaged, swapped, or edited without its checksum;
- an honest coding mistake by a caller: arrays or dictionaries changed after they were handed over, wrong types, missing or extra measures, an exception inside a measure, a reference that does not belong to the cut-off or the model in use.

**Out of scope:** code that deliberately rewrites the running program: `object.__setattr__` on frozen objects, subclasses written to lie, replaced functions, model weights changed in memory. Python cannot prevent these, and anyone able to do them can skip the gate altogether. Protection against that belongs to deployment: a locked, signed bundle, a separate process, and access control (Tasks 21, 29 and 32).

**Consequence:** a review finding outside this model is recorded as a limitation, not as a blocker.
