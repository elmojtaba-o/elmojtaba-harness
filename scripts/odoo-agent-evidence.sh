#!/usr/bin/env bash
# Record once at a clean commit; verify the video/metadata pair before sharing.
set -euo pipefail
source "$(cd "$(dirname "$0")" && pwd)/odoo-agent-common.sh"
[[ $# -eq 2 ]] || die "usage: $0 <issue> <spec-path|--verify>"
ISSUE="$1"; SPEC="$2"
validate_issue "$ISSUE"
STATE_FILE="$STATE_ROOT/issue-${ISSUE}.env"
lock_issue
[[ -f "$STATE_FILE" ]] || die 'no issue state'
load_state
cd "$WORKTREE"
OUT_DIR="$WORKTREE/evidence"
RESULTS_DIR="$WORKTREE/.agent-test-results"
FINAL="$OUT_DIR/issue-${ISSUE}-success.webm"
META="$OUT_DIR/issue-${ISSUE}-success.json"
HELPER="$SCRIPT_DIR/odoo-agent-evidence.py"
if [[ "$SPEC" == --verify ]]; then
  python3 "$HELPER" verify "$FINAL" "$META"
  exit 0
fi
# Invalidate the old pair even if this attempt fails a preflight check.
rm -f "$FINAL" "$META"
[[ "$MODE" != fast ]] || die 'fast-mode issue has no database; run up without --fast before recording'
[[ "$PHASE" == running ]] || die 'resume the issue instance before recording'
command -v python3 >/dev/null || die 'python3 is required for evidence metadata'
command -v npx >/dev/null || die 'install Node.js and the project Playwright dependencies'
rm -rf "$RESULTS_DIR"
mkdir -p "$RESULTS_DIR" "$OUT_DIR"
SNAPSHOT="$RESULTS_DIR/commit"
TEMP_VIDEO="$RESULTS_DIR/success.webm.tmp"
TEMP_META="$RESULTS_DIR/success.json.tmp"
cleanup_evidence() {
  result=$?
  if [[ $result -ne 0 ]]; then rm -f "$FINAL" "$META"; fi
  rm -f "$TEMP_VIDEO" "$TEMP_META"
  release_locks
}
trap cleanup_evidence EXIT
python3 "$HELPER" snapshot "$SNAPSHOT"
export ODOO_BASE_URL="http://127.0.0.1:${HTTP_PORT}"
export ODOO_DB="$DB_NAME"
export ODOO_VERSION ODOO_RUNTIME_VERSION
export ODOO_AGENT_ADMIN_PASSWORD="${ODOO_AGENT_ADMIN_PASSWORD:-123}"
npx --no-install playwright test "$SPEC" --output "$RESULTS_DIR/videos" --retries 0 --workers 1
VIDEOS=()
while IFS= read -r video; do VIDEOS+=("$video"); done < <(find "$RESULTS_DIR/videos" -name '*.webm' | sort)
[[ ${#VIDEOS[@]} -gt 0 ]] || die "passing run recorded no video; set Playwright use.video to 'on'"
if [[ ${#VIDEOS[@]} -eq 1 ]]; then
  cp "${VIDEOS[0]}" "$TEMP_VIDEO"
else
  command -v ffmpeg >/dev/null || die 'ffmpeg is required for multiple clips'
  python3 "$HELPER" concat "$RESULTS_DIR/videos" "$RESULTS_DIR/concat.list"
  ffmpeg -y -nostdin -loglevel error -f concat -safe 0 -i "$RESULTS_DIR/concat.list" -c copy -f webm "$TEMP_VIDEO"
fi
[[ -s "$TEMP_VIDEO" ]] || die 'empty success video'
python3 "$HELPER" finalize "$SNAPSHOT" "$TEMP_VIDEO" "$TEMP_META" "$ISSUE" "$DB_NAME" "$SPEC"
mv "$TEMP_VIDEO" "$FINAL"
mv "$TEMP_META" "$META"
printf 'passed %s\nvideo %s\nmetadata %s\nVerify with: %s %s --verify\n' "$SPEC" "$FINAL" "$META" "$0" "$ISSUE"
