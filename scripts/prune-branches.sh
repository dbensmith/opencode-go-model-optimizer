#!/usr/bin/env bash
set -euo pipefail

export GIT_TERMINAL_PROMPT=0

dry_run=false
[[ "${1:-}" != "--dry-run" ]] || dry_run=true

fetch() {
  if command -v timeout >/dev/null 2>&1; then
    timeout 20 git fetch "$@"
  else
    git fetch "$@"
  fi
}

prune_branch() {
  local branch=$1 mode=$2
  if $dry_run; then
    printf 'would prune branch %s\n' "$branch"
  elif git branch "-$mode" -- "$branch" >/dev/null 2>&1; then
    printf 'pruned branch %s\n' "$branch"
  fi
}

fast_forward_main() {
  local worktree
  worktree="$(git worktree list --porcelain |
    awk '$1 == "worktree" { p = substr($0, 10) } $2 == "refs/heads/main" { print p }')"
  if [[ -n "$worktree" ]]; then
    git -C "$worktree" merge --ff-only --quiet origin/main >/dev/null 2>&1 || true
  else
    fetch origin main:main >/dev/null 2>&1 || true
  fi
}

if ! $dry_run; then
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

while IFS=$'\t' read -r branch track; do
  [[ "$branch" != "main" ]] || continue
  grep -Fxq -- "$branch" <<< "$checked_out" && continue
  if [[ "$track" == "[gone]" ]]; then
    prune_branch "$branch" D
  elif grep -Fxq -- "$branch" <<< "$merged"; then
    prune_branch "$branch" d
  fi
done < <(git for-each-ref --format='%(refname:short)%09%(upstream:track)' refs/heads)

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
