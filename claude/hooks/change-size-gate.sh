#!/usr/bin/env bash
# PreToolUse gate: refuse a Bash `git commit` whose commit would change more than 500 lines.
# Big changes were the hardest to review and caused the most back-and-forth; split them instead.
# Generated and lock files do not count. The user can still commit by hand with `! git commit ...`.
set -u
limit=500
input=$(cat)
cmd=$(jq -r '.tool_input.command // ""' <<<"$input" 2>/dev/null)
cwd=$(jq -r '.cwd // ""' <<<"$input" 2>/dev/null)

# Heredoc bodies and quoted text (commit messages) can look like commands, so match on the command without them.
cmd=$(perl -0pe 's/<<-?[ \t]*(["\x27]?)(\w+)\1([^\n]*)\n.*?\n[ \t]*\2[ \t]*(?=\n|$)/$3/gs' <<<"$cmd")
cmd=$(sed -E "s/\"[^\"]*\"//g; s/'[^']*'//g" <<<"$cmd")
git_sub='(^|[^[:alnum:]_./-])git([[:space:]]+(-[Cc][[:space:]]+[^[:space:]]+|-[^[:space:]]+))*[[:space:]]+'
grep -qE "${git_sub}commit([[:space:]]|$)" <<<"$cmd" || exit 0

dir=$(sed -nE 's/.*git[[:space:]]+-C[[:space:]]+([^[:space:]]+).*/\1/p' <<<"$cmd" | head -1)
dir=${dir/#\~/$HOME}
[ -n "$dir" ] || dir=$cwd
git -C "$dir" rev-parse --git-dir >/dev/null 2>&1 || exit 0

base=HEAD
grep -qE -- '--amend' <<<"$cmd" && base=HEAD~1
# `git add` in the same command: the gate cannot tell what will be staged. `commit -a` also takes unstaged tracked changes.
adds=0
grep -qE "${git_sub}add[[:space:]]" <<<"$cmd" && adds=1
if [ "$adds" = 1 ]; then
  jq -n '{hookSpecificOutput: {hookEventName: "PreToolUse", permissionDecision: "deny",
    permissionDecisionReason: "change-size-gate: git add and git commit run in one command, so the gate cannot tell what will be staged. Run git add in one call and git commit in the next; the gate then counts only the staged diff."}}'
  exit 0
fi
if grep -qE "${git_sub}commit[[:space:]](.*[[:space:]])?(-[a-zA-Z]*a[a-zA-Z]*|--all)([[:space:]]|$)" <<<"$cmd"; then
  stat=$(git -C "$dir" diff --numstat "$base" 2>/dev/null)
else
  stat=$(git -C "$dir" diff --cached --numstat "$base" 2>/dev/null)
fi

total=$(awk -F'\t' '
  $1 == "-" { next }
  $3 ~ /(\.pb\.go|\.pb\.yarpc\.go|_mock\.go|(^|\/)mock_[^\/]*\.go|go\.sum|\.lock|package-lock\.json|pnpm-lock\.yaml)$/ { next }
  { n += $1 + $2 } END { print n + 0 }' <<<"$stat")

[ "$total" -gt "$limit" ] || exit 0
jq -n --arg t "$total" --argjson l "$limit" '{hookSpecificOutput: {hookEventName: "PreToolUse", permissionDecision: "deny",
  permissionDecisionReason: "change-size-gate: this commit changes \($t) lines (limit \($l), generated and lock files not counted). Split it into smaller commits or stacked PRs, one idea each. If the user wants it as one commit, they run it themselves with `! git commit ...`."}}'
exit 0
