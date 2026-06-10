---
name: resume
description: >-
  Post-/clear catch-up for the LiDAR project. Use this AFTER /clear, at the start of a fresh session,
  or when the user says "resume", "續接", "接手", "恢復進度", "catch up", "onboard", or "我們繼續".
  It rebuilds full working context by reading the canonical docs + memory + recent git history, then
  gives a short summary of where things stand and proposes the next action.
---

# Resume — rebuild context after /clear

Goal: restore everything a `/clear` wiped and be ready to continue, **without dumping file
contents** at the user. Read what you need, then summarize tightly.

Paths (this machine):
- git binary: `C:\Program Files\Git\cmd\git.exe` (NOT on the shell PATH — use the full path)
- memory dir: `C:\Users\ian09\.claude\projects\C--Users-ian09-Desktop-Lidar-system-simulation\memory\`

## 1. Read the canonical context, in order
1. `CLAUDE.md` — project spec + locked decisions (auto-loaded, but re-confirm §5/§6 if relevant).
2. `STATUS.md` — current state, single source of truth (read fully; it's short).
3. `memory/MEMORY.md` index, then open the individual memory files relevant to the current focus.
4. `docs/TODO_post_advisor.md` (prioritized TODOs) + any other `docs/TODO_*.md`.

## 2. Recent history
- `git log --oneline -8` (full git path) to see the latest work.
- `git status` to surface any uncommitted changes left behind.

## 3. Summarize for the user (keep it short)
- **Where we are**: 1–2 lines on project state.
- **Last done**: from the latest commit / STATUS.
- **TODO (prioritized)**: the top 3 from `docs/TODO_post_advisor.md`, with their 🔴/🟡/🟢 tags.
- **Next action**: propose the single highest-priority next step and **ask which to start**.

## Important
Do not start editing code, regenerating figures, or running the benchmark until the user picks a
task. This skill only re-establishes context.
