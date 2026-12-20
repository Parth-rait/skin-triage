# Agent configuration: what was verified

Date: 2026-12-20. Claude Code version 2.1.353 (`claude --version`).

| Item | Status | Evidence |
|---|---|---|
| Orchestrator model | Opus 5.5 (`claude-opus-5-5`) | session system information |
| Haiku subagent model | `claude-haiku-5-5`, **self-reported** by the subagent from its system information. The harness offers no independent model check | smoke-test subagent, 2026-12-20 |
| Worktree isolation | **Verified.** The subagent ran in `.claude/worktrees/agent-…` on its own branch `worktree-agent-…` | subagent ran `git rev-parse` |
| Plaksha MCP inside subagents | **Verified.** `hpc_jobs` and `hpc_run` worked once loaded through ToolSearch | smoke test |
| Login-node internet | **Verified.** HTTP 200 from the ISIC S3 bucket and from pypi.org | smoke test, `hpc_run` curl |
| Custom agent files in `.claude/agents/` | Written. **Not loaded in this session**, because the agent list was fixed when the session started. Fallback: `general-purpose` subagent with `model: haiku`, `isolation: worktree`, and the agent file's text pasted into the prompt | — |
| Reviewer "read-only" | **By instruction only.** Reviewers keep Bash and the cluster tools so they can recompute results on the cluster | agent files |
