# Copy to <user config directory>/versions/17.0.sh and edit installed paths.
# This trusted user-owned file is loaded only for NEW issues selecting 17.0.
ODOO_PROFILE_VERSION=17.0
ODOO_BIN=/absolute/path/to/odoo17/odoo-bin
ODOO_PYTHON=/absolute/path/to/odoo17-venv/bin/python
ODOO_ADDONS_EXTRA=/absolute/path/to/enterprise17,/absolute/path/to/odoo17/addons,/absolute/path/to/odoo17/odoo/addons
ODOO_TEMPLATE_DB=your_sanitized_odoo17_template
ODOO_FILESTORE_ROOT=/absolute/path/to/odoo17-data/filestore
ODOO_ACCOUNT_MODE=reset
ODOO_ALLOW_UNTESTED=0
# Optional: choose the matching custom-addon branch when creating a worktree.
# ODOO_BASE_REF=origin/17.0
# Optional PostgreSQL host/port/user; credentials still use PG* or .pgpass.
# PGHOST=127.0.0.1
# PGPORT=5432
# PGUSER=odoo
# For a DIFFERENT version: change the profile filename, version, all paths and
# template together. Such versions are NOT certified by this project. Trying
# them requires ODOO_ALLOW_UNTESTED=1 and ODOO_ACCOUNT_MODE=preserve; configure
# suitable credentials/2FA and version-specific acceptance specs yourself.
