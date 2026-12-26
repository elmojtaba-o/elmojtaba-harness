#!/usr/bin/env bash
# Suspend an issue or remove its checkout after review. Never kill by port alone.
set -euo pipefail
source "$(cd "$(dirname "$0")" && pwd)/odoo-agent-common.sh"
[[ $# -ge 1 ]] || die "usage: $0 <issue-number> [--keep-worktree] [--force]"
ISSUE="$1"; shift
validate_issue "$ISSUE"
KEEP=no; FORCE=no
for arg in "$@"; do
  case "$arg" in
    --keep-worktree) KEEP=yes ;;
    --force) FORCE=yes ;;
    *) die "unknown option: $arg" ;;
  esac
done
STATE_FILE="$STATE_ROOT/issue-${ISSUE}.env"
lock_issue
[[ -f "$STATE_FILE" ]] || { echo "no state for issue $ISSUE"; exit 0; }
load_state
stop_runtime
if [[ "$KEEP" == yes ]]; then
  echo "suspended issue $ISSUE; state retained, resume with up $ISSUE $SLUG --$MODE"
  exit 0
fi
if [[ -d "$WORKTREE" ]]; then
  DIRTY="$(git -C "$WORKTREE" status --porcelain)"
  # Commits that no remote branch has, as last fetched. The issue's own remote branch is
  # often deleted after the merge, so its absence says nothing. Without a remote all are unpushed.
  UNPUSHED="$(git -C "$WORKTREE" rev-list HEAD --not --remotes)"
  if [[ "$FORCE" != yes && ( -n "$DIRTY" || -n "$UNPUSHED" ) ]]; then
    echo 'checkout has changes or commits not known to be pushed; retained with state'
    exit 0
  fi
  if [[ "$FORCE" == yes ]]; then
    git -C "$REPO_ROOT" worktree remove --force "$WORKTREE"
  else
    # No silent fallback to --force when Git refuses a normal removal.
    git -C "$REPO_ROOT" worktree remove "$WORKTREE"
  fi
fi
if git -C "$REPO_ROOT" show-ref --verify --quiet "refs/heads/$BRANCH"; then
  if [[ "$FORCE" == yes ]]; then
    git -C "$REPO_ROOT" branch -D "$BRANCH"
  else
    # Git calls a branch merged when only its own remote branch has the commits, and that one
    # may be gone from the server. Delete it here only when another remote branch has them too.
    KEPT_BY="$(git -C "$REPO_ROOT" for-each-ref --contains "$BRANCH" --format='%(refname:lstrip=3)' refs/remotes | grep -vxF "$BRANCH" || true)"
    if [[ -n "$KEPT_BY" ]]; then git -C "$REPO_ROOT" branch -D "$BRANCH"; else echo "unmerged branch retained: $BRANCH"; fi
  fi
fi
rm -f "$STATE_FILE"
echo "issue $ISSUE removed"
