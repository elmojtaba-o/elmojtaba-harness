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
  # Missing upstream is unknown, not proof that every commit has been pushed.
  UPSTREAM="$(git -C "$WORKTREE" rev-parse --verify '@{upstream}' 2>/dev/null || true)"
  UNPUSHED=unknown
  if [[ -n "$UPSTREAM" ]]; then UNPUSHED="$(git -C "$WORKTREE" rev-list "${UPSTREAM}..HEAD")"; fi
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
    git -C "$REPO_ROOT" branch -d "$BRANCH" || echo "unmerged branch retained: $BRANCH"
  fi
fi
rm -f "$STATE_FILE"
echo "issue $ISSUE removed"
