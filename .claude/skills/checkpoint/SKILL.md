---
name: checkpoint
description: >-
  Pre-/clear handoff for the LiDAR project. Use this BEFORE the user runs /clear, or when they say
  "checkpoint", "收尾", "存檔", "存檔交接", "準備 clear", "clear 前", "handoff", or "wrap up". It syncs
  all docs (STATUS.md / CLAUDE.md), updates the memory files, consolidates and re-prioritizes every
  open TODO, verifies the .md files are consistent, commits everything to git, and prints a
  paste-ready resume prompt so a fresh session loses nothing.
---

# Checkpoint — clean handoff before /clear

Goal: leave the project in a fully-saved, self-consistent state so that a new session (after
`/clear`) can pick up with zero lost context. Work through the steps in order and report a
**one-line result for each** so the user can see nothing was skipped.

Paths (this machine):
- git binary: `C:\Program Files\Git\cmd\git.exe` (NOT on the shell PATH — always use the full path)
- memory dir: `C:\Users\ian09\.claude\projects\C--Users-ian09-Desktop-Lidar-system-simulation\memory\`
- canonical TODO doc: `docs/TODO_post_advisor.md`

## 1. Capture this session's changes
Review what actually changed this session — files touched, decisions made, user corrections,
new constraints. This is the raw material for steps 2–4.

## 2. Sync the docs
- **STATUS.md**: bump the `最後更新` date, add what changed this session to the relevant sections,
  and fix any number that is now stale. STATUS is the single source of truth for "current state".
- **CLAUDE.md**: edit ONLY if a locked decision (§5 algorithms / §6 simulator / config) actually
  changed this session. Don't churn the spec otherwise.
- Cross-check: STATUS / CLAUDE / memory must not contradict each other. If they do, fix it now.

## 3. Update memory
For every non-obvious fact, decision, or piece of user feedback from this session:
- Write or update a memory file in the memory dir (one fact per file, with the required frontmatter:
  `name`, `description`, `metadata.type` = user|feedback|project|reference). For feedback/project,
  include **Why** and **How to apply**.
- **Delete** any memory this session proved wrong (don't leave stale claims).
- Update `MEMORY.md` (one line per memory, no content in the index).

## 4. Consolidate & re-prioritize TODOs
- Gather every open TODO: `docs/TODO_*.md`, STATUS `§9 下一步`, and anything raised this session.
- Dedupe, tick off finished items, fold in new ones.
- Write the single prioritized list back into `docs/TODO_post_advisor.md`, keeping the priority tags
  (🔴/🟡/🟢) and a clear execution order. This doc is the one place the next session reads TODOs from.

## 5. Verify .md integrity
Scan `STATUS.md`, `CLAUDE.md`, `MEMORY.md`, and `docs/TODO_*.md` for:
- broken `[[memory-links]]` or file references,
- internal contradictions,
- stale numbers (e.g. benchmark values, latency, slide/page counts).
Fix the safe ones; **report anything you couldn't fix** so the user decides.

## 6. Commit
This project uses a **direct-commit-to-main** workflow (established; see memory `git-setup` + STATUS).
- Stage all changes with `C:\Program Files\Git\cmd\git.exe`.
- Do NOT stage `data/` (gitignored) or large generated artifacts (`*.zip`, checkpoints, preview PNGs).
- Commit with a clear message summarizing the session's work. End the message with:
  `Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>`
- Report the commit hash + a one-line summary. If a pre-commit hook fails, fix the cause — don't
  bypass with `--no-verify`.

## 7. Print the resume prompt
Output a fenced block the user can paste right after `/clear`, filled in with the real current focus
and next step, e.g.:

```
接續 LiDAR 專案。讀 CLAUDE.md + STATUS.md + memory/MEMORY.md + docs/TODO_post_advisor.md + 最近 git log。
目前焦點:<one line>。下一步:<top-priority TODO>。
```

Then remind: "或直接打 `/resume` 也會載入全部上下文。"

## Done
Tell the user it is **safe to /clear**, and restate the commit hash + the one-line next step.
