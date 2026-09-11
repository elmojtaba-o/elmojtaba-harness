#!/usr/bin/env bash
# Select an existing, version-matched template; never migrate or modify its records.
set -euo pipefail
source "$(cd "$(dirname "$0")" && pwd)/odoo-agent-common.sh"
SELECTED_VERSION=''
POSITIONAL=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --odoo-version)
      [[ $# -ge 2 && -z "$SELECTED_VERSION" ]] || die 'supply --odoo-version once with a value'
      SELECTED_VERSION="$(normalize_version "$2")"; shift 2 ;;
    --*) die "unknown option: $1" ;;
    *) POSITIONAL+=("$1"); shift ;;
  esac
done
select_version_profile "${SELECTED_VERSION:-${ODOO_VERSION:-17.0}}"
POINTER="$STATE_ROOT/template-$ODOO_VERSION"
case "${POSITIONAL[0]:-show}" in
  show|check)
    TEMPLATE_DB="${ODOO_TEMPLATE_DB:-}"
    if [[ -z "$TEMPLATE_DB" && -f "$POINTER" ]]; then TEMPLATE_DB="$(cat "$POINTER")"; fi
    if [[ -z "$TEMPLATE_DB" && "$ODOO_VERSION" == 17.0 && -f "$STATE_ROOT/template" ]]; then TEMPLATE_DB="$(cat "$STATE_ROOT/template")"; fi
    [[ -n "$TEMPLATE_DB" ]] || die "no template configured for Odoo $ODOO_VERSION"
    validate_db "$TEMPLATE_DB"
    if [[ "${POSITIONAL[0]:-show}" == check ]]; then
      TEMPLATE_VERSION=''
      validate_template_version
      pg -d postgres -tAc "SELECT pg_size_pretty(pg_database_size('$TEMPLATE_DB'))"
    else
      printf '%s\n' "$TEMPLATE_DB"
    fi
    ;;
  set)
    [[ ${#POSITIONAL[@]} -eq 2 ]] || die "usage: $0 set <database> [--odoo-version 17]"
    TEMPLATE_DB="${POSITIONAL[1]}"
    validate_db "$TEMPLATE_DB"
    TEMPLATE_VERSION=''
    validate_template_version
    mkdir -p "$STATE_ROOT"
    TEMP="$(mktemp "$STATE_ROOT/template.XXXXXX")"
    printf '%s\n' "$TEMPLATE_DB" > "$TEMP"
    mv "$TEMP" "$POINTER"
    echo "template selected for Odoo $ODOO_VERSION; retained issues keep their saved environment"
    [[ -z "${ODOO_TEMPLATE_DB:-}" || "$ODOO_TEMPLATE_DB" == "$TEMPLATE_DB" ]] || echo 'note: ODOO_TEMPLATE_DB in your environment/profile overrides this pointer' >&2
    ;;
  *) die "usage: $0 {show|set <database>|check} [--odoo-version 17]" ;;
esac
