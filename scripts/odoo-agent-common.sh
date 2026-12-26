#!/usr/bin/env bash
# Shared configuration and lifecycle helpers. Compatible with Bash 3.2.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CONFIG_FILE="${ODOO_AGENT_CONFIG:-${XDG_CONFIG_HOME:-$HOME/.config}/odoo-agent/config.sh}"
# This is a user-owned shell file, never auto-loaded from a cloned repository.
if [[ -f "$CONFIG_FILE" ]]; then source "$CONFIG_FILE"; fi

# Resolve the main checkout even when invoked from an issue worktree.
COMMON_GIT="$(git -C "$SCRIPT_DIR/.." rev-parse --git-common-dir)"
if [[ "$COMMON_GIT" != /* ]]; then COMMON_GIT="$SCRIPT_DIR/../$COMMON_GIT"; fi
DEFAULT_REPO="$(cd "$COMMON_GIT/.." && pwd)"
REPO_ROOT="${ODOO_REPO_ROOT:-$DEFAULT_REPO}"
WORKTREE_ROOT="${ODOO_WORKTREE_ROOT:-$(dirname "$REPO_ROOT")/worktrees}"
STATE_ROOT="${ODOO_AGENT_STATE:-$HOME/.odoo-agent}"
if [[ "$(uname -s)" == Darwin ]]; then
  DEFAULT_DATA="$HOME/Library/Application Support/Odoo"
else
  DEFAULT_DATA="${XDG_DATA_HOME:-$HOME/.local/share}/Odoo"
fi
FILESTORE_ROOT="${ODOO_FILESTORE_ROOT:-${ODOO_DATA_DIR:-$DEFAULT_DATA}/filestore}"
ODOO_PYTHON="${ODOO_PYTHON:-python3}"
ODOO_BIN="${ODOO_BIN:-}"
ADDONS_EXTRA="${ODOO_ADDONS_EXTRA:-}"
BASE_REF="${ODOO_BASE_REF:-origin/main}"
REMOTE="${ODOO_GIT_REMOTE:-origin}"
BASE_PORT="${ODOO_BASE_PORT:-8100}"
SLOTS="${ODOO_PORT_SLOTS:-50}"
DB_USER="${PGUSER:-odoo}"
DB_HOST="${PGHOST:-127.0.0.1}"
DB_PORT="${PGPORT:-5432}"
DB_PASSWORD="${PGPASSWORD:-}"
umask 077

die() { echo "$*" >&2; exit 1; }
validate_issue() { [[ "$1" =~ ^[1-9][0-9]{0,8}$ ]] || die 'issue must be a positive integer (at most 9 digits)'; }
validate_db() { [[ "$1" =~ ^[a-zA-Z_][a-zA-Z0-9_]*$ && ${#1} -le 63 ]] || die 'database names must be simple SQL identifiers, at most 63 characters'; }
pg() { psql -X -U "$DB_USER" -h "$DB_HOST" -p "$DB_PORT" -v ON_ERROR_STOP=1 "$@"; }
db_exists() {
  local exists
  exists="$(pg -d postgres -tAc "SELECT EXISTS (SELECT 1 FROM pg_database WHERE datname = '$1')")" || die 'database existence check failed'
  [[ "$exists" == t ]]
}
port_free() { ! lsof -iTCP:"$1" -sTCP:LISTEN -t >/dev/null 2>&1; }


normalize_version() {
  [[ "$1" =~ ^[1-9][0-9](\.0)?$ ]] || die 'use a stable Odoo major version, e.g. 17 or 17.0 (SaaS series are not supported)'
  printf '%s.0\n' "${1%%.*}"
}
select_version_profile() {
  ODOO_VERSION="$(normalize_version "$1")"
  local profile="${ODOO_VERSION_PROFILES_DIR:-$(dirname "$CONFIG_FILE")/versions}/${ODOO_VERSION}.sh"
  if [[ -f "$profile" ]]; then
    # A profile must not accidentally inherit a different version's runtime.
    unset ODOO_BIN ODOO_PYTHON ODOO_ADDONS_EXTRA ODOO_TEMPLATE_DB ODOO_FILESTORE_ROOT ODOO_DATA_DIR ODOO_ACCOUNT_MODE
    ODOO_PROFILE_VERSION=''
    source "$profile"
    [[ "$(normalize_version "${ODOO_PROFILE_VERSION:-invalid}")" == "$ODOO_VERSION" ]] || die "profile version does not match $ODOO_VERSION"
    [[ -n "${ODOO_BIN:-}" && -n "${ODOO_PYTHON:-}" && "${ODOO_ADDONS_EXTRA+x}" == x ]] || die 'version profile must define ODOO_BIN, ODOO_PYTHON and ODOO_ADDONS_EXTRA'
  fi
  ODOO_BIN="${ODOO_BIN:-}"
  ODOO_PYTHON="${ODOO_PYTHON:-python3}"
  ADDONS_EXTRA="${ODOO_ADDONS_EXTRA:-}"
  FILESTORE_ROOT="${ODOO_FILESTORE_ROOT:-${ODOO_DATA_DIR:-$DEFAULT_DATA}/filestore}"
  DB_USER="${PGUSER:-odoo}"; DB_HOST="${PGHOST:-127.0.0.1}"; DB_PORT="${PGPORT:-5432}"
  DB_PASSWORD="${PGPASSWORD:-}"
  ODOO_ALLOW_UNTESTED="${ODOO_ALLOW_UNTESTED:-0}"
  if [[ -z "${ODOO_ACCOUNT_MODE:-}" ]]; then
    if [[ "$ODOO_VERSION" == 17.0 ]]; then ODOO_ACCOUNT_MODE=reset; else ODOO_ACCOUNT_MODE=preserve; fi
  fi
  BASE_REF="${ODOO_BASE_REF:-origin/main}"

}
# What `up` asks of the settings. The health check runs these same three functions.
validate_settings() {
  [[ "$BASE_PORT" =~ ^[0-9]+$ && "$SLOTS" =~ ^[1-9][0-9]*$ ]] || die 'invalid port configuration'
  [[ "$BASE_PORT" -ge 1024 && $((BASE_PORT + 2 * SLOTS - 1)) -le 65535 ]] || die 'port range must be within 1024..65535'
  [[ "$BASE_PORT" -gt 8069 || $((BASE_PORT + 2 * SLOTS - 1)) -lt 8069 ]] || die 'port range must exclude 8069'
  [[ "$REPO_ROOT" == /* && "$WORKTREE_ROOT" == /* && "$FILESTORE_ROOT" == /* ]] || die 'configure absolute filesystem paths'
}
validate_target() {
  # Run from the harness's own checkout, the default target would be the harness itself.
  [[ -n "${ODOO_REPO_ROOT:-}" || ! -f "$SCRIPT_DIR/install.py" ]] || die 'set ODOO_REPO_ROOT to the repository with the modules (see odoo-agent-health.py check)'
}
validate_runtime_version() {
  local info
  [[ "$FILESTORE_ROOT" == /* && "${FILESTORE_ROOT##*/}" == filestore ]] || die 'selected profile must use an absolute filestore path ending in /filestore'
  ODOO_VERSION="$(normalize_version "$ODOO_VERSION")"
  if [[ "$ODOO_VERSION" != 17.0 ]]; then
    [[ "$ODOO_ALLOW_UNTESTED" == 1 ]] || die "Odoo $ODOO_VERSION is untested. Explicitly set ODOO_ALLOW_UNTESTED=1 in its profile to try it."
    [[ "$ODOO_ACCOUNT_MODE" == preserve ]] || die 'account reset is validated only for Odoo 17; use ODOO_ACCOUNT_MODE=preserve'
    echo "experimental Odoo $ODOO_VERSION: existing template credentials/2FA will be preserved" >&2
  fi
  [[ "$ODOO_ACCOUNT_MODE" == reset || "$ODOO_ACCOUNT_MODE" == preserve ]] || die 'ODOO_ACCOUNT_MODE must be reset or preserve'
  info="$(python3 "$SCRIPT_DIR/odoo-agent-version.py" --python "$ODOO_PYTHON" --bin "$ODOO_BIN" --expected "$ODOO_VERSION")" || return 1
  IFS=$'\t' read -r ODOO_RUNTIME_VERSION GEVENT_OPTION ODOO_PYTHON ODOO_BIN <<< "$info"
}
validate_template_version() {
  local installed
  installed="$(pg -d "$TEMPLATE_DB" -tAc "SELECT latest_version FROM ir_module_module WHERE name = 'base' AND state = 'installed'")" || die 'cannot read installed base version from template; no resources created'
  [[ "$installed" == "$ODOO_VERSION" || "$installed" == "$ODOO_VERSION".* ]] || die "template version mismatch: selected $ODOO_VERSION, database $TEMPLATE_DB reports ${installed:-no installed base module}"
  if [[ -n "${TEMPLATE_VERSION:-}" && "$TEMPLATE_VERSION" != "$installed" ]]; then
    die "retained template version changed from $TEMPLATE_VERSION to $installed; inspect before recreating this issue"
  fi
  TEMPLATE_VERSION="$installed"
}

# A lock is held for the entire operation, including evidence recording.
# SIGKILL leaves it behind: inspect the recorded PID before manually removing it.
lock_issue() {
  mkdir -p "$STATE_ROOT"
  LOCK_DIR="$STATE_ROOT/issue-${ISSUE}.lock"
  mkdir "$LOCK_DIR" 2>/dev/null || die "issue ${ISSUE} is locked; inspect ${LOCK_DIR}/pid before recovery"
  printf '%s\n' "$$" > "$LOCK_DIR/pid"
  trap 'release_locks' EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
}
release_locks() {
  if [[ -n "${SLOT_LOCK:-}" ]]; then rm -f "$SLOT_LOCK/pid"; rmdir "$SLOT_LOCK" 2>/dev/null || true; fi
  if [[ -n "${LOCK_DIR:-}" ]]; then rm -f "$LOCK_DIR/pid"; rmdir "$LOCK_DIR" 2>/dev/null || true; fi
}
save_state() {
  local key tmp
  tmp="$(mktemp "${STATE_FILE}.XXXXXX")"
  for key in ISSUE SLUG BRANCH WORKTREE DB_NAME TEMPLATE_DB HTTP_PORT GEVENT_PORT PID CONF \
             PHASE DB_CREATED FS_CREATED STARTED REPO_ROOT FILESTORE_ROOT DB_USER DB_HOST DB_PORT ODOO_BIN \
             STATE_FORMAT ODOO_VERSION ODOO_RUNTIME_VERSION TEMPLATE_VERSION ODOO_PYTHON ADDONS_EXTRA \
             GEVENT_OPTION ODOO_ACCOUNT_MODE ODOO_ALLOW_UNTESTED MODE; do
    printf '%s=%q\n' "$key" "${!key}" >> "$tmp"
  done
  mv "$tmp" "$STATE_FILE"
}
load_state() {
  local requested="$ISSUE"
  STATE_FORMAT=1
  source "$STATE_FILE"
  [[ "$ISSUE" == "$requested" ]] || die 'state issue does not match requested issue'
  validate_db "$TEMPLATE_DB"
  validate_db "$DB_NAME"
  [[ "$DB_NAME" == "${TEMPLATE_DB}_i${ISSUE}" ]] || die 'refusing a database outside the issue namespace'
  [[ "$WORKTREE" == /* && "${WORKTREE##*/}" == "issue-${ISSUE}" ]] || die 'invalid worktree in state'
  [[ "$FILESTORE_ROOT" == /* && "$FILESTORE_ROOT" != / ]] || die 'invalid filestore root'
  [[ "$HTTP_PORT" =~ ^[0-9]+$ && "$GEVENT_PORT" =~ ^[0-9]+$ ]] || die 'invalid ports in state'
  # Legacy state from before lifecycle tracking represents a running instance.
  PHASE="${PHASE:-running}"; DB_CREATED="${DB_CREATED:-yes}"; FS_CREATED="${FS_CREATED:-yes}"
  PID="${PID:-}"; STARTED="${STARTED:-}"
  ODOO_VERSION="${ODOO_VERSION:-}"; ODOO_RUNTIME_VERSION="${ODOO_RUNTIME_VERSION:-}"
  TEMPLATE_VERSION="${TEMPLATE_VERSION:-}"; GEVENT_OPTION="${GEVENT_OPTION:-gevent_port}"
  ODOO_ACCOUNT_MODE="${ODOO_ACCOUNT_MODE:-reset}"; ODOO_ALLOW_UNTESTED="${ODOO_ALLOW_UNTESTED:-0}"
  # State written before modes existed always had a database.
  MODE="${MODE:-regular}"
}
stop_runtime() {
  local command tries
  if [[ -n "$PID" ]] && kill -0 "$PID" 2>/dev/null; then
    command="$(ps -p "$PID" -o command=)" || return 1
    # Never kill a recycled PID or an unrelated listener just for using our port.
    [[ "$command" == *"$CONF"* && "$command" == *"$ODOO_BIN"* ]] || {
      echo "PID ${PID} is not the recorded Odoo process; preserving state" >&2; return 1;
    }
    kill "$PID" 2>/dev/null || true
    for tries in 1 2 3 4 5; do
      kill -0 "$PID" 2>/dev/null || break
      sleep 1
    done
    kill -0 "$PID" 2>/dev/null && kill -9 "$PID" 2>/dev/null || true
  fi
  PID=''
  save_state || return 1
  if [[ "$DB_CREATED" == yes ]]; then
    pg -d postgres -q -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '${DB_NAME}' AND pid <> pg_backend_pid();" >/dev/null || return 1
    dropdb -U "$DB_USER" -h "$DB_HOST" -p "$DB_PORT" --if-exists "$DB_NAME" || return 1
    DB_CREATED=no
    save_state || return 1
  fi
  if [[ "$FS_CREATED" == yes ]]; then
    rm -rf "${FILESTORE_ROOT}/${DB_NAME}" || return 1
    FS_CREATED=no
  fi
  PHASE=suspended
  save_state
}
