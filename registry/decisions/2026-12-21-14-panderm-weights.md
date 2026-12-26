# Decision 2026-12-21-14: PanDerm-Base weights fetched

Decided by: Parth (user), in chat, 21 December 2026: "yes to panderm" (Task 1.4).

- **Source:** the public Google Drive link in the official PanDerm README (github.com/SiyuanYan1/PanDerm), the one recorded in `registry/data_access.md`. The server named the file `panderm_bb_data6_checkpoint-499.pth`, the file `configs/models.yaml` already expected.
- **Fetched** on the cluster login node (a network fetch, allowed by decision 2026-12-20-03) into `/scratch/$USER/triage/cache/panderm/`, mode 600. Size 343,298,382 bytes, equal to the server's stated length. sha256 `be1e0fb108b3bc58721cb5195f136c948160799438f222acf1fd142230ac1ff1`.
- **Code pin:** the source checkout `/scratch/$USER/triage/cache/checkouts/PanDerm` is at the pinned revision fd7a807.
- **Licence:** CC-BY-NC-ND 4.0, academic non-commercial research only. The weights stay on the cluster: never in git, never in the web app, never shared or modified (plan 2.5). See also D11 for the pilot question.
- `configs/models.yaml`: `panderm_base` is now `ready`, with the url, size and sha256 above. The loader checks the sha256 before building the model and must report zero missing weights apart from the replaced head (R10's question). A real-weights check and the three extraction jobs follow.
