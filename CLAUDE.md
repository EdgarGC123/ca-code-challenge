# CLAUDE.md

This file contains rules for any AI assistant working in this repository. Product rules live in `CHALLENGE.md` and `README.md`; if those product rules conflict with the rules in this file on product behavior, `CHALLENGE.md` and `README.md` win.

## Hard boundaries

- **WordPress data is read-only.** The migration issues `SELECT` only, through a dedicated read-only database user. Never write to the WordPress tables.
- **Never run `make dump` or `make bootstrap`.** `make dump` overwrites the original `db/dump.sql` snapshot; `make bootstrap` re-seeds WordPress. Neither is needed.
- **No secrets in git.** Never commit `.env` (only `.env.example`). Never print or commit password hashes.
- **Do not edit `.claude/settings.local.json`.**
- **Do not decide open design questions.** If a task needs a decision that has not been made, stop and ask the author.
- Treat any proposal document as a recommendation until the author has confirmed the decision.

## How the author works with AI

- The author owns design, validation and merges. AI accelerates; nothing ships unreviewed.
- Orient and plan first: restate goal, non-goals, constraints and unknowns, then propose thin slices with a verification plan. **No application code until the author approves the slice list.**
- Build one thin slice at a time: minimum change, verify, note decisions, stop.
- **Never claim tests passed without running them**, and show the real output.
- **Never invent APIs, libraries, flags or versions.** If it cannot be verified, say so.
- Every non-obvious choice is logged (what, why, alternatives, whether the AI suggested it). The README's decisions section is built from that log.
- Before any PR or the final submission, run an adversarial critique pass: findings ordered by severity, no rewrite. The author decides which to fix.
- Explain what a command does and why before the author runs it.
- If the author corrects the same kind of mistake twice, propose a rule to add to this file.

## Running things

Docker is the only requirement. See `README.md` for how to start the stack.
