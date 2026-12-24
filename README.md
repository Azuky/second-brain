# Second Brain for Claude Code

> A Claude Code plugin that gives [Claude Code](https://claude.com/claude-code)
> persistent memory. Install it once and every session **resumes where you left
> off**, without re-explaining anything.

Claude Code remembers nothing between sessions. This plugin keeps a "second
brain" on your disk, a **vault** (a plain folder you can also open in
[Obsidian](https://obsidian.md)), where the state of each project and
everything you learn is written down.

## What you get

- **Skills** that load and save your context with discipline:
  `/second-brain:start`, `:close`, `:learn`, `:gate`, `:kickoff`,
  `:new-project` and `:setup`.
- A **vault** with the method's templates and guides, one folder per project.
- **Guard hooks** that inject the working rules at session start, remind you to
  close a session properly, check that delegated briefs carry evidence, and
  (optionally) record metrics. Every hook fails open: a problem never blocks
  your session.
- **Agents**: `second-brain:implementer` and `second-brain:tester` for
  delegated implementation and testing, and `second-brain:task-lead`, which
  runs one task of a plan end to end so the main session stays small.
- **Safety rules**: routine steps (install, branch, commit, push, PR,
  recoverable deletions) run without asking and are reported; pushing to
  `main`, force-push, merging and unrecoverable deletions still ask first; a
  project can require a yes before PRs with `delivery: ask` in its hub.
  Secrets are never read or stored.

## Install

Inside Claude Code (add the official marketplace first if you haven't:
superpowers is a required dependency and installs from it):

```
/plugin marketplace add anthropics/claude-plugins-official
/plugin marketplace add Azuky/second-brain
/plugin install second-brain@azuky
```

Then set the plugin's `vault` option (default `~/second-brain`) in `/config`
(edit and save it; the default shown there is not saved until you edit it),
restart Claude Code, and run:

```
/second-brain:setup
```

`/second-brain:setup` creates (or adopts) your vault and checks the install.
Setup is safe to re-run: it reports "already set up" instead of duplicating
anything.

### Requirements

- **Python 3.9 or newer** (standard library only, no packages). On a Mac it
  comes with the developer tools (`xcode-select --install`); otherwise
  `brew install python`. On Windows: `winget install Python.Python.3.13`.
  Without it the session-start hook adds one line saying the rules are not
  loaded, and the other hooks do nothing.
- **macOS / Linux**: `bash` and `git` (already there on most systems).
- **Windows**: install [Git for Windows](https://gitforwindows.org/). The hooks
  run through Git Bash; if it is missing they exit silently and do nothing.
- Set `SECOND_BRAIN_PYTHON=<path>` to force a specific interpreter.

## Migrating from `sbm`

Earlier versions were installed with the `sbm` CLI, which copied commands,
hooks and a `CLAUDE.md` block into `~/.claude`. The plugin replaces it.

If an old install is still present, the session-start hook says so, and
`/second-brain:setup` detects it and offers the migration. It shows exactly what
would be removed and what is kept (files you edited stay), asks for **one
confirmation**, backs everything up, then removes the old hooks, commands and
`CLAUDE.md` block, and renames the vault's old `method/` to `method.sbm-old/`.
Your projects and notes are never touched. Running it again says there is
nothing to migrate.

## Privacy

Your brain is **local**. The method never stores secret values (tokens,
passwords): it only records the *names* of variables and where to get them.
If you sync your vault to a git remote, review it before making it public.

## Development

```bash
bash tests/run-all.sh   # the whole unittest suite (tests/py); includes the strict
                        # plugin validate, tolerating only ICON_MISSING
```

CI runs the suites on macOS, Ubuntu and Windows (Git Bash), on Python 3.9 and the newest 3.x, and validates the
manifest with the real Claude Code CLI. The plugin ships without an icon by
design, so `ICON_MISSING` is the one validation warning tolerated.

`legacy/` holds the frozen Spanish sources of the old installer, kept for a
possible future Spanish edition. It is in the repo (the marketplace installs
the whole repo), but nothing in the plugin loads it.

## Credits

- Based on the second-brain method by
  [csaavedras](https://github.com/csaavedras/second-brain-method), the upstream project this
  plugin grew out of.
- The cross-platform hook launcher (`hooks/run-hook.cmd`) is adapted from
  [superpowers](https://github.com/obra/superpowers) by Jesse Vincent (MIT).

## License

MIT. Use it, adapt it and share it.
