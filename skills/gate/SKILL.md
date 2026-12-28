---
name: gate
description: Use before committing code destined for a commit/MR — tests/lint, then code/security/UI/UX reviewer subagents chosen by the diff, triage, fix cycle, READY/NOT-READY verdict
argument-hint: [--code-review-model sonnet|opus] [--code-review-depth quick|standard|deep] [--code-review-effort low|medium|high|xhigh]
---

Run the method's quality gate on the current working diff, BEFORE committing,
in the repo under work. Skip entirely (and say so) if the diff has no runtime
surface (docs, comments, method notes). Copy-only and CSS-only changes **do**
have one.

## 0. Arguments

Three flags override what the gate picks for `second-brain:reviewer-code`
(§4), for this run only; each replaces only its own setting:
- `--code-review-model sonnet|opus`
- `--code-review-depth quick|standard|deep`
- `--code-review-effort low|medium|high|xhigh` (`max` and `ultra` are not
  accepted)

No flag → the gate picks. A flag with no value or a value not listed, a flag
given twice, or any other `--` flag → reply
`usage: /second-brain:gate [--code-review-model sonnet|opus] [--code-review-depth quick|standard|deep] [--code-review-effort low|medium|high|xhigh]`
and stop before running anything. Plain words (e.g. "with screens", a base
ref) are the user's request, not an error.

**Modes** (plain words in the request; neither → the whole gate as written):
- `task mode` — one task of a plan, gated by its `second-brain:task-lead` or by
  the main session. Tests and lint, plus the security reviewer only
  when the task's diff touches login, session or payments: other Sensitive
  code waits for phase mode. **No code reviewer** (first pass or re-review): the code is
  reviewed once, in phase mode. No UI/UX, no screens. Limit `Diff:` and
  `Untracked:` to the task's files. "Main session" below means whoever runs
  the gate.
- `phase mode since <base>` — the main session, once, after the plan's last
  task. `Diff:` is `git diff <base> HEAD`, the whole phase. Files
  changed or untracked before the run are the user's: not reviewed, not fixed. The code reviewer is
  sized by that diff and the UI/UX reviewers run when Visible. The security
  reviewer runs once, on the whole phase, when that diff is Sensitive or touches
  payments, even if some tasks had their own review.

## 1. Classify the diff

From the touched paths and content (a diff can be several):

- **Sensitive** — auth/session handling, input parsing/validation, crypto,
  dependency changes (lockfiles, manifests), network calls, file system or
  process execution, secrets handling.
- **Perf-relevant** — hot paths, DB queries, loops over datasets, caching,
  concurrency.
- **Visible** — anything a user sees or interacts with: screens, components,
  templates, styles, copy, navigation.
- **Normal** — everything else.

State the classification in one line before running anything.

## 2. Tests and lint first

Run the repo's `test` and `lint` commands from the "Safe commands" section of
its `CLAUDE.local.md`. A failure → `GATE: NOT-READY` with the failing output,
straight into the fix cycle (§6); no reviewer runs. No commands listed → skip
and say so.

## 3. Screens mode (optional, Visible only)

Only if the Chrome DevTools MCP tools are available in this session. Offer it
in one line ("Visible change — review screens too? Give me the app URL"), or
run it when the user asked for "gate with screens". Then:

1. Open the URL in the DevTools browser (`new_page`).
2. Ask the user to sign in there and wait for their "done". The user types
   credentials; never read, type or record them.
3. Pass `Screens: on <URL>` to the UI and UX reviewers; they open their own
   tabs. Otherwise `Screens: off`.

## 4. Launch the reviewers

| Reviewer | Runs when |
|---|---|
| `second-brain:reviewer-code` | always, except in task mode |
| `second-brain:reviewer-security` | Sensitive; in task mode only login, session or payments; in phase mode also payments |
| `second-brain:reviewer-ui` | Visible |
| `second-brain:reviewer-ux` | Visible |

They run in parallel, except in screens mode: then the UI and UX reviewers
run **one after the other** (UI, then UX), because resizing to phone width
resizes the window their tabs share.

The reviewers review exactly what the brief names: the `Diff:` command's
output plus the `Untracked:` files (`git diff` doesn't show new untracked
files, so the brief lists them).

**Code reviewer depth, effort and model** — depth (the brief's `Depth:`)
picks which review steps run; effort (the Agent call's `effort`) is how hard
the model thinks. Pick the row by size alone, counting lines a person wrote:
leave out generated, lock, snapshot and fixture-data files.

| Diff | Depth | Effort | Model |
|---|---|---|---|
| tiny or routine | `quick` | `low` | sonnet |
| normal | `standard` | `medium` | opus |
| large (more than ~400 such lines) | `deep` | `high` | opus |

- Sensitive doesn't change this row: it adds the security reviewer, which
  covers that risk.
- `xhigh` only when `--code-review-effort xhigh` is given; never `max` or
  `ultra`.
- A flag (§0) replaces only its own setting. A depth given without an effort
  takes the effort the table gives that depth (`deep` → `high`).
- `model`: **sonnet** only at `low` effort, opus above it (a live run showed
  Sonnet at `medium` missing what Opus found), unless `--code-review-model`
  is given. Pass it as the Agent call's `model`.
- The security reviewer keeps its own model (opus); UI and UX keep theirs.

Each gets a brief that starts with `# REVIEW BRIEF` (never `# TASK BRIEF`):

```
# REVIEW BRIEF
Repo: <absolute path>
Base: <base ref>
Diff: <command that shows the change, e.g. git diff <base>>
Untracked: <output of git ls-files --others --exclude-standard, or "none">
Task: <one or two lines: what the change is for>
Depth: <quick|standard|deep>       (code only: as picked above)
Screens: off | on <URL>            (ui/ux only)
Previous findings: <list>          (re-review only)
```

A reviewer that errors or replies without a `VERDICT:` line is retried once;
if it fails again → `GATE: NOT-READY — <reviewer> did not complete`, and it
goes to the human. A missing review never counts as PASS. A security report
with `(unfiltered)` findings (its filter subagent gave no score) counts as
completed: triage those findings like any other and name them in the verdict
notes.

Meanwhile, in the main session:
- **Perf-relevant**: an optimization pass ONLY with evidence — measure
  (profile, EXPLAIN, timing) before claiming a finding. An unmeasured perf
  opinion is not a finding.
- **Project checklist**: if `${user_config.vault}/projects/<project>/review-checklist.md`
  exists, check the diff against each of its rules — distilled from real MR
  comments this project received; they outrank generic taste.

## 5. Triage

The main session triages every finding from every report:

- Only **confirmed** findings (reproducible failure scenario, or a checklist
  rule verifiably violated) become fixes. Plausible-but-unverified ones, and
  reviewers' Notes, are listed in the verdict as notes, not acted on.
- `pre_existing` and `nit` findings go to the verdict notes too, even when
  confirmed: they don't block (as in the reviewer's own verdict) unless the
  human asks for them to be fixed.
- A finding that implies a design decision goes to the human.

## 6. Fix cycle

Confirmed findings → fix briefs → `second-brain:implementer` → re-verify the
evidence. Then re-run tests/lint, `second-brain:reviewer-code` (always, except in
task mode: fixes are new code) and every other reviewer that had confirmed findings, each with
its `Previous findings:`. In phase mode a Sensitive fix, or one that touches
payments, also goes to the security reviewer, even if it had no findings before. **Max 2 fix cycles** (MULTI-AGENT.md); on the third
the diagnosis goes up to the human.

Before sending the fix briefs, record a snapshot ref with `git stash create`
(it changes no file, index or ref; if it prints nothing, use `HEAD`). A
re-review's `Diff:` is the fix diff only: `git diff <snapshot>`; its
`Untracked:` lists the untracked files the fix created or changed. The code
reviewer's depth, effort and model are picked again from it (§4), except
settings the user gave as flags, which hold for the whole run.

## 7. Verdict (mandatory, last line of the gate)

```
GATE: READY            — reviewers run, no confirmed findings open
GATE: NOT-READY — <n> confirmed finding(s) open: <one line each>
```

Above the verdict line, the verdict notes start with
`Code reviewer: <model>, <depth>, <effort> (picked | flags: <the flags given>)`,
or `Code reviewer: phase mode` in task mode.

Only **READY** enables the commit. NOT-READY at the cycle cap → present the
open findings to the human and stop; never "READY with caveats".

Rules: the gate runs on the **integrated** diff (after merging subagent
work), never per worker. Plans run one task mode gate per task. The gate
itself makes no design decisions.
