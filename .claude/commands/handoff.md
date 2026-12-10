---
description: Update NOTES.md so the next session can pick up where this one left off
---

Update `NOTES.md` in the project's top folder. If it doesn't exist, create it.
Use exactly these sections, in this order:

```markdown
# <Project name>: Notes

_Last updated: <YYYY-MM-DD>_

## What this is
One or two sentences: what the project does and who it's for.

## Current state
What works right now, and what's deployed where (and which version).

## Where we left off
What this session did, in a few bullets. Name the files that changed.

## Next steps
A numbered list, most important first. Each item should be specific enough
to start on without rereading the whole conversation.

## Open questions / decisions
Things waiting on me or on outside information. Note decisions already made
and why, so they don't get argued again.

## Gotchas
Non-obvious things learned the hard way (environment quirks, paths, ports,
anything that wasted time).
```

Rules:
- Rewrite "Where we left off" and "Next steps" every time. Keep the other
  sections, and edit them only where something changed.
- Remove next steps that are done. Don't keep a growing history: git has that.
- Use absolute dates (2026-12-10, not "today" or "Tuesday").
- No secrets (API tokens, passwords), and no machine-specific absolute paths.
- Keep the whole file short: about one screen.
- Don't commit. When you're done, tell me in two or three lines what you changed.

$ARGUMENTS
