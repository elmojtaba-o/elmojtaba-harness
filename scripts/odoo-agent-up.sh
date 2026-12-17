#!/usr/bin/env bash
# Create or resume an issue environment. A failed start retains its checkout/state.
set -euo pipefail
source "$(cd "$(dirname "$0")" && pwd)/odoo-agent-common.sh"
SELECTED_VERSION=''
FAST=yes
MODE_FLAG=''
POSITIONAL=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --odoo-version)
      [[ $# -ge 2 && -z "$SELECTED_VERSION" ]] || die 'supply --odoo-version once with a value'
      SELECTED_VERSION="$(normalize_version "$2")"; shift 2 ;;
    --fast|--regular)
      [[ -z "$MODE_FLAG" ]] || die 'select only one mode'
      MODE_FLAG="$1"
      if [[ "$1" == --regular ]]; then FAST=no; fi
      shift ;;
    --*) die "unknown option: $1" ;;
    *) POSITIONAL+=("$1"); shift ;;
  esac
done
[[ ${#POSITIONAL[@]} -eq 2 ]] || die "usage: $0 <issue-number> <slug> [--odoo-version 17] [--fast|--regular]"
ISSUE="${POSITIONAL[0]}"; SLUG="${POSITIONAL[1]}"
validate_issue "$ISSUE"
[[ "$SLUG" =~ ^[a-z0-9][a-z0-9-]*$ ]] || die 'slug must be lowercase kebab-case'
[[ "$BASE_PORT" =~ ^[0-9]+$ && "$SLOTS" =~ ^[1-9][0-9]*$ ]] || die 'invalid port configuration'
[[ "$BASE_PORT" -ge 1024 && $((BASE_PORT + 2 * SLOTS - 1)) -le 65535 ]] || die 'port range must be within 1024..65535'
[[ "$BASE_PORT" -gt 8069 || $((BASE_PORT + 2 * SLOTS - 1)) -lt 8069 ]] || die 'port range must exclude 8069'
for tool in git psql createdb dropdb lsof curl ps python3; do command -v "$tool" >/dev/null || die "missing dependency: $tool"; done
[[ "$REPO_ROOT" == /* && "$WORKTREE_ROOT" == /* && "$FILESTORE_ROOT" == /* ]] || die 'configure absolute filesystem paths'
STATE_FILE="${STATE_ROOT}/issue-${ISSUE}.env"
lock_issue
RESUMING=no
if [[ -f "$STATE_FILE" ]]; then
  REQUESTED_SLUG="$SLUG"
  load_state
  [[ "$STATE_FORMAT" == 2 ]] || die 'legacy state has no verified runtime identity; clean up the retained issue before creating a versioned instance'
  [[ -z "$SELECTED_VERSION" || "$SELECTED_VERSION" == "$ODOO_VERSION" ]] || die "cannot resume Odoo $ODOO_VERSION as $SELECTED_VERSION"
  SAVED_RUNTIME_VERSION="$ODOO_RUNTIME_VERSION"
  [[ "$SLUG" == "$REQUESTED_SLUG" ]] || die "existing issue uses slug $SLUG"
  [[ "$PHASE" == suspended ]] || die "instance is ${PHASE}; run down --keep-worktree before resuming"
  [[ -d "$WORKTREE" ]] || die 'retained worktree is missing; run down to clear its state'
  [[ "$(git -C "$WORKTREE" branch --show-current)" == "$BRANCH" ]] || die 'retained worktree branch changed'
  RESUMING=yes
else
  select_version_profile "${SELECTED_VERSION:-${ODOO_VERSION:-17.0}}"
  STATE_FORMAT=2
  ODOO_RUNTIME_VERSION=''; TEMPLATE_VERSION=''; GEVENT_OPTION=''
  TEMPLATE_DB="${ODOO_TEMPLATE_DB:-}"
  if [[ -z "$TEMPLATE_DB" && -f "$STATE_ROOT/template-$ODOO_VERSION" ]]; then TEMPLATE_DB="$(cat "$STATE_ROOT/template-$ODOO_VERSION")"; fi
  if [[ -z "$TEMPLATE_DB" && "$ODOO_VERSION" == 17.0 && -f "$STATE_ROOT/template" ]]; then TEMPLATE_DB="$(cat "$STATE_ROOT/template")"; fi
  [[ -n "$TEMPLATE_DB" ]] || die 'set a template with odoo-agent-template.sh set <database>'
  validate_db "$TEMPLATE_DB"
  DB_NAME="${TEMPLATE_DB}_i${ISSUE}"
  validate_db "$DB_NAME"
  HTTP_PORT=$((BASE_PORT + 2 * (ISSUE % SLOTS)))
  GEVENT_PORT=$((HTTP_PORT + 1))
  BRANCH="issue-${ISSUE}-${SLUG}"
  WORKTREE="${WORKTREE_ROOT}/issue-${ISSUE}"
  [[ ! -e "$WORKTREE" ]] || die "worktree exists without state: $WORKTREE; recover it manually"
  CONF="${WORKTREE}/.agent-odoo.conf"
  PID=''; PHASE=creating; DB_CREATED=no; FS_CREATED=no; STARTED=''; MODE=regular
fi
# Probes only: no worktree, database, filestore or process has been created yet.
[[ "$FILESTORE_ROOT" == /* && "${FILESTORE_ROOT##*/}" == filestore ]] || die 'selected profile must use an absolute filestore path ending in /filestore'
validate_runtime_version
if [[ "$RESUMING" == yes && "$SAVED_RUNTIME_VERSION" != "$ODOO_RUNTIME_VERSION" ]]; then
  die "retained runtime changed from $SAVED_RUNTIME_VERSION to $ODOO_RUNTIME_VERSION"
fi
if [[ "$FAST" == yes ]]; then
  # Fast mode: a checkout and branch only. No template probe, clone, filestore
  # or server. The state is saved as suspended, so a later up --regular
  # promotes the same issue to a regular instance.
  if [[ "$RESUMING" == no ]]; then
    mkdir -p "$WORKTREE_ROOT"
    git -C "$REPO_ROOT" fetch "$REMOTE" --quiet
    if git -C "$REPO_ROOT" show-ref --verify --quiet "refs/heads/${BRANCH}"; then
      git -C "$REPO_ROOT" worktree add "$WORKTREE" "$BRANCH"
    else
      git -C "$REPO_ROOT" worktree add -b "$BRANCH" "$WORKTREE" "$BASE_REF"
    fi
  fi
  MODE=fast; PHASE=suspended
  save_state
  printf 'mode %s\nodoo %s\nissue %s\nbranch %s\nworktree %s\ndatabase none (not tested in a database)\n' "$MODE" "$ODOO_RUNTIME_VERSION" "$ISSUE" "$BRANCH" "$WORKTREE"
  exit 0
fi
MODE=regular
validate_template_version
# Serialize simultaneous starts whose issue numbers share a port slot.
SLOT_CANDIDATE="$STATE_ROOT/port-${HTTP_PORT}.lock"
mkdir "$SLOT_CANDIDATE" 2>/dev/null || die "port slot $HTTP_PORT is being allocated"
SLOT_LOCK="$SLOT_CANDIDATE"
printf '%s\n' "$$" > "$SLOT_LOCK/pid"
port_free "$HTTP_PORT" && port_free "$GEVENT_PORT" || die 'HTTP or gevent port is already in use'
pg -d postgres -tAc 'SELECT 1' >/dev/null
if db_exists "$DB_NAME"; then die "database already exists: $DB_NAME; recover with down"; fi
[[ ! -e "$FILESTORE_ROOT/$DB_NAME" ]] || die 'issue filestore already exists; refusing to overwrite it'
db_exists "$TEMPLATE_DB" || die "template database unavailable: $TEMPLATE_DB"
mkdir -p "$WORKTREE_ROOT"
if [[ "$RESUMING" == no ]]; then
  git -C "$REPO_ROOT" fetch "$REMOTE" --quiet
fi
# Save intent before creating any resources so normal failures can be recovered.
PHASE=creating
save_state
rollback() {
  result=$?
  trap - EXIT INT TERM
  if [[ $result -ne 0 ]]; then
    echo 'start failed; releasing runtime and keeping checkout/state for inspection or retry' >&2
    stop_runtime || echo "cleanup incomplete; retry down using $STATE_FILE" >&2
  fi
  release_locks
  exit "$result"
}
trap rollback EXIT
if [[ "$RESUMING" == no ]]; then
  if git -C "$REPO_ROOT" show-ref --verify --quiet "refs/heads/${BRANCH}"; then
    git -C "$REPO_ROOT" worktree add "$WORKTREE" "$BRANCH"
  else
    git -C "$REPO_ROOT" worktree add -b "$BRANCH" "$WORKTREE" "$BASE_REF"
  fi
fi
# Stop only template sessions needed for cloning; never modify template records.
pg -d postgres -q -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '${TEMPLATE_DB}' AND pid <> pg_backend_pid();" >/dev/null
DB_CREATED=yes
save_state
createdb -U "$DB_USER" -h "$DB_HOST" -p "$DB_PORT" -T "$TEMPLATE_DB" "$DB_NAME"
# ---- admin credentials on the CLONE ---------------------------------------
# The template is a production copy, so admin's real password is not the one
# AGENTS.md documents and 2FA may be enrolled: a fresh clone answered
# /web/session/authenticate with AccessDenied, which every spec hits on its
# first line. Reset it here, on the clone only, so the documented credentials
# are true for every instance.
#
# Hash with Odoo's own scheme rather than writing the password in plain text.
# `plaintext` is still an accepted scheme in 17, so a raw value would verify -
# and then be silently rehashed on first login, which reads as corruption.
if [[ "$ODOO_ACCOUNT_MODE" == reset ]]; then
echo "preparing admin credentials on ${DB_NAME} ..."
export ODOO_AGENT_ADMIN_PASSWORD="${ODOO_AGENT_ADMIN_PASSWORD:-123}"
ADMIN_HASH="$("$ODOO_PYTHON" -c "
from passlib.context import CryptContext
import os
print(CryptContext(['pbkdf2_sha512']).hash(os.environ['ODOO_AGENT_ADMIN_PASSWORD']))
")"

# The heredoc is quoted so bash leaves the \$do\$ dollar-quoting alone, and the
# hash travels as a psql variable so it is quoted correctly whatever it contains.
pg -d "$DB_NAME" -q \
     -v hash="$ADMIN_HASH" <<'SQL'
UPDATE res_users SET password = :'hash'
 WHERE id = (SELECT res_id FROM ir_model_data
              WHERE module = 'base' AND name = 'user_admin');

-- totp_secret only exists once auth_totp is installed, and it must be cleared
-- to NULL rather than '': Odoo reads "2FA off" as NULL or the string 'false',
-- so an empty string disables the login challenge yet leaves the user showing
-- as enrolled in Settings.
DO $do$
BEGIN
  IF EXISTS (SELECT 1 FROM information_schema.columns
              WHERE table_name = 'res_users' AND column_name = 'totp_secret') THEN
    UPDATE res_users SET totp_secret = NULL
     WHERE id = (SELECT res_id FROM ir_model_data
                  WHERE module = 'base' AND name = 'user_admin');
  END IF;
END
$do$;
SQL
else
  echo 'preserving template credentials and 2FA on the clone'
fi

if [[ -d "$FILESTORE_ROOT/$TEMPLATE_DB" ]]; then
  FS_CREATED=yes
  save_state
  cp -a "$FILESTORE_ROOT/$TEMPLATE_DB" "$FILESTORE_ROOT/$DB_NAME"
fi
ADDONS="$WORKTREE${ADDONS_EXTRA:+,$ADDONS_EXTRA}"
cat > "$CONF" <<EOF
[options]
db_name = ${DB_NAME}
dbfilter = ^${DB_NAME}\$
db_host = ${DB_HOST}
db_port = ${DB_PORT}
db_user = ${DB_USER}
${DB_PASSWORD:+db_password = ${DB_PASSWORD}}
http_interface = 127.0.0.1
http_port = ${HTTP_PORT}
${GEVENT_OPTION} = ${GEVENT_PORT}
addons_path = ${ADDONS}
data_dir = $(dirname "$FILESTORE_ROOT")
list_db = False
logfile = ${WORKTREE}/.agent-odoo.log
log_level = warn
limit_time_real = 600
EOF
# Require the configured data_dir/filestore layout to match Odoo's own lookup.
[[ "${FILESTORE_ROOT##*/}" == filestore ]] || die 'ODOO_FILESTORE_ROOT must end in /filestore'
nohup "$ODOO_PYTHON" "$ODOO_BIN" -c "$CONF" >"${WORKTREE}/.agent-odoo-start.log" 2>&1 &
PID=$!
STARTED="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
save_state
READY=no
ATTEMPTS="${ODOO_READY_ATTEMPTS:-60}"
[[ "$ATTEMPTS" =~ ^[1-9][0-9]*$ ]] || die 'ODOO_READY_ATTEMPTS must be positive'
for ((attempt=0; attempt<ATTEMPTS; attempt++)); do
  kill -0 "$PID" 2>/dev/null || die "Odoo exited; inspect $WORKTREE/.agent-odoo-start.log"
  if curl --max-time 3 -sf "http://127.0.0.1:${HTTP_PORT}/web/login?db=${DB_NAME}" >/dev/null; then
    READY=yes; break
  fi
  sleep "${ODOO_READY_INTERVAL:-2}"
done
[[ "$READY" == yes ]] || die 'Odoo readiness timeout'
PHASE=running
save_state
trap release_locks EXIT
printf 'odoo %s\nissue %s\nbranch %s\nworktree %s\ndatabase %s\nurl http://127.0.0.1:%s/web/login?db=%s\nready yes\n' "$ODOO_RUNTIME_VERSION" "$ISSUE" "$BRANCH" "$WORKTREE" "$DB_NAME" "$HTTP_PORT" "$DB_NAME"
