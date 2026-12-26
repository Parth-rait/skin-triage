# 2026-12-20-02 Threat model for the T2.4 git-hygiene check

Decided by: Opus orchestrator, after review R2 escalated following two repair cycles. This is an engineering decision, not a scientific one.

**Purpose.** `tools/check_tracked.py` stops **accidental** commits of images, data archives, large binaries or DDI/MIDAS-named files by honest contributors and agents. It is not a defence against someone deliberately smuggling data into the repo.

**In scope (T2.4):**
- Allowlist of file types.
- Content signatures.
- NUL and UTF-8 checks for text types.
- The 5 MB size limit.
- Symlinks.
- Whitespace, backslash, control and **non-ASCII** characters in paths.
- Very long base64 runs (2,000 characters or more), which catch embedded images.
- PDFs only under `docs/spec/`, `reports/figures/` and `reports/paper/`, with no `ddi` or `midas` in the path.

**Out of scope here; covered elsewhere:**
- Checking content against DDI/MIDAS row IDs or manifests: Task 9 (`assert_no_leakage`, `leakage-auditor`).
- Scanning the full git history: Task 24, before release.
- Images embedded inside paper PDFs: R14 and R23 review the figures. F12 is allowed to contain ISIC and MILK10k images, but never DDI or MIDAS images (T14.6).

**Repair cycles.** R2 used two normal repair cycles. The orchestrator authorises one final, narrow cycle for the three items above. Findings beyond this threat model are recorded as limitations, not as blockers.
