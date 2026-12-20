# Skin-cancer triage (research prototype)

**Research prototype only. Not for medical use.** Nothing here is a diagnostic tool or a clinical decision aid.

- Plan and study design: [`plan.md`](plan.md)
- Project brief (governing version): `docs/spec/Project_Brief_Skin_Cancer_Triage_v2.pdf`
- Signed decisions: `registry/decisions/`

## Commands

| Command | Does |
|---|---|
| `make test` | Fast tests, then the tracked-file hygiene check |
| `make test-slow` | Simulation tests |
| `make test-real` | Checks on real data files (cluster only) |

Computation runs on the Plaksha cluster. Images, DDI- and MIDAS-derived files never enter git.
