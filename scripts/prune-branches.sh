#!/usr/bin/env bash
set -euo pipefail

export GIT_TERMINAL_PROMPT=0

dry_run=false
[[ "${1:-}" != "--dry-run" ]] || dry_run=true
grace_seconds="${PRUNE_BRANCH_GRACE_SECONDS:-86400}"

touched() {
  local branch=$1 when
  when="$(git reflog show --format=%ct -1 "refs/heads/$branch" 2>/dev/null)" || true
  [[ "$when" =~ ^[0-9]+$ ]] || when="$(git log -1 --format=%ct "$branch" 2>/dev/null)" || true
  [[ "$when" =~ ^[0-9]+$ ]] || when="$(date +%s)"
  printf '%s\n' "$when"
}

should_prune() {
  local branch=$1 upstream
  upstream="$(git for-each-ref --format='%(upstream)' "refs/heads/$branch")"
  [[ -n "$upstream" ]] && return 0
  (( grace_seconds == 0 )) && return 0
  (( $(date +%s) - $(touched "$branch") >= grace_seconds ))
}

fetch() {
  if command -v timeout >/dev/null 2>&1; then
    timeout 20 git fetch "$@"
  else
    git fetch "$@"
  fi
}

prune_branch() {
  local branch=$1 sha
  if $dry_run; then
    printf 'would prune branch %s\n' "$branch"
  elif sha="$(git rev-parse --short "$branch" 2>/dev/null)" &&
    git branch -d -- "$branch" >/dev/null 2>&1; then
    printf 'pruned branch %s (was %s)\n' "$branch" "$sha"
  fi
}

fast_forward_main() {
  local worktree
  worktree="$(git worktree list --porcelain |
    awk '$1 == "worktree" { p = substr($0, 10) } $2 == "refs/heads/main" { print p }')"
  if [[ -n "$worktree" ]]; then
    [[ -z "$(git -C "$worktree" status --porcelain)" ]] &&
      git -C "$worktree" merge --ff-only --quiet origin/main >/dev/null 2>&1 || true
  else
    fetch origin main:main >/dev/null 2>&1 || true
  fi
}

if ! $dry_run; then
  git worktree prune >/dev/null 2>&1 || true
  if ! fetch --prune origin >/dev/null 2>&1; then
    printf 'prune-branches: fetch failed; using existing refs\n' >&2
  fi
  if git show-ref --verify --quiet refs/heads/main; then
    fast_forward_main
  fi
fi

checked_out="$(git worktree list --porcelain | sed -n 's/^branch refs\/heads\///p')"
merged=""
if git show-ref --verify --quiet refs/remotes/origin/main; then
  merged="$(git branch --merged origin/main --format='%(refname:short)')"
fi

while IFS= read -r branch; do
  [[ "$branch" != "main" ]] || continue
  grep -Fxq -- "$branch" <<< "$checked_out" && continue
  grep -Fxq -- "$branch" <<< "$merged" && should_prune "$branch" && prune_branch "$branch"
done < <(git for-each-ref --format='%(refname:short)' refs/heads)

while IFS= read -r ref; do
  remote="${ref#refs/remotes/}"
  remote="${remote%%/*}"
  git remote get-url "$remote" >/dev/null 2>&1 && continue
  if $dry_run; then
    printf 'would prune ref %s\n' "$ref"
  elif git update-ref -d "$ref" >/dev/null 2>&1; then
    printf 'pruned ref %s\n' "$ref"
  fi
done < <(git for-each-ref --format='%(refname)' refs/remotes)
