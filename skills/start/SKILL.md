---
name: start
description: Open a session with the method — read vault state and report
---

Open the session per the working method:

1. Locate the project's folder in the vault using the `CLAUDE.local.md`
   already loaded in context (Claude Code loads it automatically — don't
   re-read it). If this repo has no `CLAUDE.local.md`, stop and report: the
   method is not instantiated here (see the method's CLAUDE-LOCAL.template.md).
2. Read `<vault>/projects/<project>/CONTEXT.md`.
3. If CONTEXT.md references an in-progress plan in `plans/` or a design spec
   in `specs/`, read it too.
4. **Do not re-explore the repo.** Use the cached tree in the project's
   `hub.md`. Only if the hub has no tree, or CONTEXT.md indicates the
   structure changed, delegate the sweep to the Explore subagent and update
   the hub with the result.
5. If `CLAUDE.local.md` has the `## Code graph (Graphify)` section: run
   `graphify update . --no-cluster` (AST refresh, ~seconds, 0 tokens) and,
   during the session, answer structural questions ("who calls…?", "what
   depends on…?") with the graph, not with grep/Explore sweeps. If the
   section isn't there, skip this step without commenting.

Report:
1. Current state per CONTEXT.md (3-5 lines)
2. Concrete next step from the todo list (or the in-progress plan)
3. Which convention-index docs (CLAUDE.local.md) you'll read for that step,
   and why

Then carry on with what I asked for, without waiting for a confirmation. Stop
only for a "Still ask first" case of the rules, a plan that needs approval, or
when I gave no task.
