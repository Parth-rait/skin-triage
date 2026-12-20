# Decision 2026-12-20-11: large downloads go straight to the cluster

Decided by: Parth (user), in chat, 20 December 2026: data above 5–7 GB is downloaded on the HPC, because the laptop has no space.

- Public datasets already follow this: all raw data is in `/scratch/$USER/triage/raw/` and none is on the Mac.
- For DDI and MIDAS, check the size on the download page first. At 5 GB or more, download on the cluster's login node, not through the Mac. Below that, either route is fine.
- This changes only where files are stored. It does not accept any licence or agreement: Parth still registers and accepts the terms personally.
- The DDI agreement says the download link must not be shared. Parth therefore runs that download personally and does not paste the link into chat, git or a script.
