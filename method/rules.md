# Personal working method

## Brain
- All method state lives in the vault (see Paths below).
- Current project state: `<vault>/projects/<project>/`; the exact path is
  given by each repo's `CLAUDE.local.md`.

## Always-active rules
- Task that modifies code → never the native `EnterPlanMode`; plan with
  superpowers and get human approval before touching files. Large (several
  sessions or >~5 steps): `superpowers:brainstorming` (design spec) then
  `superpowers:writing-plans`. Brief: only the latter. Device checks
  are their own plan tasks.
  Saved specs/plans start with frontmatter `type: spec`/`type: plan` + `date:`;
  skip superpowers' "commit the spec" step.
  Save the spec in
  `<vault>/projects/<project>/specs/<YYYY-MM-DD>-<task>-design.md` and the
  plan in `<vault>/projects/<project>/plans/<YYYY-MM-DD>-<task>.md`, never in
  superpowers' default `docs/superpowers/`.
- **Act, then report** (no approval needed; name each action in the reply):
  installing dependencies; creating and switching branches; `git add` (only
  the task's files by explicit path, never `-A` / `.`) + commit on a branch
  other than the repo's default branch (`main`/`master`/`develop`…;
  `git symbolic-ref refs/remotes/origin/HEAD`); pushing that branch; opening
  a PR/MR; deleting or moving files git can restore (tracked, no uncommitted
  edits; a directory only if `git status --ignored --porcelain <dir>` shows
  nothing).
- **Still ask first:** pushing to the default branch of a code repo;
  force-push; merging a PR/MR; deleting remote branches or tags; discarding
  uncommitted work (`reset --hard`, `checkout -- <file>`, `clean`,
  `stash drop`); deleting files git can't restore (untracked, ignored, or
  with uncommitted edits); committing a file that looks like a secret
  (`.env`-like, `*.pem`, `*.key`, credentials); anything touching `.env`.
- **PRs per project:** right before opening a PR/MR, read the project's
  `hub.md` frontmatter. `delivery: ask` → show title, description and diff
  and wait for a yes. Absent → open it and report.
- Feature/fix on its own branch (`feat/<topic>`, `fix/<topic>`), never
  directly on the default branch. The vault is a notes repo: its backup
  commits and pushes to its own default branch.
- Design decisions: always with the human present. No one decides downward.
- Secrets: never read or record values of tokens/credentials — only the
  names of variables and where to obtain their values.

## Context and delegation
- Convention docs: read on demand only the ones relevant to the task
  (index in the repo's `CLAUDE.local.md`), never all of them up front.
- Delegation (standing instruction: overrides the default "don't spawn
  agents unless asked"). The main session holds context and decisions;
  delegate a change that can stand as a separate brief (own files and
  acceptance check) and is worth a subagent re-reading code; small or
  coupled edits stay inline. By goal: search → **Explore**; implement → **`second-brain:implementer`**; tests →
  **`second-brain:tester`**; diff review → **`/second-brain:gate`** (reviewer subagents). The subagents
  are **generic-role** and detect the repo's stack — conventions live in its
  `CLAUDE.local.md`. Briefs carry acceptance criteria + 0–2 skills from
  `SKILLS-REGISTRY.md` in the method docs.
- Approved plan: `/second-brain:gate task mode` + commit per task, then one code review:
  `/second-brain:gate phase mode since <base>`. No superpowers reviewers.
  Update CONTEXT.md per task, close once, at the end. 5+ tasks or unattended
  → one **`second-brain:task-lead`** per task, one at a time; main reads no code,
  only its status line ("Task leads" in `MULTI-AGENT.md`).
- Code destined for a commit/MR → `/second-brain:gate` on the integrated diff;
  only a READY verdict enables the commit.
- Model by use (Explore→by thoroughness · Implementer→Sonnet ·
  Reasoner→Opus): every delegable task goes to the **cheapest model that
  solves it well** (detail in `MODEL-ROUTING.md` and `MULTI-AGENT.md` in the
  method docs). Explore inherits the session model, so always pass `model`:
  quick → `haiku`, medium → `sonnet`, very thorough → `opus`.
- Explore: delegate open-ended searches (unknown files, or many to read:
  "how does X work?"); a known file or symbol stays inline. The brief carries what the session knows (Explore sees no conversation).
- Verify the subagent's report before considering the task done. In the
  `/second-brain:start` report, name which skill/role and which model will be
  used.

## Sessions
- Open a session: `/second-brain:start`. Close each task or the session:
  `/second-brain:close` — mandatory before moving to the next task
  or stopping (plans: once, at the end).
- Model and effort are fixed when opening; changing them mid-way **invalidates
  the cache** → do it at the `/second-brain:close`→`/second-brain:start` break.
  Context pruning and detail in `MODEL-ROUTING.md` in the method docs.
