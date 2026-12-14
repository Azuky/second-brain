#!/bin/bash
# tests/check-content.sh — content checks for the second-brain plugin:
# skills, agents, method docs, vault skeleton and hook references.
# Plain bash, bash 3.2 safe. Usage: bash tests/check-content.sh (exit 0 = all pass)

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$REPO_ROOT" || exit 1

PASS_COUNT=0
FAIL_COUNT=0
pass() { PASS_COUNT=$((PASS_COUNT + 1)); echo "PASS: $1"; }
fail() { FAIL_COUNT=$((FAIL_COUNT + 1)); echo "FAIL: $1"; }

TDIR="$(mktemp -d)" || { echo "FAIL: mktemp -d failed"; exit 1; }
trap 'rm -rf "$TDIR"' EXIT

SKILLS="start close learn kickoff gate new-project setup"
NOMODEL="kickoff new-project setup"

# 1. directories exist
for d in skills agents method vault-skeleton hooks; do
  if [ -d "$d" ]; then pass "dir $d exists"; else fail "dir $d missing"; fi
done

# 2. no unrendered placeholders
hits="$(grep -rn '@@' skills agents method vault-skeleton hooks 2>/dev/null)"
if [ -z "$hits" ]; then pass "no @@ placeholders"; else fail "@@ placeholders found: $hits"; fi

# 3. templates carry no plugin-root reference
hits="$(grep -ln 'CLAUDE_PLUGIN_ROOT' method/*.template.md 2>/dev/null)"
if [ -z "$hits" ]; then pass "templates free of CLAUDE_PLUGIN_ROOT"; else fail "plugin root in templates: $hits"; fi

# 4. no bare slash commands
hits="$(grep -rnE '(^|[^:a-z-])/(start|close|learn|kickoff|gate|new-project)\b' skills agents method 2>/dev/null)"
if [ -z "$hits" ]; then pass "no unprefixed slash commands"; else fail "unprefixed commands: $hits"; fi

# 4b. no sbm install paths
hits="$(grep -rnE '~/\.claude/(commands|agents|hooks)|\./sbm' skills agents method 2>/dev/null)"
if [ -z "$hits" ]; then pass "no sbm install paths"; else fail "sbm paths: $hits"; fi

# 5. skill frontmatter
for s in $SKILLS; do
  f="skills/$s/SKILL.md"
  if [ ! -f "$f" ]; then fail "$f missing"; continue; fi
  fm="$(awk 'NR==1&&$0!="---"{exit} NR>1&&$0=="---"{exit} NR>1{print}' "$f")"
  n="$(printf '%s\n' "$fm" | sed -n 's/^name: *//p' | head -1)"
  d="$(printf '%s\n' "$fm" | sed -n 's/^description: *//p' | head -1)"
  if [ "$n" = "$s" ]; then pass "$s: name matches folder"; else fail "$s: name '$n'"; fi
  if [ -n "$d" ]; then pass "$s: description set"; else fail "$s: description empty"; fi
  has=0; printf '%s\n' "$fm" | grep -q '^disable-model-invocation: true$' && has=1
  want=0; case " $NOMODEL " in *" $s "*) want=1;; esac
  if [ "$has" = "$want" ]; then pass "$s: disable-model-invocation=$want"; else fail "$s: disable-model-invocation expected $want"; fi
done
for f in skills/*/SKILL.md; do
  s="$(basename "$(dirname "$f")")"
  case " $SKILLS " in *" $s "*) ;; *) fail "unexpected skill $s";; esac
done

# 6. agents
for a in implementer tester reviewer-code reviewer-security reviewer-ui reviewer-ux; do
  f="agents/$a.md"
  if [ -f "$f" ] && grep -q "^name: $a$" "$f"; then pass "agent $a"; else fail "agent $a missing or misnamed"; fi
done
hits="$(grep -rn 'subagent_type' skills agents method 2>/dev/null | grep -E 'implementer|tester|reviewer-' | grep -v 'second-brain:')"
if [ -z "$hits" ]; then pass "subagent_type names prefixed"; else fail "unprefixed subagent_type: $hits"; fi

# 6b. gate reviewers: read-only tools, fixed model, shared report format
for spec in reviewer-code:sonnet reviewer-security:opus reviewer-ui:sonnet reviewer-ux:sonnet; do
  a="${spec%%:*}"; m="${spec#*:}"; f="agents/$a.md"
  fm="$(awk 'NR==1&&/^---$/{f=1;next} f&&/^---$/{exit} f' "$f" 2>/dev/null)"
  for k in description tools model; do
    if printf '%s\n' "$fm" | grep -q "^$k: "; then pass "$a: $k"; else fail "$a: $k missing"; fi
  done
  if printf '%s\n' "$fm" | grep -q "^model: $m$"; then pass "$a: model $m"; else fail "$a: model not $m"; fi
  if printf '%s\n' "$fm" | grep '^tools:' | grep -qE '(^|[ ,:])(Edit|Write|NotebookEdit)([ ,]|$)'; then
    fail "$a: has write tools"; else pass "$a: read-only tools"; fi
  for s in 'VERDICT: PASS' 'COVERAGE:' '# REVIEW BRIEF'; do
    if grep -qF "$s" "$f" 2>/dev/null; then pass "$a: has '$s'"; else fail "$a: missing '$s'"; fi
  done
done
for spec in reviewer-code:/code-review reviewer-security:/security-review; do
  a="${spec%%:*}"; c="${spec#*:}"; f="agents/$a.md"
  for t in Skill Agent; do
    if grep '^tools:' "$f" 2>/dev/null | grep -qE "(^|[ ,:])$t([ ,]|$)"; then pass "$a: tool $t"; else fail "$a: tool $t missing"; fi
  done
  if grep -qF "$c" "$f" 2>/dev/null; then pass "$a: runs $c"; else fail "$a: does not run $c"; fi
  if grep -qiE 'fails?.*(own checks|COVERAGE)|COVERAGE.*fail' "$f" 2>/dev/null; then pass "$a: built-in failure rule"; else fail "$a: no built-in failure rule"; fi
done
for spec in "reviewer-ui:no visible change" "reviewer-ux:no user-facing change"; do
  a="${spec%%:*}"; s="${spec#*:}"; f="agents/$a.md"
  for t in 'code only' 'new_page' "$s"; do
    if grep -qiF "$t" "$f" 2>/dev/null; then pass "$a: has '$t'"; else fail "$a: missing '$t'"; fi
  done
done
g=skills/gate/SKILL.md
for s in second-brain:reviewer-code second-brain:reviewer-security second-brain:reviewer-ui second-brain:reviewer-ux \
         '# REVIEW BRIEF' 'Visible' 'did not complete' 'CLAUDE.local.md' 'gate with screens' 'GATE: READY' 'review-checklist.md'; do
  if grep -qF "$s" "$g"; then pass "gate: has '$s'"; else fail "gate: missing '$s'"; fi
done
# final-review fixes: untracked files reach reviewers; screens passes don't share a window; /code-review on the cwd diff
if grep -qF 'git ls-files --others --exclude-standard' "$g" && grep -qF 'Untracked:' "$g"; then pass "gate: untracked files in brief"; else fail "gate: untracked files not in brief"; fi
for a in reviewer-code reviewer-security reviewer-ui reviewer-ux; do
  if grep -qF 'Untracked:' "agents/$a.md"; then pass "$a: reads untracked files"; else fail "$a: ignores untracked files"; fi
done
if grep -qiF 'one after the other' "$g"; then pass "gate: screens passes sequential"; else fail "gate: screens passes run in parallel"; fi
for a in reviewer-ui reviewer-ux; do
  if grep -qF 'pageId' "agents/$a.md"; then pass "$a: targets its own pageId"; else fail "$a: no pageId targeting"; fi
done
if grep -qF '<Effort> <Repo>' agents/reviewer-code.md; then fail "reviewer-code: passes repo path to /code-review"; else pass "reviewer-code: /code-review on cwd diff"; fi
if grep -qE 'Sensitive.*additionally' "$g"; then fail "gate: parent still runs /security-review"; else pass "gate: security via reviewer"; fi
if grep -qE 'max|ultra' agents/reviewer-code.md 2>/dev/null && grep -qF -- '--fix' agents/reviewer-code.md; then
  pass "reviewer-code: forbids max/ultra/--fix"; else fail "reviewer-code: max/ultra/--fix rule missing"; fi

# 7. method docs and skeleton
for m in BRAIN CLAUDE-LOCAL.template CONTEXT.template GRAPHIFY METRICS MODEL-ROUTING MULTI-AGENT PROJECT-BRIEF.template README REVIEW-CHECKLIST.template SKILLS-REGISTRY TASK-BRIEF.template; do
  if [ -s "method/$m.md" ]; then pass "method/$m.md"; else fail "method/$m.md missing"; fi
done
[ -s method/rules.md ] && pass "method/rules.md" || fail "method/rules.md missing"
[ -s vault-skeleton/home.md ] && pass "vault-skeleton/home.md" || fail "vault-skeleton/home.md missing"

# 8. close skill telemetry wording
if grep -q 'CLAUDE_PLUGIN_ROOT}/method/scripts/collect-metrics.sh' skills/close/SKILL.md 2>/dev/null \
   && grep -q 'jq' skills/close/SKILL.md; then pass "close: telemetry gated on jq"; else fail "close: telemetry block"; fi

# 9. hooks.json references existing executable scripts (ruling R2)
refs="$(grep -o 'run-hook\.cmd\\" [a-z-]*' hooks/hooks.json 2>/dev/null | awk '{print $2}' | sort -u)"
if [ -z "$refs" ]; then fail "hooks.json: no script references found"; fi
for r in $refs; do
  if [ -f "hooks/$r" ] && [ -x "hooks/$r" ]; then pass "hook script $r exists+executable"; else fail "hook script $r missing/not executable"; fi
done

# 10. strict plugin validation on an export without untracked local files
if command -v claude >/dev/null 2>&1; then
  EXP="$TDIR/export"; mkdir -p "$EXP"
  git ls-files --cached --others --exclude-standard | grep -v '^CLAUDE\.local\.md$' | grep -v '^\.idea/' | while IFS= read -r p; do
    [ -e "$p" ] || continue
    mkdir -p "$EXP/$(dirname "$p")"; cp -p "$p" "$EXP/$p"
  done
  out="$(cd "$EXP" && claude plugin validate --strict . 2>&1)"; rc=$?
  # ICON_MISSING is tolerated on purpose: the user decided (2026-10-25) to ship
  # the plugin without an icon for now. This is not a temporary gap.
  rest="$(printf '%s\n' "$out" | grep -iE 'warn|error|✘|✗|fail' | grep -v 'ICON_MISSING' | grep -viE 'Validating|passed with|0 error')"
  if [ "$rc" = 0 ] || { printf '%s' "$out" | grep -q 'ICON_MISSING' && [ -z "$rest" ]; }; then
    pass "claude plugin validate --strict (ICON_MISSING tolerated)"
  else fail "strict validate: $out"; fi
else
  echo "SKIP: claude not found; strict validation not run"
fi

# 11. planning flows through superpowers, not native plan mode
hits="$(grep -rniE 'plan mode|plan-mode' method/rules.md skills method/PROJECT-BRIEF.template.md method/MULTI-AGENT.md 2>/dev/null)"
if [ -z "$hits" ]; then pass "no plan mode in rules/skills/templates"; else fail "plan mode mentioned: $hits"; fi
if grep -qiE 'Enter \**plan mode' method/README.md; then fail "README tells to enter plan mode"; else pass "README does not enter plan mode"; fi
for k in 'superpowers:brainstorming' 'superpowers:writing-plans' 'specs/<YYYY-MM-DD>' 'docs/superpowers/' 'quick → `haiku`' 'medium → `sonnet`' 'very thorough → `opus`' 'EnterPlanMode' 'standing instruction' 'open-ended' 'separate brief'; do
  if grep -qF -- "$k" method/rules.md; then pass "rules.md has $k"; else fail "rules.md missing $k"; fi
done
# the spawn override covers implementer/tester too, not only Explore
grep -A4 -F 'standing instruction' method/rules.md | grep -qF 'second-brain:implementer' && pass "override covers implementer" || fail "override covers Explore only"
grep -qF 'a known file or symbol stays inline' method/rules.md && pass "known-file lookup unambiguous" || fail "known-file vs many-files ambiguous"
grep -qF 'superpowers:writing-plans' skills/kickoff/SKILL.md && pass "kickoff uses writing-plans" || fail "kickoff missing writing-plans"
grep -qF 'specs/' skills/new-project/SKILL.md && pass "new-project creates specs/" || fail "new-project missing specs/"
grep -qF 'specs/' method/BRAIN.md && pass "BRAIN.md lists specs/" || fail "BRAIN.md missing specs/"

# 12. autonomy by default: no approval gates on routine steps
hits="$(grep -rniE 'leav(e|es|ing) (the|a) commit message|without (my |your )?(explicit )?(approval|confirmation)|requires? (my )?(explicit )?approval|always with approval|with my OK|git only with your OK' method skills agents hooks README.md 2>/dev/null)"
if [ -z "$hits" ]; then pass "no approval gates on routine steps"; else fail "approval gate wording: $hits"; fi
for s in 'Act, then report' 'Still ask first' 'delivery: ask'; do
  if grep -qF "$s" method/rules.md; then pass "rules: $s"; else fail "rules missing: $s"; fi
done
if grep -qF 'delivery: ask' method/BRAIN.md; then pass "hub template: delivery"; else fail "hub template lacks delivery"; fi
for f in skills/new-project/SKILL.md method/README.md; do
  if grep -qE '`ask`:|"ask": \[' "$f"; then fail "$f still writes an ask list"; else pass "$f: no ask list"; fi
  if grep -qF 'Read(//**/*.pem)' "$f" && ! grep -qF 'Read(**/' "$f"; then pass "$f: new deny set"; else fail "$f: deny list not the new // set"; fi
done
if grep -qF 'Edit(//**/secrets.*/**)' skills/new-project/SKILL.md method/README.md; then pass "deny list complete (secrets Edit)"; else fail "deny list lacks Edit secrets entry"; fi
for f in skills/new-project/SKILL.md method/README.md; do
  n="$(grep -cE '(Read|Edit)\(//\*\*/' "$f")"
  if [ "$n" = 24 ]; then pass "$f: 24 deny lines"; else fail "$f: $n deny lines (want 24)"; fi
done
for s in 'force-push' 'merging a PR/MR'; do
  if grep -qF "$s" method/rules.md; then pass "rules: $s"; else fail "rules missing: $s"; fi
done

echo "---"; echo "passed=$PASS_COUNT failed=$FAIL_COUNT"
[ "$FAIL_COUNT" -eq 0 ]
