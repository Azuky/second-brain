---
name: new-project
description: Register a project in the method — vault + repo scaffolding in one step
disable-model-invocation: true
argument-hint: [project-name]
---

Register this project in the working method. Name: $ARGUMENTS
(if empty, propose one from the current directory and wait for my OK).

Method templates and guides: `${CLAUDE_PLUGIN_ROOT}/method/`.
Vault: `${user_config.vault}`.

## Pre-checks (if any fails, stop and report)

1. You're at the root of a git repo. If there's no repo yet: run
   `git init` only if this folder is not `$HOME` and not inside another work
   tree (`git rev-parse --show-toplevel` fails); otherwise ask.
2. Neither `CLAUDE.local.md` here nor `<vault>/projects/<name>/` already
   exists. If they do, the project is already registered: report the state
   and stop.
3. `git check-ignore -q CLAUDE.local.md` confirms the global gitignore
   excludes it (if not, report before continuing).

## Scaffolding in the vault — `projects/<name>/`

1. Create `plans/`, `specs/`, `sessions/`, `decisions/`.
2. `hub.md` per the BRAIN.md template: what it is (ask me if it's not clear
   from the repo), absolute repo path, stack in one line, initial macro
   state. Add a `## Repo tree` section with the folder tree (the cache /second-brain:start
   uses — without node_modules or build outputs).
3. `CONTEXT.md` from `CONTEXT.template.md`:
   - **New project**: state "just registered", empty todo list, "⭐ NEXT
     SESSION" pointing to defining the first goal.
   - **Existing repo**: the real starting snapshot — what's done, what's
     missing, decisions already visible in the code. The sweep is done by
     the Explore subagent, not this session.

## Scaffolding in the repo (nothing versioned)

4. `CLAUDE.local.md` from `CLAUDE-LOCAL.template.md`: 2-3 line description,
   project brain paths, index of convention docs that **exist** (document,
   don't invent; if none: "(none yet)"), and real build/test/lint commands
   (read them from package.json/Makefile — don't invent them).
5. `.claude/settings.local.json`:
   - `allow`: the repo's real build/test/lint commands + reads (`grep`,
     `find`, `ls`, `cat`) + `Read` of the vault.
   - `deny`:
     - `Read(//**/.env)`
     - `Read(//**/.env.local)`
     - `Read(//**/.env.*.local)`
     - `Read(//**/.env.development)`
     - `Read(//**/.env.production)`
     - `Read(//**/.env.test)`
     - `Read(//**/.env.staging)`
     - `Read(//**/.env.workspace)`
     - `Edit(//**/.env)`
     - `Edit(//**/.env.local)`
     - `Edit(//**/.env.*.local)`
     - `Edit(//**/.env.development)`
     - `Edit(//**/.env.production)`
     - `Edit(//**/.env.test)`
     - `Edit(//**/.env.staging)`
     - `Edit(//**/.env.workspace)`
     - `Read(//**/*.pem)`
     - `Read(//**/*.key)`
     - `Read(//**/secrets/**)`
     - `Read(//**/credentials/**)`
     - `Read(//**/.aws/**)`
     - `Read(//**/.ssh/**)`
     - `Read(//**/secrets.*/**)`
     - `Edit(//**/secrets.*/**)`

     Named `.env` files only, so `.env.example` / `.env.*.example` stay
     readable and editable.

## Code graph (opt-in, large repos only)

6. If the repo has **dozens or more source files** (where grep no longer
   orients), **offer** to activate Graphify — never impose it or activate it
   without an OK. If I accept: follow the 4 steps of "Activating in a repo"
   in `${CLAUDE_PLUGIN_ROOT}/method/GRAPHIFY.md` (keyless AST build,
   `.git/info/exclude`, allowlist, section in CLAUDE.local.md). Small repos:
   don't even offer it.

## Wrap-up

7. Add the project to "Active projects" in `00-index/home.md` with a wikilink
   to the hub.
8. Report: files created, `<...>` placeholders left to fill in by hand, and
   the reminder that the first work session is opened with `/second-brain:start`.

Fixed rules: don't touch anything versioned in the repo (the method is not
imposed on the team) and git follows the method's rules (act, then report).
