# 2026-12-20-01 Operating decisions (user, in chat)

Decided by: Parth Rait (project owner), 20 December 2026. Recorded by: the Opus orchestrator.

1. **The brief is v2.** `docs/spec/Project_Brief_Skin_Cancer_Triage_v2.pdf` governs. The 18 December brief is kept as `..._v1_superseded.pdf`. plan.md line 11 names the old filename. Read that line as pointing to v2.
2. **Compute runs on Plaksha only.** Every piece of Python, every test, data job and model job runs on the Plaksha cluster through the MCP tools. This changes the plan in three places:
   - plan.md 5.1 ("pytest runs on the Mac") and the Mac setup script `env/setup_mac.sh`: dropped. Tests run on the cluster.
   - T9.6 ("same hash on the Mac and the cluster") becomes **"two independent cluster runs, in separate jobs and fresh directories, give the same file hash"**.
   - plan.md 5.2 ("features and scores copied to the Mac"): only compact, non-restricted result files may be downloaded for inspection. DDI- and MIDAS-derived files never leave the cluster.
3. **GitHub belongs to the user.** Agents never add a remote, push or publish. `.github/workflows/ci.yml` is written but cannot run until the user sets up a remote. Until then, Task 2's "fresh clone passes in CI" is checked as **"a fresh clone passes `make test` on Plaksha"**, and the CI part stays BLOCKED_HUMAN.
4. **Data:** fetch every public dataset we are allowed to. For datasets that need registration or an agreement, report to the user what to do and how. Never accept agreements on the user's behalf.
5. **Cluster account:** `general` only. The `msai-ai-dl` / `course` account is not used.

No scientific definition (β, δ, n_min, hypotheses, labels, splits) changes.
