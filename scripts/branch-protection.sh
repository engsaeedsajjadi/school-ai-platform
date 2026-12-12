#!/usr/bin/env bash
# Branch protection for main as code (SEC-04): .github/rulesets/main.json is a GitHub
# repository ruleset. This script never changes GitHub settings unless the repository owner
# runs `apply` with CONFIRM=main.
#
#   scripts/branch-protection.sh check    every required check is a job in ci.yml (no network; CI runs it)
#   scripts/branch-protection.sh status   what GitHub enforces on main now (read only; needs gh)
#   CONFIRM=main scripts/branch-protection.sh apply   create or update the ruleset (owner, admin token)
set -euo pipefail
cd "$(dirname "$0")/.."
ruleset=.github/rulesets/main.json
repo="${REPO:-engsaeedsajjadi/school-ai-platform}"

required() { jq -r '.rules[] | select(.type == "required_status_checks") | .parameters.required_status_checks[].context' "$ruleset"; }

case "${1:-}" in
  check)
    jq -e '.target == "branch" and .enforcement == "active"' "$ruleset" >/dev/null
    for rule in deletion non_fast_forward pull_request required_status_checks; do
      jq -e --arg r "$rule" 'any(.rules[]; .type == $r)' "$ruleset" >/dev/null ||
        { echo "branch-protection: rule $rule missing" >&2; exit 1; }
    done
    # Job names in ci.yml: the "name:" four spaces in, right under a job id.
    jobs="$(awk '/^  [a-z][a-z0-9-]*:$/ {job=1; next} job && /^    name: / {sub(/^    name: /, ""); print; job=0}' .github/workflows/ci.yml)"
    n=0
    while IFS= read -r check; do
      grep -qxF "$check" <<<"$jobs" || { echo "branch-protection: '$check' is not a job in ci.yml" >&2; exit 1; }
      n=$((n + 1))
    done < <(required)
    [ "$n" -ge 5 ] || { echo "branch-protection: expected 5 required checks, found $n" >&2; exit 1; }
    echo "branch-protection: ruleset OK ($n required checks, all jobs in ci.yml)"
    ;;
  status)
    gh api "repos/$repo/rulesets" --jq '.[] | "\(.id)\t\(.name)\t\(.enforcement)"'
    gh api "repos/$repo/branches/main/protection" >/dev/null 2>&1 &&
      echo "classic branch protection: on" || echo "classic branch protection: off"
    ;;
  apply)
    [ "${CONFIRM:-}" = main ] || { echo "Changes GitHub settings. Run with CONFIRM=main." >&2; exit 2; }
    "$0" check
    id="$(gh api "repos/$repo/rulesets" --jq '.[] | select(.name == "Protect main") | .id')"
    if [ -n "$id" ]; then
      gh api -X PUT "repos/$repo/rulesets/$id" --input "$ruleset" --jq '"updated ruleset \(.id)"'
    else
      gh api -X POST "repos/$repo/rulesets" --input "$ruleset" --jq '"created ruleset \(.id)"'
    fi
    ;;
  *) sed -n '2,8p' "$0" >&2; exit 64 ;;
esac
