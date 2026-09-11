# Copy to ~/.config/odoo-agent/config.sh (or set ODOO_AGENT_CONFIG).
# This is trusted shell code. Keep it private; never commit your real configuration.
# Defaults below respect environment overrides. Use absolute paths.
: "${ODOO_REPO_ROOT:=/absolute/path/to/custom-addons-repo}"
: "${ODOO_BIN:=/absolute/path/to/odoo/odoo-bin}"
: "${ODOO_PYTHON:=/absolute/path/to/venv/bin/python}"
: "${ODOO_ADDONS_EXTRA:=/absolute/path/to/enterprise,/absolute/path/to/odoo/addons,/absolute/path/to/odoo/odoo/addons}"
: "${ODOO_WORKTREE_ROOT:=$(dirname "$ODOO_REPO_ROOT")/worktrees}"
: "${ODOO_AGENT_STATE:=$HOME/.odoo-agent}"
# Optional: autodetected for macOS/Linux when unset; must end in /filestore.
# : "${ODOO_FILESTORE_ROOT:=/absolute/path/to/Odoo/filestore}"
: "${PGHOST:=127.0.0.1}"
: "${PGPORT:=5432}"
: "${PGUSER:=odoo}"
# Prefer ~/.pgpass. If using PGPASSWORD, export it for PostgreSQL clients.
# export PGPASSWORD='set-locally-only'
: "${ODOO_AGENT_ADMIN_PASSWORD:=123}" # local clone's base.user_admin only
: "${ODOO_VERSION:=17.0}" # default for new issues; --odoo-version overrides it
# Optional profiles: <config directory>/versions/17.0.sh, 18.0.sh, etc.
# : "${ODOO_VERSION_PROFILES_DIR:=$HOME/.config/odoo-agent/versions}"
# ODOO_ACCOUNT_MODE defaults to reset for 17.0, preserve for other versions.
: "${ODOO_BASE_REF:=origin/main}"
: "${ODOO_GIT_REMOTE:=origin}"
: "${ODOO_BASE_PORT:=8100}"
: "${ODOO_PORT_SLOTS:=50}"
# Use an installed browser if Playwright browser downloads are unavailable.
# export ODOO_BROWSER_CHANNEL=chrome
# The following are read by the orchestrating agent's review commands.
export ODOO_REVIEW_ASSIGNEE="${ODOO_REVIEW_ASSIGNEE:-your-github-login}"
export ODOO_DELEGATE_SKILLS_ROOT="${ODOO_DELEGATE_SKILLS_ROOT:-$HOME/.agents/skills}"
