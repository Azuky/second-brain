<!-- Method guide — lives in this folder, not copied into projects. -->
<!-- method-version: 4.0 -->

# MULTI-AGENT.md — Parent → Subagents flow

## Architecture

```
PARENT AGENT (main session)
  · The only one with historical context: CONTEXT.md, plan, decisions, brain
  · Orchestrates: plans, writes briefs, dispatches, verifies, integrates
  · The only one that updates CONTEXT.md and proposes git commands
  · Does not implement large tasks directly
        │  dispatches with a TASK BRIEF + model per MODEL-ROUTING.md
        ▼
SUBAGENT (ephemeral, one per task)
  · Context = ONLY its brief: goal, files, pointed conventions
  · Generic role and stack-agnostic: detects the repo's stack; reads
    conventions from the repo's CLAUDE.local.md
  · Does NOT read CONTEXT.md, does NOT touch git (except `task-lead`),
    does NOT decide design
  · Returns a REPORT with a fixed format and bounded length
```

The separation protects two things at once: **tokens** (the subagent doesn't
load history it doesn't need; the parent isn't polluted with the subagent's
intermediate output) and **security** (the state and git have a single owner).

## The Parent Agent

- It's the main Claude Code session, with the Reasoner model.
- On opening a session it loads the state (CONTEXT.md + in-progress plan) —
  it's the only one that does so.
- For each task in the approved plan it decides: inline or delegate? (context
  hygiene heuristic, README §5.4).
- If it delegates: it writes the **task brief** (TASK-BRIEF.template.md) with
  measurable acceptance criteria, consults SKILLS-REGISTRY.md to name 0–2
  skills, and picks the subagent from the catalog and the model per
  MODEL-ROUTING.md.
- On receiving the report: it **verifies the evidence** before marking `[x]`
  — it never trusts the subagent's "done" without verifying. If the report
  brings the literal green output, re-running the cheapest command (lint or
  the specific test) is enough; full re-verification is reserved for
  integrations or dubious reports.
- Integrates: updates CONTEXT.md, commits, moves on to the
  next task.

## The Subagents

Fixed rules (they go in the prompt of every subagent definition):

1. Work **only** within the brief's scope. If information is missing, report
   it as a blocker — don't explore blindly or resolve it on your own.
2. **Don't run git commands.** Ever. (Only exception: `task-lead`, see Task leads.)
3. **Don't modify** CONTEXT.md or method state files.
4. **Don't make design decisions**: doubts go back to the parent in the
   report, and if they're decisions, from the parent to the human.
5. **Not done until every acceptance criterion has evidence.** Run the
   brief's "Acceptance criteria" commands, exercise each behavior item, and
   return the report in the required format (compact) with one line of
   evidence per criterion. Verification lines use the machine-checkable
   shape ``Verification: `<command>` → <literal result>`` — the
   `check-brief.sh` hook (SubagentStop) checks the final report of every
   subagent dispatched with a TASK BRIEF and blocks it (once) when it lacks
   such a line or a "Criteria evidence" section; the rule is enforced by the
   harness, not by obedience.
6. Invoke only the skills named in the brief ("Skills to use"); never browse
   or fetch skills on your own (SKILLS-REGISTRY.md).

## Subagent catalog

Rule v3.1: the work subagents are **generic-role and stack-agnostic** — they
detect the repo's stack and read its conventions from the `CLAUDE.local.md`.
One is **not** defined per stack (that tied the method to NestJS/React and
left out any other language, e.g. a Python repo). The native roles come
integrated and aren't maintained:

| Role | Covered by | Notes |
|---|---|---|
| Search, read, summarize, verify state | **Explore** (native subagent, read-only) | Optimized for sweeps: reads excerpts, not whole files. Inherits the parent model unless `model` is passed: quick → `haiku`, medium → `sonnet`, very thorough → `opus`. Open-ended searches are delegated to it (rules.md) |
| Review a diff before commit | **`/second-brain:gate`** → `second-brain:reviewer-*` | The gate picks code/security/UI/UX reviewers by the diff; code and security run their own review steps (no built-in skill); security filters each finding through its own subagent |

The work ones are defined **once at the personal level** in
the plugin's `agents/<name>.md` (`second-brain:<name>`) — available in all your projects without adding
anything to the team's repos:

| Subagent | Role | Level/model | Tools |
|---|---|---|---|
| `implementer` | Implement per brief, in **any stack** (it detects it) | Implementer (Sonnet) | Read, Edit, Write, Bash, Glob, Grep |
| `tester` | Write and run the brief's tests, in **any framework** | Implementer (Sonnet) | Read, Edit, Write, Bash, Glob, Grep |
| `task-lead` | Run one task of an approved plan end to end (see Task leads) | Opus, medium effort | Read, Edit, Write, Bash, Glob, Grep, Skill, Agent |
| `reviewer-code` | Gate: review steps by depth (`quick`/`standard`/`deep`) + second look: correctness, removed behavior, callers, conventions, simplicity, reuse, tests | Sonnet or Opus; depth, effort and model picked by the gate (`--code-review-model`, `--code-review-depth` and `--code-review-effort` override) | Read, Grep, Glob, Bash (read-only) |
| `reviewer-security` | Gate: injection, access control, secrets, data exposure, XSS, deps; one Sonnet filter subagent per finding, drops confidence < 8 | Opus | Read, Grep, Glob, Bash, Agent (read-only) |
| `reviewer-ui` | Gate: design tokens, consistency, overflow, contrast; screens optional | Sonnet | Read, Grep, Glob, Bash, Chrome DevTools (read-only) |
| `reviewer-ux` | Gate: flows, states, roles, copy, accessibility; screens optional | Sonnet | Read, Grep, Glob, Bash, Chrome DevTools (read-only) |

## Definitions

The real definitions are the plugin's `agents/implementer.md` and
`agents/tester.md`; no copy is kept here, so it can't drift.

## Cycle per task

```
parent takes the next task from the approved plan
  └─ inline or delegate? (README §5.4)
       └─ delegate: brief → subagent (model per MODEL-ROUTING.md)
            └─ report → parent VERIFIES the evidence (build/test +
               criteria evidence)
                 ├─ green → /second-brain:gate task mode
                 │      ├─ READY → commit + CONTEXT.md → next (after the last
                 │      │           task: phase mode gate → /second-brain:close)
                 │      └─ NOT-READY → fix briefs (gate findings) →
                 │                     re-dispatch (counts as a cycle)
                 └─ fail/doubts → fix the brief or ESCALATE the model
                                   (MODEL-ROUTING.md) and re-dispatch
```

**Cycle cap: 2.** The same task is re-dispatched at most **twice** for the
same failing criterion or gate finding — whether via escalation or gate
fixes. On the third failure the problem is no longer the subagent: either
the brief is badly written (rewrite it) or there's a design decision hiding
inside (up to the human). An agent polishing in circles never converges —
the cap forces the diagnosis upward.

## Task leads: running a whole plan

For an approved plan of 5 or more tasks, or any unattended run, the main
session gives each task to a fresh `second-brain:task-lead`. File contents,
diffs and review reports stay in the lead's context and end with it. On a
shorter plan leads save nothing: the main session runs the tasks itself, with
the same reviews: it writes the plan's base commit in CONTEXT.md before the
first task and commits each task after its READY task mode gate, so the phase
mode gate sees the whole plan.

**Code is reviewed once per plan**, in the phase mode gate after the last task.
Security too, when the plan's diff is Sensitive or touches payments. Each task's gate runs in task
mode: tests, lint, and a security review only for login, session or payments. No
superpowers per-task or final reviewer is launched on top.

```
main session            plan, decisions, CONTEXT.md, one line per task
└─ task-lead            one task, then gone
   ├─ implementer / tester
   └─ gate reviewers    (security's filter agents are the third and last layer)
```

Leads run **one at a time**: they share the main checkout. Before the first
one, check out the plan's branch, write its base commit in CONTEXT.md and note
what `git status` already shows: those files are the user's.
Then launch the first lead: the main session opens no source files and writes
no task code until the phase mode gate, because whatever it reads stays in its
context for the whole plan.

**Device checks** (run the app, tap through it, take screenshots) are their own
tasks in the plan, never a step of a coding task. Launch their lead with
`model: sonnet`; every other lead keeps its own model (Opus). It changes no
code: it reports the defects it finds, and each one with steps that reproduce it becomes a normal
task with its own lead.

```
# LEAD BRIEF
Plan: <absolute path of the plan>
Task: <number and title>
Repo: <absolute path>
Branch: <the plan's branch, already checked out>
Report: <plan path without .md>-reports/task-<n>.md
Decisions: <decisions and earlier results this task needs, or "none">
Skills: <0-2 skills for the workers, or "none">
```

For each unchecked task whose dependencies are done, launch a lead and act on
its one-line reply:

| Reply | Main session |
|---|---|
| `DONE <commit> — …` | Check that the commit is on the branch and `git status` shows nothing new; tick the task in the plan with its commit; update CONTEXT.md; next task. If it ends in `device check skipped`, add a device check task to the plan |
| `DONE none — <n> defects` | Device check, no commit: check that `git status` shows nothing new and tick the task. With defects, read the report and add one task to the plan per defect with steps that reproduce it; update CONTEXT.md; next task |
| `BLOCKED — <question>` | Write the question in CONTEXT.md; if it names defects, add their tasks as in the `DONE none` row; skip the tasks that depend on it; next task |
| `FAILED — …` | Read the report; one new lead with a better brief; if that fails too, treat it as BLOCKED |
| No status line | Check `git log`, `git status` and the current branch. Task's commit is on the plan's branch → treat as DONE. Otherwise move its leftover files to a `wip/<plan>-task-<n>` branch, go back to the plan's branch and retry once. Second miss → BLOCKED |

Don't read a report unless the reply calls for it. Unfinished edits of a
BLOCKED or FAILED task are on the `wip/…` branch (or stash) its report names.

After the last task: `/second-brain:gate phase mode since <base>`, then PR and
`/second-brain:close`, listing the open questions for the human.

Unattended runs:
- Use an interactive session, not `claude -p`: there a lead doesn't wait for
  the background agents it starts.
- A permission prompt stops the run until someone answers. Set the
  permissions the plan's commands need first.
- After a compaction the session-start hook says to continue from CONTEXT.md
  and the plan, so keep both current after every task.

## Parallelism

- Two or more **independent tasks with no shared files** can be dispatched in
  parallel. The partition is decided by the parent when planning: split by
  file ownership, not by theme — if two tasks "about different things" touch
  the same module, they are sequential.
- **Never** two subagents on the same files at the same time.
- The parent integrates the reports **sequentially**, verifying after each
  integration (not at the end of all of them).
- **`/second-brain:gate` runs after integrating**, on the combined diff — never per
  worker (task mode gates a whole task). Reviewing fragments blesses parts that break in combination.

## Fork: the exception that inherits context

The brief-based subagents above start **cold** — that's the point (token and
context isolation). Claude Code also offers **fork**: a subagent that
inherits the parent's full conversation and model. Use it only when the task
*needs the history* but its output would pollute the parent:

| Situation | Dispatch |
|---|---|
| Well-defined task, self-contained scope | Cold subagent + brief (default) |
| Needs the session's decisions/discussion to do the work (e.g. drafting a doc from the conversation, a risky experiment over the current state) | Fork |

A fork ignores model routing (it always runs the parent's model) — so it's
never the cheap path; it's the context-preserving path. Same fixed rules
apply: no git, no CONTEXT.md, doubts come back.

## Security rules

- Subagents operate under the same project permissions (the README §5.1
  policy applies equally to all).
- The plan is still approved by the human BEFORE any dispatch: multi-agent
  doesn't skip the plan-approval gate.
- If a subagent returns doubts or blockers, they go up to the parent; if
  they're design decisions, they go up to the human. No one decides downward.
