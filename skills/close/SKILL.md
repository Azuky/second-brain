---
name: close
description: Use when closing a task or a session, or when the method's close-rule hook asks for it — persist the state in the vault
---

Run the close per the method. Determine which case applies:

In every shell command below (metrics and Brain backup included), quote every
path (the vault may contain spaces). If the vault value starts with `~/`,
write it as `"$HOME/…"`: a quoted `~` does not expand.

## A. Closing a completed task

1. **Verify before marking `[x]`**: run the appropriate build/test/lint and
   record in CONTEXT.md the command and its result. Without green, the task
   stays `[~]`. For non-trivial changes with a runtime surface, also
   exercise the flow end-to-end (native `/verify` skill) — green tests
   alone let through exactly the bugs that later show up as MR comments.
2. **Gate**: if the task produced code destined for a commit/MR, run the
   `second-brain:gate` skill yourself on the integrated diff (do not ask the
   user to). Its verdict must be **READY**. NOT-READY → the close stops here;
   the open findings decide the next step.
3. Update the vault's CONTEXT.md: task, new decisions, open questions,
   "Current state" with ISO date `YYYY-MM-DD`.
4. **Metrics**: ask me two things — task `type` (feat / bug / refactor /
   spike) and optional `estimate` (points or time I had assigned) — then run
   the collector and append its stdout line (it emits the complete record). If
   it prints "second-brain needs Python 3.9+" on stderr and nothing on stdout,
   say in one line that metrics are skipped and go on:

   ```
   bash "${CLAUDE_PLUGIN_ROOT}/method/scripts/collect-metrics.sh" \
     "<transcript>" "${user_config.vault}/projects/<project>/metrics/events.jsonl" \
     --task "<short title>" --type <type> [--estimate "<estimate>"] \
     >> "${user_config.vault}/projects/<project>/metrics/metrics.jsonl"
   ```

   `<transcript>` is this session's JSONL: `${CLAUDE_SESSION_ID}.jsonl` inside
   one of the project folders under the Claude config dir (`$CLAUDE_CONFIG_DIR`
   if set, else `~/.claude`). Locate it with e.g.
   `ls "${CLAUDE_CONFIG_DIR:-$HOME/.claude}"/projects/*/"${CLAUDE_SESSION_ID}.jsonl"`.
   If `${CLAUDE_SESSION_ID}` came through literally unexpanded or no file
   matches, say metrics are skipped and go on. Schema in
   `${CLAUDE_PLUGIN_ROOT}/method/METRICS.md`. If the script fails, report it and continue: the
   close never blocks on telemetry.
5. Record cross-cutting things in the brain: non-obvious decision →
   `decisions/` (+ link in the hub); reusable learning → `patterns/` or
   `learning/`.
6. Only if step 1 was green and the gate (if run) READY: stage only the
   task's files by explicit path (never `git add -A` / `.`), commit on its
   branch (Conventional Commits with scope, English, one line, ≤ 100
   characters) and push the branch. If you are on the repo's default branch,
   create the feature branch first. If the branch's work is complete, open
   the PR/MR per the rules (hub `delivery`). Otherwise leave it uncommitted
   and say why (case B). Report commit, branch and PR link.

Do not move to the next task until the 6 points are done. Exception: a plan
(run through task leads or not) closes once, after its phase mode gate (which counts
as point 2); between tasks only CONTEXT.md and the plan are updated.

## B. Closing a session with a task half-done

1. Mark the task `[~]` in the todo list.
2. Write into "⭐ NEXT SESSION" the **exact** point: file being touched,
   pending decision, failing test, command that still needs to run.
3. Record partial findings (marked as unconfirmed).
4. Update "Current state" with the date.

Acid test: a new session must resume without asking anything.

## Maintenance (check on every close)

- Phase completed or CONTEXT.md > ~150 lines → move the closed history to the
  project's `sessions/<YYYY-MM-DD>.md` and keep only what's live. Wikilink in
  "Previous history".
- The hub is updated only when closing **milestones**, not on every task.
- If the repo tree changed structurally in this session, update the hub's
  cached tree.

## Brain backup (last step, ALWAYS)

The vault (`${user_config.vault}`) is a git repo:

1. `git -C "${user_config.vault}" status --porcelain` — if clean, done.
2. If there are changes: report the changed paths; if any looks like a
   secret, stop and ask; otherwise run add + commit: `chore(brain): YYYY-MM-DD close <project|study>` — a single commit
   with everything from the session.
3. If a remote is configured, push. If the push fails (no
   network, no remote), report it and finish anyway: the backup never blocks
   the close.

Note: this versions ONLY the vault. Each project's code repos have their own
git; the method's git rules apply there.
