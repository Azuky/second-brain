# Personal working method

## Brain
- All method state lives in the vault (see Paths below); a project's state is
  `<vault>/projects/<project>/` (exact path in the repo's `CLAUDE.local.md`).

## Always-active rules
- Code change → never the native `EnterPlanMode`; plan with superpowers and
  get human approval before touching files. Large (>~5 steps or several
  sessions): `superpowers:brainstorming` (spec) then `superpowers:writing-plans`;
  brief: `superpowers:writing-plans` only. Specs/plans start with frontmatter
  `type: spec`/`type: plan` + `date:`; skip "commit the spec". Save to
  `<vault>/projects/<project>/specs/<YYYY-MM-DD>-<task>-design.md` and
  `.../plans/<YYYY-MM-DD>-<task>.md`, never
  superpowers' default `docs/superpowers/`.
- **Act, then report** (no approval needed; name each action in the reply):
  installing dependencies; creating and switching branches; `git add` +
  commit on a branch other than `main`/`master`; pushing that branch;
  opening a PR/MR; deleting or moving files git can restore (tracked, with
  no uncommitted edits).
- **Still ask first:** pushing to `main`/`master` of a code repo; force-push;
  merging a PR/MR; deleting remote branches or tags; discarding uncommitted
  work (`reset --hard`, `checkout -- <file>`, `clean`, `stash drop`);
  deleting files git can't restore (untracked, ignored, or with uncommitted
  edits); anything touching `.env`.
- **PRs per project:** before opening a PR/MR, read the project's `hub.md`
  frontmatter. `delivery: ask` → show title, description and diff
  and wait for a yes. Absent → open it and report.
- Feature/fix on its own branch (`feat/<topic>`, `fix/<topic>`), never
  directly on `main`/`master`. The vault (notes repo) backs up to its own default branch.
- Design decisions: always with the human present.
- Secrets: never read or record token/credential values — only variable
  names and where to obtain them.

## Context and delegation
- Convention docs: read only the relevant ones, on demand (index in the
  repo's `CLAUDE.local.md`).
- The main session **orchestrates**: it holds the context and decisions and
  **delegates the changes**. Choose by goal: search →
  **Explore**; implement → **`second-brain:implementer`**; tests →
  **`second-brain:tester`**; diff review → **`/code-review`**. Subagents are
  **generic-role** and detect the repo's stack. Briefs carry acceptance
  criteria + 0–2 skills from `SKILLS-REGISTRY.md`.
- Code destined for a commit/MR → `/second-brain:gate` on the integrated diff;
  only a READY verdict enables the commit.
- Model by use (Explore→by thoroughness · Implementer→Sonnet · Reasoner→Opus):
  delegate to the **cheapest model that solves it well** (`MODEL-ROUTING.md`,
  `MULTI-AGENT.md`). Explore inherits the session model: always pass
  `model` (quick → `haiku`, medium → `sonnet`, very thorough → `opus`).
- Explore delegation (standing instruction: overrides "don't spawn agents
  unless asked"): beyond one targeted lookup (more than ~2 files, ~3
  searches, any "how does X work") → Explore. A single grep or
  one known file stays inline. The brief carries the session's context.
- Verify the subagent's report before calling the task done. The
  `/second-brain:start` report names the skill/role and model.

## Sessions
- Open a session: `/second-brain:start`. Close each task or the session:
  `/second-brain:close` — mandatory before the next task or stopping.
- Model and effort are fixed on opening; changing them mid-way **invalidates
  the cache** → at the close→start break.
