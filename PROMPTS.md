# Codex prompts — paste one at a time
## Bootstrap (/plan)
Read AGENTS.md, docs/PLAN.md and all skill descriptions. Inspect the workspace. Create a dependency-ordered implementation plan for v0.1.0 with explicit acceptance tests, source migration mapping, risk and fallback. Use read-only analysis subagents if supported; do not edit application code yet. Identify current Codex custom-agent configuration syntax from official docs before creating any custom roles. If unsupported, use skills with the main agent. Do not modify upstream repos.

## Execution (one milestone per session)
### Day 1
Read AGENTS.md, docs/PLAN.md and docs/STATUS.md. Execute Day 1 only. Use $rust-source-analysis and $python-source-port. Inspect relevant pinned upstream source. Implement, run relevant gates, repair failures, update manifest and status. Stop at milestone boundary and report changed files, commands, evidence, blockers and next task.

### Day 2
Read AGENTS.md, docs/PLAN.md and docs/STATUS.md. Execute Day 2 only. Use $qt-desktop and $pdf-engine. Inspect relevant pinned upstream source. Implement, run relevant gates, repair failures, update manifest and status. Stop at milestone boundary and report changed files, commands, evidence, blockers and next task.

### Day 3
Read AGENTS.md, docs/PLAN.md and docs/STATUS.md. Execute Day 3 only. Use $pdf-engine and $parity-testing. Inspect relevant pinned upstream source. Implement, run relevant gates, repair failures, update manifest and status. Stop at milestone boundary and report changed files, commands, evidence, blockers and next task.

### Day 4
Read AGENTS.md, docs/PLAN.md and docs/STATUS.md. Execute Day 4 only. Use $python-source-port and $pdf-engine. Inspect relevant pinned upstream source. Implement, run relevant gates, repair failures, update manifest and status. Stop at milestone boundary and report changed files, commands, evidence, blockers and next task.

### Day 5
Read AGENTS.md, docs/PLAN.md and docs/STATUS.md. Execute Day 5 only. Use $agent-byok. Inspect relevant pinned upstream source. Implement, run relevant gates, repair failures, update manifest and status. Stop at milestone boundary and report changed files, commands, evidence, blockers and next task.

### Day 6
Read AGENTS.md, docs/PLAN.md and docs/STATUS.md. Execute Day 6 only. Use $mcp-integration and $security-license-review. Inspect relevant pinned upstream source. Implement, run relevant gates, repair failures, update manifest and status. Stop at milestone boundary and report changed files, commands, evidence, blockers and next task.

### Day 7
Read AGENTS.md, docs/PLAN.md and docs/STATUS.md. Execute Day 7 only. Use $windows-release and $security-license-review. Inspect relevant pinned upstream source. Implement, run relevant gates, repair failures, update manifest and status. Stop at milestone boundary and report changed files, commands, evidence, blockers and next task.

## Independent review
Review the current diff as a read-only reviewer. Prioritize data loss, incorrect PDF transformations, race conditions, secret leakage, unsafe agent/MCP permissions, licensing and missing tests. Cite file and line; distinguish confirmed defects from risks. Do not edit.

## Resume
Read status, plan and git diff. Verify recorded evidence; continue only the first unfinished milestone. Do not repeat finished repository analysis unless pinned revision changed.
