#!/usr/bin/env python3
"""Can work start here, which database fits a branch, and what is left over?

  check       harness copy, settings, Odoo, PostgreSQL, template, disk and ports
  templates   the local databases that fit a branch best: --base origin/UAT
  leftovers   issue records, databases, filestores and checkouts nobody uses

It only reads. `leftovers --commands` prints the commands that would remove something;
no option runs them: removing is the user's decision.

Exit codes: 0 fine (warnings included), 1 something stops the work or no database
fits, 2 it could not look. Settings come from the same file as the other scripts.
"""
import argparse
import collections
import concurrent.futures
import datetime
import functools
import importlib.util
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True  # importing the checker must not leave files in the checkout
HERE = Path(__file__).resolve().parent
NOW = datetime.datetime.now()
RECENT = datetime.timedelta(days=2)  # a newer checkout may belong to a session that is working right now
QUIET = datetime.timedelta(days=7)  # a dropped database cannot be fetched again, so it has to be unused for longer
FIELD, ROW = '\x1f', '\x1e'
# What a checkout holds that Git ignores and that anyone can make again.
REMAKE = re.compile(r'(^|/)(node_modules|__pycache__|(\.agent-)?test-results|playwright-report|\.DS_Store|\.agent-odoo[^/]*|[^/]+\.pyc)(/|$)')
ISSUE_DB = re.compile(r'(?P<template>[A-Za-z_]\w*)_i(?P<issue>[1-9]\d{0,8})\Z')
SETTINGS = ('CONFIG_FILE', 'REPO_ROOT', 'WORKTREE_ROOT', 'STATE_ROOT', 'FILESTORE_ROOT', 'ODOO_BIN',
            'ODOO_PYTHON', 'ADDONS_EXTRA', 'BASE_REF', 'REMOTE', 'BASE_PORT', 'SLOTS', 'DB_USER', 'DB_HOST', 'DB_PORT',
            'DB_PASSWORD', 'ODOO_VERSION')
# A settings file may print something: only what `say` writes is read. The three checks are those of odoo-agent-up.sh.
READ_SETTINGS = r'''
exec 3>&1 1>&2
source "$1"
say() { printf '%s=%s\0' "$1" "$2" >&3; }
ask() { local answer; if answer="$( ("$2") 2>&1 )"; then say "$1" ''; else say "$1" "${answer:-it failed}"; fi; }
ask SETTINGS_ERROR validate_settings
ask TARGET_ERROR validate_target
select_version_profile "${2:-${ODOO_VERSION:-17.0}}"
for name in $3; do say "$name" "${!name-}"; done
if [[ "$4" == runtime ]]; then
  runtime() { validate_runtime_version && printf '%s' "$ODOO_RUNTIME_VERSION" >&4; }
  exec 4>&3
  printf 'RUNTIME=' >&3
  if answer="$(runtime 2>&1)"; then printf '\0' >&3; else printf '\0' >&3; say RUNTIME_ERROR "$answer"; fi
fi
'''


def run(*command, timeout=30, **options):
    """The finished process, or None when the program is missing or too slow."""
    try:
        return subprocess.run([str(word) for word in command], capture_output=True, text=True, errors='replace',
                              timeout=timeout, **options)
    except (OSError, subprocess.TimeoutExpired):
        return None


def said(result):
    """Last line of what a failed command said."""
    if result is None:
        return 'it is not installed or gave no answer'
    lines = (result.stderr or result.stdout).strip().splitlines()
    return lines[-1] if lines else f'it ended with code {result.returncode}'


def git(path, *args, timeout=30):
    """Output of a Git command, or None when it failed. Takes no lock in the repository."""
    result = run('git', '-C', path, *args, timeout=timeout, env=dict(os.environ, GIT_OPTIONAL_LOCKS='0', GIT_TERMINAL_PROMPT='0'))
    return result.stdout.strip('\n') if result and not result.returncode else None


def size(count):
    for unit in ('B', 'kB', 'MB', 'GB'):
        if count < 1000:
            break
        count /= 1024
    else:
        unit = 'TB'
    return f'{count:.1f} {unit}' if unit in ('GB', 'TB') and count < 100 else f'{count:.0f} {unit}'


def few(names, limit=6):
    names = list(names)
    return ', '.join(map(str, names[:limit])) + (f' and {len(names) - limit} more' if len(names) > limit else '')


def age(when):
    days = (NOW - when).days
    return 'today' if days < 1 else f'{days} day{"s" * (days != 1)} ago'


def disk(path):
    """Free space where path is, or will be."""
    path = Path(path)
    while not path.exists() and path != path.parent:
        path = path.parent
    return shutil.disk_usage(path)


def modified(path):
    return datetime.datetime.fromtimestamp(Path(path).stat().st_mtime)


class Problem(Exception):
    """It could not look."""


class Settings:
    def __init__(self, version=None, runtime=False):
        result = run('bash', '-c', READ_SETTINGS, 'settings', HERE / 'odoo-agent-common.sh', version or '', ' '.join(SETTINGS),
                     'runtime' if runtime else '', timeout=90)
        if result is None or result.returncode:
            raise Problem(f'the settings cannot be read: {said(result)}')
        values = dict(item.split('=', 1) for item in result.stdout.split('\0') if '=' in item)
        for name in (*SETTINGS, 'SETTINGS_ERROR', 'TARGET_ERROR', 'RUNTIME', 'RUNTIME_ERROR'):
            setattr(self, name.lower(), values.get(name, ''))
        shown = run('bash', HERE / 'odoo-agent-template.sh', 'show', '--odoo-version', self.odoo_version)
        self.template = shown.stdout.split()[-1] if shown and not shown.returncode else ''
        self.template_error = '' if self.template else said(shown)
        self.remotes = {}

    def other_configs(self):
        folder = Path(self.config_file).parent
        return sorted(path for path in folder.glob('*.sh') if path != Path(self.config_file)) if folder.is_dir() else []

    def heads(self, repository):
        """The branches that the remote has now, or None when it does not answer."""
        if repository not in self.remotes:
            listed = git(repository, 'ls-remote', '--heads', self.remote, timeout=20)
            self.remotes[repository] = None if listed is None else {line.split('refs/heads/', 1)[1] for line in listed.splitlines()}
        return self.remotes[repository]

    def query(self, database, sql, timeout=30):
        """Rows of one SELECT, in a session that cannot write; None when it failed (the reason is in self.error)."""
        env = dict(os.environ, **({'PGPASSWORD': self.db_password} if self.db_password else {}))
        result = run('psql', '-X', '-w', '-U', self.db_user, '-h', self.db_host, '-p', self.db_port, '-d', database,
                     '-v', 'ON_ERROR_STOP=1', '-At', '-F', FIELD, '-R', ROW, '-c', sql, timeout=timeout, env=env)
        if result is None or result.returncode:
            self.error = said(result)
            return None
        text = result.stdout[:-1] if result.stdout.endswith('\n') else result.stdout
        return [row.split(FIELD) for row in text.split(ROW)] if text else []


# Issue records ---------------------------------------------------------------------------------------------------

class Record:
    """One issue-N.env, read as text: sourcing it would run whatever it holds."""

    def __init__(self, path):
        self.path, self.root = path, path.parent
        self.values, self.readable = {}, True
        for line in path.read_text(encoding='utf8', errors='replace').splitlines():
            name, found, value = line.partition('=')
            if found and re.fullmatch(r'[A-Z_]+', name):
                try:
                    words = shlex.split(value)
                except ValueError:
                    words = [value, '']
                self.readable &= len(words) < 2 and not value.startswith("$'")
                self.values[name] = words[0] if words else ''
        self.issue = self.values.get('ISSUE') or path.stem.partition('-')[2]
        self.phase = self.values.get('PHASE', 'running')
        self.database, self.template = self.values.get('DB_NAME', ''), self.values.get('TEMPLATE_DB', '')
        self.worktree = Path(self.values['WORKTREE']) if self.values.get('WORKTREE', '').startswith('/') else None
        # The conditions of load_state in odoo-agent-common.sh, and the file must be the one that `down <issue>` reads.
        self.repository = self.values.get('REPO_ROOT', '')
        self.readable &= bool(path.name == f'issue-{self.issue}.env' and (not self.repository or Path(self.repository).is_dir()) and self.worktree and self.worktree.name == f'issue-{self.issue}' and self.template
                              and self.database == f'{self.template}_i{self.issue}')
        self.root_label = '' if path.parent.name == '.odoo-agent' else f' in {path.parent.name}'

    def __str__(self):
        return f'issue {self.issue}{self.root_label}'

    @property
    def drops_database(self):
        """Whether odoo-agent-down.sh would drop the database of its name; one made by hand it leaves."""
        return self.values.get('DB_CREATED') != 'no'

    @property
    def drops_filestore(self):
        return self.values.get('FS_CREATED') != 'no'

    @functools.cached_property
    def process(self):
        """'running' when its Odoo or a script on it runs, 'other' when its process number went to another program, else ''."""
        if live_lock(self.root / f'issue-{self.issue}.lock'):
            return 'running'
        pid = self.values.get('PID', '')
        listed = run('ps', '-p', pid, '-o', 'command=') if pid.isdigit() else None
        if not listed or listed.returncode or not listed.stdout.strip():
            return ''
        return 'running' if self.values.get('CONF') and self.values['CONF'] in listed.stdout else 'other'

    @property
    def alive(self):
        return self.process == 'running'


def live_lock(path):
    try:
        os.kill(int((path / 'pid').read_text()), 0)
    except PermissionError:
        return True
    except (OSError, ValueError):
        return False
    return True


def state_roots(settings):
    """The configured state folder, its neighbours and those in the home folder, such as ~/.odoo-agent-uat."""
    main = Path(settings.state_root)
    found = {main} if main.is_dir() else set()
    for parent in {main.parent, Path.home()}:
        for path in parent.iterdir() if parent.is_dir() else ():
            if (path.name.startswith('.odoo-agent') or path.name.startswith(main.name)) and path.is_dir() and any(path.glob('issue-*.env')):
                found.add(path)
    return sorted(found)


def records(settings):
    return [Record(path) for root in state_roots(settings) for path in sorted(root.glob('issue-*.env'))]


def templates_in_use(settings):
    """Databases that a pointer or a settings file names as the template."""
    names = {settings.template} if settings.template else set()
    for root in state_roots(settings):
        names.update(path.read_text().strip() for path in root.glob('template*') if path.is_file())
    folder = Path(settings.config_file).parent
    for path in (*folder.glob('*.sh'), *folder.glob('versions/*.sh')) if folder.is_dir() else ():
        names.update(re.findall(r'^[^#\n]*ODOO_TEMPLATE_DB(?::?=)["\']?([A-Za-z_]\w*)', path.read_text(encoding='utf8', errors='replace'), re.M))
    return names - {''}


# Databases -------------------------------------------------------------------------------------------------------

Database = collections.namedtuple('Database', 'name bytes busy')


def databases(settings):
    for _ in range(3):  # measuring fails when another session drops a database at that moment
        rows = settings.query('postgres', '''
            SELECT d.datname, coalesce(pg_database_size(d.oid), 0),
                   (SELECT count(*) FROM pg_stat_activity a WHERE a.datid = d.oid AND a.pid <> pg_backend_pid())
              FROM pg_database d
             WHERE NOT d.datistemplate AND d.datallowconn AND d.datname <> 'postgres'
          ORDER BY 1''', timeout=60)
        if rows is not None or 'does not exist' not in settings.error:
            break
    if rows is None:
        raise Problem(f'PostgreSQL does not answer: {settings.error}')
    return {name: Database(name, int(count), int(busy)) for name, count, busy in rows}


# safe: in words, whether a copy of it stays quiet. used: the newest day that somebody or something changed it.
Facts = collections.namedtuple('Facts', 'modules safe used company')


def odoo_facts(settings, name):
    """The Facts of an Odoo database, or None."""
    rows = settings.query(name, '''
        SELECT 'module', name, coalesce(latest_version, '') FROM ir_module_module WHERE state IN ('installed', 'to upgrade')
         UNION ALL SELECT 'neutral', value, '' FROM ir_config_parameter WHERE key = 'database.is_neutralized'
         UNION ALL SELECT 'mail', count(*)::text, '' FROM ir_mail_server WHERE active
         UNION ALL SELECT 'company', name, '' FROM (SELECT name FROM res_company ORDER BY id LIMIT 1) c
         UNION ALL SELECT 'used', coalesce(to_char(greatest(
                (SELECT max(write_date) FROM ir_module_module), (SELECT max(create_date) FROM res_users_log),
                (SELECT max(create_date) FROM ir_attachment), (SELECT max(lastcall) FROM ir_cron),
                (SELECT max(write_date) FROM ir_config_parameter)), 'YYYY-MM-DD'), ''), \'\'''')
    if not rows:
        return None
    single = {row[0]: row[1] for row in rows if row[0] != 'module'}
    safe = 'neutralised' if single.get('neutral', '').lower() in ('true', '1') else \
           'NOT neutralised' if single['mail'] != '0' else 'not marked as neutralised, no mail server'
    return Facts({row[1]: row[2] for row in rows if row[0] == 'module'}, safe, single['used'], single.get('company', ''))


def all_facts(settings, names):
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        return dict(zip(names, pool.map(lambda name: odoo_facts(settings, name), names)))


def branch_modules(settings, ref):
    """The addon modules of a branch, read by the static checker's own code."""
    spec = importlib.util.spec_from_file_location('odoo_agent_check', HERE / 'odoo-agent-check.py')
    checker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checker)
    repository = checker.Git(settings.repo_root)
    tree = checker.Tree(repository, repository.commit(ref))
    tree.git.load(tree.files[folder + '/__manifest__.py'] for folder in tree.dirs.values())
    return tree


class Fit:
    """How the modules of a database compare with those of a branch."""

    def __init__(self, settings, tree, installed):
        self.same, self.older, self.newer = [], [], []
        for name in sorted(tree.dirs.keys() & installed.keys()):
            there, here = tree.parts(tree.version(name)), tree.parts(installed[name])
            (self.same if there == here else self.older if here < there else self.newer).append(name)
        # Modules from elsewhere can only be told from lost ones when the other addon folders are known.
        folders = [Path(folder) for folder in settings.addons_extra.split(',') if folder]
        self.unknown = sorted(name for name in installed if name not in tree.dirs and not any((folder / name).is_dir() for folder in folders)) \
            if folders and all(folder.is_dir() for folder in folders) else []

    @property
    def score(self):
        """An older module can be upgraded. A newer one keeps its columns and data, and no migration runs back."""
        return len(self.same) + len(self.older) - 3 * (len(self.newer) + len(self.unknown)), len(self.same)


# check -----------------------------------------------------------------------------------------------------------

class Report:
    STOPS = {'stop': 'nothing can start', 'regular': 'a regular run cannot start'}

    def __init__(self):
        self.stops = {'stop': [], 'regular': []}

    def add(self, level, area, text, fix=''):
        """level: ok, note, warn, regular (stops a regular run) or stop (stops every run)."""
        if level in self.stops:
            self.stops[level].append(area)
        print(f'  {"STOP" if level in self.stops else level:<5} {area:<13} {text}')
        if fix:
            print(f'  {"":<5} {"":<13} Fix: {fix}')


def check_copy(settings, report):
    home = HERE.parent
    upstream = git(home, 'rev-parse', '--abbrev-ref', '@{upstream}')
    where = f'{home}, {git(home, "branch", "--show-current") or "no branch"} at {git(home, "rev-parse", "--short", "HEAD") or "?"}'
    if not (HERE / 'install.py').exists():
        report.add('note', 'Harness', f'{where}: a copy installed in a repository; whether it is the latest cannot be seen from here')
    elif not upstream:
        report.add('note', 'Harness', f'{where}: this branch follows no remote branch')
    else:
        remote, _, branch = upstream.partition('/')
        listed = git(home, 'ls-remote', remote, 'refs/heads/' + branch, timeout=15)
        latest = listed.split()[0] if listed else ''
        if not latest:
            report.add('note', 'Harness', f'{where}: {upstream} did not answer, so its age is unknown')
        elif git(home, 'merge-base', '--is-ancestor', latest, 'HEAD') is None:
            report.add('warn', 'Harness', f'{where}: {upstream} has a newer version ({latest[:7]})', f'git -C {shlex.quote(str(home))} pull --ff-only')
        else:
            report.add('ok', 'Harness', f'{where}: up to date')
    for folder in ('.claude', '.codex', '.agents'):
        skill = Path.home() / folder / 'skills' / 'elmojtaba-harness' / 'SKILL.md'
        ours = home / 'skills' / 'elmojtaba-harness' / 'SKILL.md'
        if skill.is_file() and ours.is_file() and skill.resolve() != ours.resolve() and skill.read_bytes() != ours.read_bytes():
            report.add('warn', 'Skills', f'~/{folder}/skills uses other texts than these scripts: {skill.resolve().parents[2]}',
                       'use the scripts beside those skills, or update the older one')


def check_target(settings, report):
    """True when there is a repository to work on."""
    if settings.target_error:
        around = git(Path.cwd(), 'rev-parse', '--path-format=absolute', '--git-common-dir')
        hint = shlex.quote(str(Path(around).parent)) if around and Path(around).parent != Path(settings.repo_root) else '/path/to/custom-addons'
        others = settings.other_configs()
        report.add('stop', 'Repository', 'ODOO_REPO_ROOT is not set, and without it an issue would belong to the harness itself',
                   f'export ODOO_REPO_ROOT={hint}' + (f', or ODOO_AGENT_CONFIG={few(others)}' if others else ''))
        return False
    root = settings.repo_root
    if git(root, 'rev-parse', '--git-dir') is None:
        report.add('stop', 'Repository', f'{root} is not a Git repository', 'correct ODOO_REPO_ROOT')
        return False
    base = git(root, 'rev-parse', '--verify', '--quiet', settings.base_ref + '^{commit}')
    if not base:
        report.add('stop', 'Repository', f'{root} has no {settings.base_ref}', 'fetch it, or correct ODOO_BASE_REF')
        return False
    if settings.heads(root) is None:
        report.add('stop', 'Repository', f'{root}: the remote {settings.remote} does not answer, and up fetches from it first', 'check the network, the login and ODOO_GIT_REMOTE')
    fetched = Path(git(root, 'rev-parse', '--path-format=absolute', '--git-common-dir')) / 'FETCH_HEAD'
    report.add('ok', 'Repository', f'{root}, new work starts from {settings.base_ref} at {base[:8]}, '
               + (f'fetched {age(modified(fetched))}' if fetched.exists() else 'never fetched'))
    # Issue checkouts are cut from the base, so its copies of the scripts are the ones an agent finds there.
    old = [path.name for path in sorted(HERE.glob('odoo-agent-*'))
           if (there := git(root, 'rev-parse', '--verify', '--quiet', f'{base}:scripts/{path.name}')) and there != git(HERE, 'hash-object', path)]
    if old:
        report.add('warn', 'Script copies', f'{settings.base_ref} carries other versions of {few(old)}',
                   f'run the scripts in {HERE}, not those in the repository')
    return True


def last_settings(settings):
    """Export lines from the newest issue record that worked, for the same repository if there is one."""
    good = [record for record in records(settings) if record.readable and Path(record.values.get('ODOO_BIN') or '/-').is_file()]
    good = [record for record in good if record.values.get('REPO_ROOT') == settings.repo_root] or good if settings.target_error else \
           [record for record in good if record.values.get('REPO_ROOT') == settings.repo_root]
    if not good:
        return ''
    record = max(good, key=lambda record: record.path.stat().st_mtime)
    wanted = {'ODOO_REPO_ROOT': 'REPO_ROOT', 'ODOO_BIN': 'ODOO_BIN', 'ODOO_PYTHON': 'ODOO_PYTHON', 'ODOO_ADDONS_EXTRA': 'ADDONS_EXTRA'}
    return f'issue {record.issue} used: export ' + ' '.join(f'{name}={shlex.quote(record.values[key])}' for name, key in wanted.items() if record.values.get(key))


def check_runtime(settings, report):
    missing = [tool for tool in ('git', 'psql', 'createdb', 'dropdb', 'lsof', 'curl', 'ps', 'python3') if not shutil.which(tool)]
    if missing:
        report.add('stop', 'Programs', f'missing: {few(missing)}', 'install them; the scripts refuse to start without them')
    if settings.runtime_error:
        report.add('stop', 'Odoo', settings.runtime_error.splitlines()[-1] + ('' if settings.odoo_bin else ' (ODOO_BIN is not set)'),
                   last_settings(settings) or f'set the paths in {settings.config_file} (see scripts/odoo-agent-config.example.sh)')
    else:
        report.add('ok', 'Odoo', f'{settings.runtime} with {settings.odoo_python}')
    folders = [folder for folder in settings.addons_extra.split(',') if folder]
    lost = [folder for folder in folders if not (folder.startswith('/') and Path(folder).is_dir())]
    if lost:
        report.add('regular', 'Addon folders', f'not an absolute path to a folder: {few(lost)}', 'correct ODOO_ADDONS_EXTRA')
    elif not folders:
        report.add('warn', 'Addon folders', 'ODOO_ADDONS_EXTRA is empty: only the modules of the repository would load', 'set it to the other addon folders, unless this repository needs none')


def check_database(settings, report, target):
    if not settings.template:
        report.add('stop', 'Template', settings.template_error, 'odoo-agent-template.sh set <database>')
    server = settings.query('postgres', '''SELECT current_setting('server_version'), rolcreatedb OR rolsuper FROM pg_roles WHERE rolname = current_user''')
    if not server:
        report.add('regular', 'PostgreSQL', f'{settings.db_user} at {settings.db_host}:{settings.db_port}: {settings.error}', 'start it, or correct the PG settings or ~/.pgpass')
        return
    version, may_create = server[0]
    report.add('ok' if may_create == 't' else 'regular', 'PostgreSQL', f'{version} at {settings.db_host}:{settings.db_port}'
               + ('' if may_create == 't' else f'; {settings.db_user} may not create databases'))
    if not settings.template:
        return
    everything = databases(settings)
    if settings.template not in everything:
        report.add('regular', 'Template', f'{settings.template} does not exist here', 'odoo-agent-health.py templates --base <branch>, then odoo-agent-template.sh set')
        return
    fits, facts = run('bash', HERE / 'odoo-agent-template.sh', 'check', '--odoo-version', settings.odoo_version), odoo_facts(settings, settings.template)
    if fits is None or fits.returncode or not facts:
        report.add('regular', 'Template', said(fits) if fits is None or fits.returncode else f'{settings.template} cannot be read: {settings.error}', 'choose another one')
        return
    mine = settings.query('postgres', f"""SELECT 1 FROM pg_database d, pg_roles r WHERE d.datname = '{settings.template}' AND r.rolname = current_user
                                           AND (r.rolsuper OR d.datistemplate OR pg_has_role(d.datdba, 'USAGE'))""")
    if not mine:
        report.add('regular', 'Template', f'{settings.db_user} does not own {settings.template} and may not copy it', 'choose one of its own')
    base = everything[settings.template]
    report.add('ok', 'Template', f'{settings.template}, {size(base.bytes)}' + f', last used {facts.used or "never"}, {facts.safe}')
    if facts.safe.startswith('NOT'):
        report.add('warn', 'Template', f'{settings.template} has active mail servers and is not neutralised: a copy of it can send real mail',
                   'choose a neutralised copy; never neutralise the only copy of your data')
    if target:
        tree = branch_modules(settings, settings.base_ref)
        fit = Fit(settings, tree, facts.modules)
        shared = len(fit.same) + len(fit.older) + len(fit.newer)
        if fit.newer or fit.unknown:
            report.add('warn', 'Template', f'{settings.template} does not match {settings.base_ref}: '
                       + '; '.join(filter(None, [fit.newer and f'newer there: {few(fit.newer)}', fit.unknown and f'not in the branch: {few(fit.unknown)}'])),
                       f'odoo-agent-health.py templates --base {settings.base_ref}')
        if not shared:
            report.add('warn', 'Template', f'{settings.template} has none of the {len(tree.dirs)} modules of {settings.base_ref} installed: a test starts without your modules and data',
                       f'odoo-agent-health.py templates --base {settings.base_ref}')
        elif fit.older:
            report.add('warn', 'Template', f'{len(fit.older)} of its {shared} modules are older than {settings.base_ref}, which has {len(tree.dirs)}',
                       f'odoo-agent-health.py templates may name a fresher one; with this one, upgrade them in the issue database first: -u {",".join(fit.older)}')
        elif not fit.newer:
            report.add('ok', 'Template', f'its {shared} modules are at the version of {settings.base_ref}, which has {len(tree.dirs)}')
    # A normal copy also writes about as much again to the log, up to its limit.
    filestore = Path(settings.filestore_root) / settings.template
    need = base.bytes + (folder_sizes([filestore])[filestore] if filestore.is_dir() else 0)
    where = settings.query('postgres', "SELECT current_setting('data_directory', true)")
    local = settings.db_host in ('127.0.0.1', 'localhost', '::1') or settings.db_host.startswith('/')
    try:
        free = disk(where[0][0] if local and where and where[0][0] else settings.worktree_root).free
    except OSError:
        free = disk(settings.worktree_root).free
    text = f'{size(free)} free, a copy of the template needs {size(need)}'
    if not local:
        report.add('note', 'Disk', f'{text}; the database server is another computer, look there too')
    elif free < need:
        report.add('regular', 'Disk', text, 'odoo-agent-health.py leftovers')
    else:
        report.add('warn' if free < 1.5 * need + 5e9 else 'ok', 'Disk', text, 'odoo-agent-health.py leftovers' if free < 1.5 * need + 5e9 else '')


def check_ports(settings, report):
    if settings.settings_error:
        return
    first, slots = int(settings.base_port), int(settings.slots)
    rows = run('lsof', '-nP', '-iTCP', '-sTCP:LISTEN', '-Fpn')
    busy, pid = {}, ''
    for line in rows.stdout.splitlines() if rows else ():
        if line.startswith('p'):
            pid = line[1:]
        elif line.startswith('n') and line.rpartition(':')[2].isdigit() and first <= int(line.rpartition(':')[2]) < first + 2 * slots:
            busy[int(line.rpartition(':')[2])] = pid
    found = records(settings)
    running = {record.values.get('HTTP_PORT'): record for record in found if record.phase != 'suspended' and record.alive}
    taken = sorted({port - (port - first) % 2 for port in busy})
    texts = [f'{port} by {running[str(port)]}' if str(port) in running else f'{port} by process {busy.get(port) or busy.get(port + 1)}' for port in taken]
    report.add('ok' if len(texts) == len(running) else 'note', 'Ports', f'taken: {few(texts)}. An issue N needs {first} + 2 x (N mod {slots}).' if texts else f'{first} to {first + 2 * slots - 1} are free')
    locks = [path for root in state_roots(settings) for path in root.glob('*.lock') if not live_lock(path)]
    if locks:
        report.add('warn', 'Locks', f'left by a script that no longer runs: {few(locks)}', 'they block up and down; see leftovers')
    dead = [record for record in found if record.phase != 'suspended' and record.worktree and record.worktree.is_dir() and not record.alive]
    if dead:
        report.add('warn', 'Issues', f'recorded as running, but their Odoo is not: {few(dead)}', 'if no other session is on it: odoo-agent-down.sh <issue> --keep-worktree with ODOO_AGENT_STATE set to its folder, then up again')


def check_helpers(report):
    login = run('gh', 'auth', 'status', timeout=15)
    if login is None or login.returncode:
        report.add('warn', 'GitHub', 'gh is missing or not logged in: no issue can be read and no PR opened', 'gh auth login (the user does this)')
    missing = [f'{tool} ({use})' for tool, use in (('npm', 'browser tests and guide PDFs'), ('ffmpeg', 'joining videos')) if not shutil.which(tool)]
    if missing:
        report.add('note', 'Programs', f'missing: {few(missing)}')


def cmd_check(args):
    settings, report = Settings(args.odoo_version, runtime=True), Report()
    print(f'Harness health on {NOW:%Y-%m-%d}. Settings: ' + (settings.config_file if Path(settings.config_file).is_file() else f'no file at {settings.config_file}, only the environment'))
    if settings.settings_error:
        report.add('stop', 'Settings', settings.settings_error, 'correct the settings; odoo-agent-up.sh refuses them')
    check_copy(settings, report)
    target = check_target(settings, report)
    check_runtime(settings, report)
    check_database(settings, report, target)
    check_ports(settings, report)
    check_helpers(report)
    stop, regular = (sorted(set(names)) for names in report.stops.values())
    print(f'\nFast work can start: {"no, because of " + few(stop) if stop else "yes"}')
    print(f'Regular work can start: {"no, because of " + few(sorted({*stop, *regular})) if stop or regular else "yes"}')
    return 1 if stop or regular else 0


# templates -------------------------------------------------------------------------------------------------------

def cmd_templates(args):
    settings = Settings(args.odoo_version)
    if settings.target_error:
        raise Problem('set ODOO_REPO_ROOT to the repository first')
    base = args.base or settings.base_ref
    tree, everything = branch_modules(settings, base), databases(settings)
    found = []
    for name, fact in all_facts(settings, everything).items():
        if fact and (fact.modules.get('base', '') + '.').startswith(settings.odoo_version + '.'):
            fit = Fit(settings, tree, fact.modules)
            if fit.same or fit.older:
                found.append((fit, everything[name], fact))
    if not found:
        print(f'No Odoo {settings.odoo_version} database here has a module of {base}.')
        return 1
    found.sort(key=lambda item: item[0].score, reverse=True)
    print(f'Databases compared with {base} ({len(tree.dirs)} modules), best first:\n')
    for fit, database, fact in found[:5]:
        print(f'  {database.name}: {len(fit.same)} modules the same, {len(fit.older)} older, {len(fit.newer)} newer, {len(fit.unknown)} not in the branch')
        print('      ' + ', '.join(filter(None, [size(database.bytes), fact.used and f'last used {fact.used}',
                                                 fact.safe, ISSUE_DB.match(database.name) and 'the copy of an issue, it can disappear',
                                                 database.busy and 'in use now'])))
        for title, names in (('newer', fit.newer), ('not in the branch', fit.unknown)):
            if names:
                print(f'      {title}: {few(names, 10)}')
    best, name = found[0][0], found[0][1].name
    upgrade = f' Upgrade the older modules in the issue database first: -u {",".join(best.older)}' if best.older else ''
    if best.newer or best.unknown:
        print(f'\nNone fits {base}. Upgrading cannot take a newer module back: its columns and data stay. Ask the user before '
              f'testing on {name}; such a test proves nothing about the modules named there.{upgrade}')
        return 1
    print(f'\n{name} fits.{upgrade}')
    return 0


# leftovers -------------------------------------------------------------------------------------------------------

def folder_sizes(paths):
    """Bytes of each folder; 0 when du needs too long."""
    def one(path):
        result = run('du', '-sk', path, timeout=60)
        return int(result.stdout.split()[0]) * 1024 if result and result.stdout[:1].isdigit() else 0
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        return dict(zip(paths, pool.map(one, paths)))


class Programs:
    """What this user's programs are working on right now."""

    def __init__(self):
        folders, commands = run('lsof', '-a', '-u', str(os.getuid()), '-d', 'cwd', '-Fn'), run('ps', '-axww', '-o', 'command=')
        # lsof writes other letters than ASCII as \\xc3\\xa9.
        plain = lambda name: re.sub(rb'\\x([0-9a-f]{2})', lambda found: bytes([int(found[1], 16)]), name.encode()).decode('utf8', 'replace')
        self.folders = [Path(plain(line[1:])) for line in folders.stdout.splitlines() if line.startswith('n/')] if folders else []
        self.commands = commands.stdout if commands else ''
        self.known = bool(self.folders and self.commands)

    def use(self, path):
        real = path.resolve()
        return any(real == folder or real in folder.parents for folder in self.folders) or f'{real}/' in self.commands or f'{path}/' in self.commands


def merged_into(settings, repository, commit, branch):
    """The remote branch, not the issue's own, that has this commit and still exists; or ''."""
    own, alive = f'{settings.remote}/{branch}', settings.heads(repository) or ()
    found = [name for name in (git(repository, 'for-each-ref', '--contains', commit, '--format=%(refname:lstrip=2)', f'refs/remotes/{settings.remote}/') or '').splitlines()
             if name != own and not re.search(r'/issue-\d', name) and name.partition('/')[2] in alive]
    return settings.base_ref if settings.base_ref in found else found[0] if found else ''


def checkout_state(settings, path, repository, programs):
    """('safe' | 'look' | 'keep', reason, files that exist only there) of a checkout."""
    changes, head, folder = git(path, 'status', '--porcelain', '--ignored', '--untracked-files=normal'), git(path, 'rev-parse', 'HEAD'), git(path, 'rev-parse', '--absolute-git-dir')
    if changes is None or not head or not folder:
        return 'look', 'Git cannot read it', []
    dirty = [line[3:] for line in changes.splitlines() if not line.startswith('!!')]
    kept = [line[3:].strip('"') for line in changes.splitlines() if line.startswith('!!') and not REMAKE.search(line[3:].strip('"'))]
    if dirty:
        return 'keep', f'{len(dirty)} uncommitted change{"s" * (len(dirty) != 1)}', []
    if any((Path(folder) / name).exists() for name in ('MERGE_HEAD', 'CHERRY_PICK_HEAD', 'REVERT_HEAD', 'BISECT_LOG', 'rebase-merge', 'rebase-apply')):
        return 'keep', 'a merge or rebase is not finished', []
    if programs.use(path):
        return 'keep', 'a program is working in it', []
    if settings.heads(repository) is None:
        return 'look', f'the remote {settings.remote} does not answer, so nobody can tell whether it is merged', []
    branch = git(path, 'branch', '--show-current')
    into = merged_into(settings, repository, head, branch)
    if not into:
        pushed = branch in settings.heads(repository) and git(repository, 'for-each-ref', '--contains', head, f'refs/remotes/{settings.remote}/{branch}')
        return 'keep', 'its commits are pushed but not merged' if pushed else 'it has commits that no branch of the remote has', []
    if not programs.known:
        return 'look', f'merged into {into}, but it cannot be seen whether a program is working in it', []
    logged = re.search(r'\{(\d+)\}', git(path, 'log', '-g', '-1', '--format=%gd', '--date=unix', 'HEAD') or '')
    if not logged or NOW - datetime.datetime.fromtimestamp(int(logged[1])) < RECENT:
        return 'look', f'merged into {into}, but used in the last two days', []
    if head in (git(repository, 'rev-list', '--first-parent', '-n', '3000', f'refs/remotes/{into}') or '').split():
        return 'look', f'no commit of its own on top of {into}: new, or never used', []
    if (path / '.gitmodules').exists():
        return 'look', f'merged into {into}, but it has submodules, which Git does not remove', []
    # Files that Git was told not to look at: an edit in them does not show as a change.
    kept += [line[2:] for line in (git(path, 'ls-files', '-v') or '').splitlines() if line[0].islower() or line[0] == 'S']
    if kept:
        return 'look', f'merged into {into}, but holds {len(kept)} file{"s" * (len(kept) != 1)} that Git ignores and that exist only there', kept
    return 'safe', f'clean and merged into {into}', []


Item = collections.namedtuple('Item', 'kind name bytes reason files', defaults=((),))
PLURAL = {'database': 'databases', 'checkout': 'checkouts', 'issue record': 'issue records', 'filestore': 'filestores', 'lock': 'locks', 'checkout entry': 'checkout entries'}


class Leftovers:
    """Every leftover once, with a verdict. When in doubt, the user looks first."""

    def __init__(self, settings):
        self.settings, self.items = settings, {'safe': [], 'look': [], 'keep': []}
        self.commands = []  # (what it removes, command)
        self.found, self.everything = records(settings), databases(settings)
        self.facts = all_facts(settings, self.everything)
        self.owners = collections.defaultdict(list)  # database -> the records that name it
        for record in self.found:
            if record.readable:
                self.owners[record.database].append(record)
        self.here = {record for record in self.found if record.readable and record.worktree.is_dir()}
        self.bases = {record.template for record in self.here}
        self.chosen = templates_in_use(settings)
        self.branches = {}  # repository -> its local branches
        self.dropped = set()  # the databases that the printed commands drop

    def add(self, level, item, command=''):
        self.items[level].append(item)
        if level == 'safe' and command:
            self.commands.append((f'{item.kind} {item.name}', command))

    def script(self, record):
        """With its state folder in the command itself: the same number in another folder is another issue."""
        wanted = {'ODOO_AGENT_STATE': record.root, 'ODOO_REPO_ROOT': record.repository or self.settings.repo_root}
        if Path(self.settings.config_file).is_file():
            wanted['ODOO_AGENT_CONFIG'] = self.settings.config_file
        return ' '.join(f'{name}={shlex.quote(str(value))}' for name, value in wanted.items()) + f' bash {shlex.quote(str(HERE / "odoo-agent-down.sh"))} {record.issue}'

    def in_use(self, name):
        """Why this database is not a leftover, or ''."""
        match, database = ISSUE_DB.match(name), self.everything[name]
        relatives = self.owners[name] or [record for record in self.found if match and record.issue == match['issue']]
        running = [record for record in relatives if record.alive]
        # Copies that a session made beside the one of the issue, such as main_i7 and main_i7_before.
        beside = [other for other in self.everything.values() if other.busy and other.name != name
                  and (match and other.name.startswith(name + '_') or name.startswith(other.name + '_') and ISSUE_DB.match(other.name))]
        return 'new issues start from it' if name in self.chosen else 'kept issues start from it' if name in self.bases else \
               'a program is connected to it now' if database.busy else f'{running[0]} is running' if running else \
               f'{beside[0].name} beside it is in use now' if beside else ''

    def recently_used(self, name):
        fact = self.facts[name]
        if not fact or not fact.used:
            return 'it cannot be seen when it was last used'
        return f'it was used on {fact.used}' if NOW - datetime.datetime.fromisoformat(fact.used) < QUIET else ''

    def obstacle(self, record):
        """Why odoo-agent-down.sh must not be run for this record without looking, or ''."""
        if record.process == 'other':
            return 'its process number now belongs to another program, so odoo-agent-down.sh refuses'
        if NOW - modified(record.path) < RECENT:
            return 'its record changed in the last two days'
        if not record.drops_database and not record.drops_filestore:
            return ''
        server = lambda host, port: ('127.0.0.1' if host in ('localhost', '::1') else host, port)
        theirs = server(record.values.get('DB_HOST') or self.settings.db_host, record.values.get('DB_PORT') or self.settings.db_port)
        if theirs != server(self.settings.db_host, self.settings.db_port):
            return f'its database is on another server, {":".join(theirs)}, where this report did not look'
        if record.database not in self.everything:
            return ''
        others = [other for other in self.owners[record.database] if other is not record and other in self.here]
        reason = self.in_use(record.database) or (f'{others[0]} has the same one' if others else '') or self.recently_used(record.database)
        return f'its database {record.database} may be needed: {reason}' if reason else ''

    def unmerged(self, record):
        """Whether its local branch is still there with commits that no lasting branch of the remote has."""
        repository, branch = record.repository or self.settings.repo_root, record.values.get('BRANCH', '')
        if repository not in self.branches:
            listed = git(repository, 'for-each-ref', '--format=%(objectname) %(refname:lstrip=2)', 'refs/heads') or ''
            self.branches[repository] = {name: commit for commit, _, name in (line.partition(' ') for line in listed.splitlines())}
        commit = self.branches[repository].get(branch)
        return bool(commit and not merged_into(self.settings, repository, commit, branch))

    def judge_records(self, programs, locked, sizes):
        for record in self.found:
            if not record.readable:
                self.add('look', Item('issue record', record, 0, 'this report cannot read it; look at it before anything else'))
                continue
            obstacle, kept = self.obstacle(record), []
            if record in self.here:
                kind, count = 'checkout', sizes[record.worktree]
                level, reason, kept = ('keep', 'its Odoo is running', []) if record.alive else \
                    ('keep', 'locked in Git', []) if record.worktree.resolve() in locked else \
                    checkout_state(self.settings, record.worktree, record.repository or self.settings.repo_root, programs)
            else:
                filestore = Path(record.values.get('FILESTORE_ROOT') or self.settings.filestore_root) / record.database
                left = filestore.is_dir() and record.drops_filestore and record.database not in self.everything
                if left:
                    self.attached.add(filestore)
                kind, count = 'issue record', folder_sizes([filestore])[filestore] if left else 0
                level, reason = ('keep', 'a script is working on it') if record.alive else \
                    ('look', f'its checkout is gone, but its branch {record.values.get("BRANCH")} is not merged') if self.unmerged(record) else \
                    ('safe', 'its checkout is gone' + (', a filestore is left' if left else ''))
            if level == 'safe' and obstacle:
                level, reason = 'look', f'{reason}, but {obstacle}'
            self.add(level, Item(kind, record, count, reason, kept), self.script(record))
            if level == 'safe' and record.drops_database and record.database in self.everything:
                self.dropped.add(record.database)
                self.items['safe'].append(Item('database', record.database, self.everything[record.database].bytes,
                                               f'goes with {record}, last used {self.facts[record.database].used}'))

    def judge_databases(self):
        """Returns the databases that have nothing to do with an issue."""
        strangers = []
        for name, database in self.everything.items():
            if name in self.dropped:
                continue
            match, owners = ISSUE_DB.match(name), self.owners[name]
            family = re.match(r'(.+_i[1-9]\d{0,8})_', name)
            same = [record for record in self.found if match and record.issue == match['issue']]
            used, recent = self.in_use(name), self.recently_used(name)
            if used:
                level, reason = 'keep', used
            elif owners:
                made = [record for record in owners if record.drops_database]
                level = 'keep' if recent else 'look'
                reason = f'{"the copy" if made else "made by hand for a copy"} of {owners[0]}, which is not running' + (f'; {recent}' if recent else '')
                if made and owners[0] in self.here:
                    reason += '; down with --keep-worktree drops it and keeps the checkout'
            elif match and (same or match['template'] in self.everything) or family and family[1] in self.owners:
                level, reason = 'look', 'named like the copy of an issue, but no record made it' + (f'; same number as {same[0]}' if same else '') + (f'; {recent}' if recent else '')
            else:
                strangers.append(database)
                continue
            self.add(level, Item('database', name, database.bytes, reason))
        return strangers

    def judge(self):
        settings, self.attached = self.settings, set()
        mine = {record.worktree.resolve() for record in self.found if record.worktree}
        checkouts = list_checkouts(settings.repo_root)
        mine.add(Path(settings.repo_root).resolve())
        spare = [Path(item['worktree']) for item in checkouts[1:] if 'prunable' not in item and Path(item['worktree']).resolve() not in mine]
        # Checkouts under a hidden folder belong to another tool, such as an editor or an agent app.
        self.other_tool = [path for path in spare if any(part.startswith('.') for part in path.parts)]
        spare = [path for path in spare if path not in self.other_tool]
        root = Path(settings.filestore_root)
        lost = [path for path in root.iterdir() if path.is_dir() and path.name not in self.everything] if root.is_dir() else []
        self.sizes = sizes = folder_sizes(sorted({*(record.worktree for record in self.here), *spare, *self.other_tool, *lost}))
        programs, locked = Programs(), {Path(item['worktree']).resolve() for item in checkouts if 'locked' in item}

        self.judge_records(programs, locked, sizes)
        repository = shlex.quote(settings.repo_root)
        for path in spare:
            level, reason, kept = ('keep', 'locked in Git', []) if path.resolve() in locked else checkout_state(settings, path, settings.repo_root, programs)
            self.add(level, Item('checkout', path, sizes[path], reason, kept), f'git -C {repository} worktree remove {shlex.quote(str(path))}')
        for item in checkouts:
            if 'prunable' in item:  # a disk that is not mounted looks the same, and pruning drops commits that only it has
                self.add('look', Item('checkout entry', item['worktree'], 0, 'Git knows it, but the folder is not there'))
        self.strangers = self.judge_databases()
        for path in lost:
            if path not in self.attached:
                self.add('look', Item('filestore', path.name, sizes[path], 'no database of this name on this server'))
        for folder in state_roots(settings):
            for lock in sorted(folder.glob('*.lock')):
                if not live_lock(lock):
                    self.add('safe', Item('lock', lock, 0, 'the script that made it no longer runs'), f'rm -r {shlex.quote(str(lock))}')


def list_checkouts(repository):
    found = [{}]
    for line in (git(repository, 'worktree', 'list', '--porcelain') or '').splitlines():
        name, _, value = line.partition(' ')
        if name:
            found[-1][name] = value
        else:
            found.append({})
    return [item for item in found if item]


def kinds(items):
    groups = collections.defaultdict(list)
    for item in items:
        groups[item.kind].append(item.bytes)
    return ', '.join(f'{len(sizes)} {kind if len(sizes) == 1 else PLURAL[kind]}' + (f' ({size(sum(sizes))})' if sum(sizes) else '')
                     for kind, sizes in sorted(groups.items(), key=lambda group: -sum(group[1])))


def show(title, items, everything):
    """One line for each large item, the others by kind."""
    print(f'\n{title}: {kinds(items) or "nothing"}')
    items = sorted(items, key=lambda item: -item.bytes)
    shown = items if everything else [item for item in items if item.bytes > 50e6][:12]
    for item in shown:
        print(f'  {size(item.bytes) if item.bytes else "":>7}  {item.kind} {item.name}: {item.reason}' + (f': {few(item.files, 3)}' if item.files else ''))
    if len(shown) < len(items):
        print(f'  {"":>7}  {"and " if shown else ""}{kinds(items[len(shown):])}; --all names them')


def show_strangers(left, everything):
    total = size(sum(database.bytes for database in left.strangers))
    print(f'\nNot made by this harness: {len(left.strangers)} databases ({total}). Only you know whether they are needed.')
    families = collections.defaultdict(list)
    for database in left.strangers:
        families[re.split(r'_|\d', database.name)[0]].append(database)
    groups = [group for members in families.values() for group in ([members] if len(members) > 2 and not everything else [[database] for database in members])]
    for group in sorted(groups, key=lambda group: -sum(database.bytes for database in group)):
        facts = [left.facts[database.name] for database in group if left.facts[database.name]]
        used, companies = max((fact.used for fact in facts), default=''), sorted({fact.company for fact in facts} - {''})
        name = group[0].name if len(group) == 1 else f'{re.split(r"_|[0-9]", group[0].name)[0]}..., {len(group)} databases'
        print(f'  {size(sum(database.bytes for database in group)):>7}  {name}: ' + (f'last used {used}' if used else 'its last use cannot be seen') + (f', {few(companies, 2)}' if companies else ''))


def cmd_leftovers(args):
    settings = Settings(args.odoo_version)
    if settings.target_error:
        raise Problem('set ODOO_REPO_ROOT to the repository first')
    left = Leftovers(settings)
    left.judge()
    if args.commands:
        print('# These delete for good. Run only those for what the user has agreed to, by name.\n'
              '# odoo-agent-down.sh also deletes the local branch of the issue when Git calls it merged.')
        # Locks first: they would stop the others.
        for what, command in sorted(left.commands, key=lambda pair: not pair[0].startswith('lock')):
            print(f'{command}  # {what}')
        return 0
    print(f'Leftovers on {NOW:%Y-%m-%d %H:%M}: {size(disk(settings.worktree_root).free)} free. Nothing was removed; this command cannot remove anything.')
    for level, title in (('safe', 'Safe to remove'), ('look', 'Look first'), ('keep', 'Keep')):
        show(title, left.items[level], args.all)
    show_strangers(left, args.all)
    if left.other_tool:
        print(f'\nCheckouts of another tool, not judged here: {len(left.other_tool)} ({size(sum(left.sizes[path] for path in left.other_tool))}), such as {left.other_tool[0]}')
    print('\nA database copied as a clone shares its space with the original, so dropping it can free less than its size.'
          + ('\nThe commands for "Safe to remove": the same command with --commands, after the user has agreed.' if left.commands else ''))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--odoo-version', help='as in the other scripts; default from the settings')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('check', help='can work start here?').set_defaults(call=cmd_check)
    fits = commands.add_parser('templates', help='which database fits a branch?')
    fits.add_argument('--base', help='the branch, such as origin/UAT; default ODOO_BASE_REF')
    fits.set_defaults(call=cmd_templates)
    rest = commands.add_parser('leftovers', help='what could be removed?')
    rest.add_argument('--all', action='store_true', help='name every item')
    rest.add_argument('--commands', action='store_true', help='print the commands that would remove what is safe to remove')
    rest.set_defaults(call=cmd_leftovers)
    args = parser.parse_args()
    # Every session that this command or a script it asks opens on PostgreSQL cannot write.
    os.environ.update(PGCONNECT_TIMEOUT='5', PGAPPNAME='odoo-agent-health', PGOPTIONS=os.environ.get('PGOPTIONS', '') + ' -c default_transaction_read_only=on')
    try:
        return args.call(args)
    except Problem as problem:
        sys.stdout.flush()
        print(f'Could not look: {problem}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
