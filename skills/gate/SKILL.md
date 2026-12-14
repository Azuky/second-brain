---
name: gate
description: Use before committing code destined for a commit/MR — tests/lint, then code/security/UI/UX reviewer subagents chosen by the diff, triage, fix cycle, READY/NOT-READY verdict
---

Run the method's quality gate on the current working diff, BEFORE committing,
in the repo under work. Skip entirely (and say so) if the diff has no runtime
surface (docs, comments, method notes). Copy-only and CSS-only changes **do**
have one.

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
| `second-brain:reviewer-code` | always |
| `second-brain:reviewer-security` | Sensitive |
| `second-brain:reviewer-ui` | Visible |
| `second-brain:reviewer-ux` | Visible |

They run in parallel, except in screens mode: then the UI and UX reviewers
run **one after the other** (UI, then UX), because resizing to phone width
resizes the window their tabs share.

The gate runs from `Repo:`: the built-in commands review the working
directory's diff. `git diff` doesn't show new untracked files, so the brief
lists them under `Untracked:`.

Each gets a brief that starts with `# REVIEW BRIEF` (never `# TASK BRIEF`):

```
# REVIEW BRIEF
Repo: <absolute path>
Base: <base ref>
Diff: <command that shows the change, e.g. git diff <base>>
Untracked: <output of git ls-files --others --exclude-standard, or "none">
Task: <one or two lines: what the change is for>
Effort: <low|medium|high>          (code only: scale with the diff; never max/ultra)
Screens: off | on <URL>            (ui/ux only)
Previous findings: <list>          (re-review only)
```

A reviewer that errors or replies without a `VERDICT:` line is retried once;
if it fails again → `GATE: NOT-READY — <reviewer> did not complete`, and it
goes to the human. A missing review never counts as PASS. A report whose
`COVERAGE:` says the built-in command failed counts as completed; name the
gap in the verdict notes.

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
- A finding that implies a design decision goes to the human.

## 6. Fix cycle

Confirmed findings → fix briefs → `second-brain:implementer` → re-verify the
evidence. Then re-run tests/lint, `second-brain:reviewer-code` (always: fixes
are new code) and every other reviewer that had confirmed findings, each with
its `Previous findings:`. **Max 2 fix cycles** (MULTI-AGENT.md); on the third
the diagnosis goes up to the human.

## 7. Verdict (mandatory, last line of the gate)

```
GATE: READY            — reviewers run, no confirmed findings open
GATE: NOT-READY — <n> confirmed finding(s) open: <one line each>
```

Only **READY** enables the commit. NOT-READY at the cycle cap → present the
open findings to the human and stop; never "READY with caveats".

Rules: the gate runs on the **integrated** diff (after merging subagent
work), never per subagent. The gate itself makes no design decisions.
