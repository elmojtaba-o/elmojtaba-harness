"""The health command against real Git repositories; PostgreSQL, Odoo and lsof are fakes.

Run: python3 -m unittest discover -s tests/harness -p test_health.py -v
"""
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

SOURCE = Path(__file__).resolve().parents[2]
OLD = '2020-01-01T00:00:00+0000'
FAKE = r'''
import json, os, pathlib, sys
name, args = pathlib.Path(sys.argv[0]).name, sys.argv[1:]
root = pathlib.Path(os.environ['FAKE_ROOT'])
if name in ('psql', 'dropdb', 'createdb'):
    with open(root / 'calls', 'a') as calls:
        print(json.dumps([name, args, os.environ.get('PGOPTIONS', '')]), file=calls)
data = json.loads((root / 'databases.json').read_text())
def option(flag):
    return args[args.index(flag) + 1]
if name == 'psql':
    if (root / 'no-server').exists():
        sys.exit('psql: error: connection refused')
    if '-tAc' in args:
        base = data.get(option('-d'), {}).get('modules', {}).get('base', '')
        print(base if 'latest_version' in option('-tAc') else '')
    if '-c' not in args:
        sys.exit(0)
    sql, database, rows = option('-c'), option('-d'), []
    if 'pg_database_size' in sql:
        if (root / 'dropped-once').exists():
            (root / 'dropped-once').unlink()
            sys.exit('ERROR:  database with OID 1 does not exist')
        rows = [(db, fact.get('bytes', 1000), fact.get('busy', 0)) for db, fact in sorted(data.items())]
    elif 'rolcreatedb' in sql:
        rows = [('17.5', 't')]
    elif 'pg_has_role' in sql:
        rows = [] if (root / 'not-mine').exists() else [(1,)]
    elif 'ir_module_module' in sql:
        if data[database].get('used') == 'unknown':
            sys.exit('ERROR:  relation "ir_module_module" does not exist')
        rows = [('module', module, version) for module, version in data[database].get('modules', {}).items()]
        rows += [('neutral', 'true', '')] if data[database].get('neutral', True) else []
        rows += [('mail', data[database].get('mail', 0), ''), ('used', data[database].get('used', '2020-02-02'), ''), ('company', 'Test Ltd', '')]
    print('\x1e'.join('\x1f'.join(map(str, row)) for row in rows))
elif name == 'dropdb':
    data.pop(args[-1], None)
    (root / 'databases.json').write_text(json.dumps(data))
elif name == 'lsof':
    if 'cwd' in args and not (root / 'no-lsof').exists():
        print('p1\nfcwd\nn/')
        if (root / 'cwd').exists():  # as the real one writes a name with other letters
            print('p2\nfcwd\nn' + ''.join(chr(byte) if byte < 128 else f'\\x{byte:02x}' for byte in (root / 'cwd').read_bytes()))
elif name == 'odoo-bin':
    print('Odoo Server 17.0' if '--version' in args else '--http-port --http-interface --data-dir --addons-path --gevent-port')
'''


CRASHED = {'PHASE': 'running', 'PID': 99999999, 'DB_CREATED': 'yes', 'FS_CREATED': 'yes'}


class HealthTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = root = Path(self.temp.name).resolve()
        self.home, self.repo, self.states, self.trees = root / 'home', root / 'addons', root / 'home/.odoo-agent', root / 'my träes'
        tools = root / 'tools'
        for folder in (self.home, self.repo, self.states, self.trees, tools, root / 'filestore', root / 'core/base'):
            folder.mkdir(parents=True)
        for name in ('psql', 'dropdb', 'createdb', 'lsof', 'gh', 'odoo-bin', 'npm', 'ffmpeg'):
            (tools / name).write_text(f'#!{sys.executable}\n{FAKE}')
            (tools / name).chmod(0o755)
        self.env = {name: value for name, value in os.environ.items() if not name.startswith(('ODOO_', 'PG', 'GIT_'))}
        self.env.update(HOME=str(self.home), PATH=f'{tools}:{os.environ["PATH"]}', FAKE_ROOT=str(root), PYTHONDONTWRITEBYTECODE='1',
                        ODOO_REPO_ROOT=str(self.repo), ODOO_WORKTREE_ROOT=str(self.trees), ODOO_BIN=str(tools / 'odoo-bin'),
                        ODOO_PYTHON=sys.executable, ODOO_ADDONS_EXTRA=str(root / 'core'), ODOO_FILESTORE_ROOT=str(root / 'filestore'),
                        ODOO_TEMPLATE_DB='main_copy', GIT_CONFIG_GLOBAL=os.devnull, GIT_COMMITTER_DATE=OLD, GIT_AUTHOR_DATE=OLD,
                        GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@example.invalid', GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@example.invalid')
        self.repository(self.repo, {'sale_x/__manifest__.py': "{'version': '17.0.1.2.0'}", 'hr_x/__manifest__.py': "{'version': '1.0'}",
                                    '.gitignore': 'evidence/\nnode_modules/\n'})
        self.databases(main_copy={'modules': {'base': '17.0.1.3', 'sale_x': '17.0.1.2.0', 'hr_x': '17.0.1.0'}})
        # The harness, as its own checkout.
        self.harness = root / 'harness'
        for name in ('scripts', 'skills'):
            shutil.copytree(SOURCE / name, self.harness / name, ignore=shutil.ignore_patterns('__pycache__'))
        self.repository(self.harness, {})

    def git(self, path, *args):
        return subprocess.run(['git', '-C', str(path), *args], env=self.env, check=True, capture_output=True, text=True).stdout.strip()

    def repository(self, path, files):
        for name, text in files.items():
            (path / name).parent.mkdir(parents=True, exist_ok=True)
            (path / name).write_text(text)
        remote = self.root / (path.name + '.git')
        self.git(self.root, 'init', '-q', '--bare', '-b', 'main', str(remote))
        self.git(self.root, 'init', '-q', '-b', 'main', str(path))
        self.git(path, 'add', '-A')
        self.git(path, 'commit', '-qm', 'start')
        self.git(path, 'remote', 'add', 'origin', str(remote))
        self.git(path, 'push', '-qu', 'origin', 'main')

    def databases(self, **facts):
        (self.root / 'databases.json').write_text(json.dumps(facts))

    def health(self, *args, code=0, **env):
        result = subprocess.run([sys.executable, str(self.harness / 'scripts/odoo-agent-health.py'), *args],
                                env=dict(self.env, **env), cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def script(self, name, *args, **env):
        return subprocess.run(['bash', str(self.harness / 'scripts' / name), *args], env=dict(self.env, **env), cwd=self.root,
                              capture_output=True, text=True)

    def calls(self):
        path = self.root / 'calls'
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def record(self, issue, folder=None, old=True, **values):
        """As odoo-agent-up.sh and -down.sh write it for a suspended issue; add CRASHED for one that a restart of the computer ended."""
        folder = folder or self.states
        folder.mkdir(exist_ok=True)
        values = {'ISSUE': issue, 'SLUG': 'x', 'BRANCH': f'issue-{issue}-x', 'WORKTREE': self.trees / f'issue-{issue}', 'TEMPLATE_DB': 'main_copy',
                  'DB_NAME': f'main_copy_i{issue}', 'HTTP_PORT': 8100, 'GEVENT_PORT': 8101, 'PID': '', 'CONF': '/x/.agent-odoo.conf', 'PHASE': 'suspended',
                  'DB_CREATED': 'no', 'FS_CREATED': 'no', 'REPO_ROOT': self.repo, 'FILESTORE_ROOT': self.root / 'filestore', **values}
        path = folder / f'issue-{issue}.env'
        path.write_text(''.join(f'{name}={value if name == "SLUG" else shlex.quote(str(value))}\n' for name, value in values.items()))
        if old:
            os.utime(path, (1, 1))
        return path

    def checkout(self, issue, commit=True, push=True, merge=False, record=True):
        path, branch = self.trees / f'issue-{issue}', f'issue-{issue}-x'
        self.git(self.repo, 'worktree', 'add', '-q', '-b', branch, str(path), 'origin/main', '--no-track')
        if commit:
            (path / f'file{issue}').write_text('x')
            self.git(path, 'add', '-A')
            self.git(path, 'commit', '-qm', f'work {issue}')
        if push:
            self.git(path, 'push', '-qu', 'origin', branch)
        if merge:
            self.git(self.repo, 'merge', '-q', '--no-ff', '-m', f'merge {issue}', branch)
            self.git(self.repo, 'push', '-q', 'origin', 'main')
        if record:
            self.record(issue)
        return path

    def section(self, text, title):
        return '\n' + text.split(f'\n{title}: ')[1].split('\n\n')[0] + '\n'

    # check

    def test_ready(self):
        text = self.health('check')
        self.assertIn('Fast work can start: yes', text)
        self.assertIn('Regular work can start: yes', text)
        self.assertIn('its 2 modules are at the version of origin/main, which has 2', text)
        self.assertNotIn('warn ', text)

    def test_no_target_repository_stops_check_and_up(self):
        self.record(7, ODOO_BIN=self.env['ODOO_BIN'], ODOO_PYTHON=sys.executable)
        text = self.health('check', code=1, ODOO_REPO_ROOT='', ODOO_BIN='')
        self.assertIn('ODOO_REPO_ROOT is not set', text)
        self.assertIn(f'issue 7 used: export ODOO_REPO_ROOT={self.repo} ODOO_BIN=', text)
        self.assertIn('Fast work can start: no', text)
        result = self.script('odoo-agent-up.sh', '5', 'x', '--fast', ODOO_REPO_ROOT='')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('set ODOO_REPO_ROOT', result.stderr)
        self.assertFalse((self.states / 'issue-5.env').exists())
        self.assertEqual(self.git(self.harness, 'branch', '--list', 'issue-*'), '')

    def test_template_differs_from_the_base_branch(self):
        self.databases(main_copy={'neutral': False, 'mail': 1, 'modules': {'base': '17.0.1.3', 'sale_x': '17.0.1.1.9', 'hr_x': '17.0.2.0', 'gone_x': '17.0.1.0'}})
        text = self.health('check')
        self.assertIn('-u sale_x', text)
        self.assertIn('newer there: hr_x; not in the branch: gone_x', text)
        self.assertIn('can send real mail', text)
        self.databases(main_copy={'neutral': False, 'modules': {'base': '17.0.1.3'}})
        text = self.health('check')
        self.assertIn('has none of the 2 modules of origin/main installed', text)
        self.assertNotIn('can send real mail', text)

    def test_missing_template_or_server_stops_only_regular_work(self):
        self.databases(other={})
        text = self.health('check', code=1)
        self.assertIn('Fast work can start: yes', text)
        self.assertIn('Regular work can start: no, because of Template', text)
        (self.root / 'no-server').touch()
        text = self.health('check', code=1)
        self.assertIn('connection refused', text)
        self.assertIn('Regular work can start: no, because of PostgreSQL', text)
        self.assertIn('Could not look', self.health('templates', code=2))
        self.assertIn('Could not look', self.health('leftovers', code=2))

    def test_check_refuses_what_up_refuses(self):
        cases = {'port range must exclude 8069': {'ODOO_BASE_PORT': '8050'}, 'invalid port configuration': {'ODOO_BASE_PORT': 'abc'},
                 'absolute filestore path ending in /filestore': {'ODOO_FILESTORE_ROOT': str(self.root / 'files')},
                 'configure absolute filesystem paths': {'ODOO_WORKTREE_ROOT': 'trees'}, 'ODOO_ACCOUNT_MODE must be': {'ODOO_ACCOUNT_MODE': 'keep'},
                 'Odoo 18.0 is untested': {'ODOO_VERSION': '18'}, 'does not answer': {'ODOO_GIT_REMOTE': 'nowhere'}}
        for reason, settings in cases.items():
            with self.subTest(reason):
                text = self.health('check', code=1, **settings)
                self.assertIn(reason, text)
                self.assertIn('Fast work can start: no', text)
                self.assertNotEqual(self.script('odoo-agent-up.sh', '5', 'x', '--fast', **settings).returncode, 0)
                self.assertFalse((self.states / 'issue-5.env').exists())
        (self.root / 'config.sh').write_text('echo loading\nODOO_GIT_REMOTE=origin\n')
        self.assertIn('Fast work can start: yes', self.health('check', ODOO_AGENT_CONFIG=str(self.root / 'config.sh')))
        self.assertEqual(self.script('odoo-agent-up.sh', '5', 'x', '--fast').returncode, 0)
        (self.root / 'not-mine').touch()
        self.assertIn('does not own main_copy', self.health('check', code=1))

    def test_harness_and_script_copies_out_of_date(self):
        other = self.root / 'other'
        self.git(self.root, 'clone', '-q', str(self.root / 'harness.git'), str(other))
        self.git(other, 'commit', '-qm', 'newer', '--allow-empty')
        self.git(other, 'push', '-q')
        (self.repo / 'scripts').mkdir()
        (self.repo / 'scripts/odoo-agent-up.sh').write_text('echo old\n')
        shutil.copy(self.harness / 'scripts/odoo-agent-down.sh', self.repo / 'scripts')
        self.git(self.repo, 'add', '-A')
        self.git(self.repo, 'commit', '-qm', 'copies')
        self.git(self.repo, 'push', '-q')
        text = self.health('check')
        self.assertIn('origin/main has a newer version', text)
        self.assertIn('pull --ff-only', text)
        self.assertIn('origin/main carries other versions of odoo-agent-up.sh\n', text)

    def test_dead_lock_and_dead_issue(self):
        self.checkout(3)
        self.record(3, PHASE='running', PID=99999999)
        for name, pid in (('issue-3.lock', 99999999), ('port-8100.lock', os.getpid())):
            (self.states / name).mkdir()
            (self.states / name / 'pid').write_text(str(pid))
        text = self.health('check')
        self.assertIn('left by a script that no longer runs: ' + str(self.states / 'issue-3.lock') + '\n', text)
        self.assertIn('recorded as running, but their Odoo is not: issue 3\n', text)

    # templates

    def test_templates_ranks_and_refuses_a_newer_one(self):
        self.git(self.repo, 'switch', '-qc', 'UAT')
        (self.repo / 'sale_x/__manifest__.py').write_text("{'version': '17.0.1.1.0'}")
        self.git(self.repo, 'commit', '-qam', 'uat')
        self.git(self.repo, 'push', '-q', 'origin', 'UAT')
        (self.root / 'dropped-once').touch()
        text = self.health('templates', '--base', 'origin/UAT', code=1)
        self.assertIn('newer: sale_x', text)
        self.assertIn('None fits origin/UAT', text)
        self.databases(main_copy={'modules': {'base': '17.0.1.3', 'sale_x': '17.0.1.2.0', 'hr_x': '17.0.1.0'}}, other={},
                       uat_copy={'modules': {'base': '17.0.1.3', 'sale_x': '17.0.1.0.0', 'hr_x': '17.0.1.0'}},
                       next_copy={'modules': {'base': '18.0.1.3', 'sale_x': '17.0.1.1.0'}})
        text = self.health('templates', '--base', 'origin/UAT')
        self.assertIn('uat_copy fits. Upgrade the older modules in the issue database first: -u sale_x', text)
        self.assertNotIn('next_copy', text)

    # leftovers

    def test_checkouts(self):
        self.checkout(1, merge=True)
        self.checkout(2)
        self.checkout(3, push=False)
        (self.checkout(4, merge=True) / 'new').write_text('x')
        for name in ('evidence', 'node_modules'):
            (self.trees / 'issue-1' / name).mkdir()
        (self.trees / 'issue-1/node_modules/a').write_text('x')
        kept = self.checkout(5, merge=True)
        (kept / 'evidence').mkdir()
        (kept / 'evidence/note.md').write_text('x')
        self.checkout(6, commit=False)
        self.checkout(7, merge=True)
        (self.root / 'cwd').write_text(str(self.trees / 'issue-7'))
        self.checkout(8, merge=True, record=False)
        self.checkout(9, merge=True, record=False)
        self.git(self.repo, 'worktree', 'lock', str(self.trees / 'issue-9'))
        text = self.health('leftovers', '--all')
        safe, look, keep = (self.section(text, title) for title in ('Safe to remove', 'Look first', 'Keep'))
        self.assertIn('checkout issue 1: clean and merged into origin/main\n', safe)
        self.assertIn(f'checkout {self.trees}/issue-8: clean and merged into origin/main\n', safe)
        self.assertTrue(safe.startswith('\n2 checkouts'), safe)
        self.assertRegex(look, r'issue 5: merged into origin/main, but holds 1 file that Git ignores and that exist only there: evidence/')
        self.assertIn('issue 6: no commit of its own', look)
        self.assertIn('issue 2: its commits are pushed but not merged', keep)
        self.assertIn('issue 3: it has commits that no branch of the remote has', keep)
        self.assertIn('issue 4: 1 uncommitted change\n', keep)
        self.assertIn('issue 7: a program is working in it', keep)
        self.assertIn('issue-9: locked in Git', keep)

    def test_records_and_databases(self):
        uat, today = self.home / '.odoo-agent-uat', time.strftime('%Y-%m-%d')
        self.databases(main_copy={}, main_copy_i10={}, main_copy_i11={'busy': 1}, main_copy_i12={'used': today}, main_copy_i18={'used': 'unknown'},
                       main_copy_i99={}, uat_copy={}, own_1={}, own_2={}, own_3={}, single={'used': 'unknown'}, main_copy_i10_seed={}, old_i10={})
        for issue in (10, 11, 12, 13, 18):
            self.record(issue, **CRASHED)
        self.record(14, uat, TEMPLATE_DB='uat_copy', DB_NAME='uat_copy_i14')
        self.record(15, old=False)
        self.record(16, DB_NAME='main_copy')
        self.record(17, SLUG=f'$(touch {self.root}/ran)')
        (uat / 'template').write_text('uat_copy\n')
        (self.root / 'filestore/main_copy_i13').mkdir()
        (self.root / 'filestore/main_copy_i13/a').write_text('x' * 5000)
        (self.root / 'filestore/lost').mkdir()
        text = self.health('leftovers', '--all')
        safe, look, keep = (self.section(text, title) for title in ('Safe to remove', 'Look first', 'Keep'))
        self.assertIn('database main_copy_i10: goes with issue 10, last used 2020-02-02', safe)
        self.assertIn('issue record issue 13: its checkout is gone, a filestore is left', safe)
        self.assertIn('issue record issue 14 in .odoo-agent-uat: its checkout is gone\n', safe)
        self.assertTrue(safe.startswith('\n3 issue records (8 kB), 1 database (1 kB)\n') or safe.startswith('\n3 issue records ('), safe)
        self.assertIn('issue 12: its checkout is gone, but its database main_copy_i12 may be needed: it was used on ' + today, look)
        self.assertIn('issue 18: its checkout is gone, but its database main_copy_i18 may be needed: it cannot be seen', look)
        self.assertIn('issue 15: its checkout is gone, but its record changed in the last two days', look)
        self.assertIn('issue 16: this report cannot read it', look)
        self.assertIn('issue 17: this report cannot read it', look)
        self.assertIn('database main_copy_i99: named like the copy', look)
        self.assertIn('database main_copy_i10_seed: named like the copy', look)
        self.assertIn('database old_i10: named like the copy of an issue, but no record made it; same number as issue 10\n', look)
        self.assertIn('filestore lost', look)
        self.assertIn('database main_copy_i11: a program is connected to it now', keep)
        self.assertIn('database main_copy: new issues start from it', keep)
        self.assertIn('database uat_copy: new issues start from it', keep)
        self.assertIn('Not made by this harness: 4 databases', text)
        self.assertIn('own..., 3 databases: last used 2020-02-02, Test Ltd', self.health('leftovers'))
        self.assertFalse((self.root / 'ran').exists())

    def test_a_database_that_another_session_works_with_is_never_safe(self):
        """The checkout looks finished, the database is not: made by hand, shared, or with a busy copy beside it."""
        uat = self.home / '.odoo-agent-uat'
        for issue in (1, 2, 3, 4):
            self.checkout(issue, merge=True)
        for issue in (2, 3, 4):                                     # the database of 1 was made by hand after the issue was suspended
            self.record(issue, **CRASHED)
        self.record(2, uat, WORKTREE=self.root / 'uat/issue-2')     # the same database in a second state folder
        (self.root / 'uat/issue-2').mkdir(parents=True)
        self.databases(main_copy={}, main_copy_i1={}, main_copy_i2={}, main_copy_i3={}, main_copy_i3_before={'busy': 1}, main_copy_i4={'used': time.strftime('%Y-%m-%d')})
        text = self.health('leftovers', '--all')
        safe, look, keep = (self.section(text, title) for title in ('Safe to remove', 'Look first', 'Keep'))
        self.assertIn('checkout issue 1: clean and merged', safe)
        self.assertNotIn('database', safe)
        self.assertIn('database main_copy_i1: made by hand for a copy of issue 1, which is not running\n', look)
        self.assertIn('issue 2: clean and merged into origin/main, but its database main_copy_i2 may be needed: issue 2 in .odoo-agent-uat has the same one', look)
        self.assertIn('main_copy_i3_before beside it is in use now', look)
        self.assertIn('main_copy_i3: main_copy_i3_before beside it is in use now', keep)
        self.assertIn('issue 4: clean and merged into origin/main, but its database main_copy_i4 may be needed: it was used on', look)
        self.assertEqual(text.count('database main_copy_i2:'), 1)
        commands = [line for line in self.health('leftovers', '--commands').splitlines() if not line.startswith(('#', 'export'))]
        self.assertEqual(len(commands), 1)
        self.assertTrue(commands[0].endswith('odoo-agent-down.sh 1  # checkout issue 1'), commands)

    def test_what_looks_finished_but_is_not_is_never_safe(self):
        """Each of these was once listed as safe, and its command lost work or hit something else."""
        uat = self.home / '.odoo-agent-uat'
        merged = {issue: self.checkout(issue, merge=True) for issue in range(1, 6)}
        self.git(merged[1], 'update-index', '--skip-worktree', 'sale_x/__manifest__.py')
        (merged[1] / 'sale_x/__manifest__.py').write_text('edited')
        (Path(self.git(merged[2], 'rev-parse', '--absolute-git-dir')) / 'MERGE_HEAD').write_text(self.git(merged[2], 'rev-parse', 'HEAD'))
        self.git(self.repo, 'worktree', 'add', '-q', '--detach', str(self.trees / 'recent'), 'origin/main~1')
        subprocess.run(['git', '-C', str(self.trees / 'recent'), 'checkout', '-q', 'origin/main^2'], env={k: v for k, v in self.env.items() if not k.endswith('_DATE')}, check=True)
        self.record(3, PID=os.getpid())                                  # its process number belongs to another program now
        self.record(4, **CRASHED, DB_HOST='db2.example')                 # on a server where the report did not look
        shutil.move(merged[5], self.root / 'elsewhere')                  # as on a disk that is not mounted; Git still knows it
        (self.states / 'issue-5.env').unlink()
        self.git(self.checkout(6), 'fetch', '-q')                        # pushed, deleted on the server without a merge
        self.git(self.root / 'addons.git', 'branch', '-D', 'issue-6-x')
        self.git(self.repo, 'worktree', 'remove', str(self.trees / 'issue-6'))
        self.record(20, TEMPLATE_DB='main', DB_NAME='main_i20', **CRASHED)  # its database became the template
        shutil.copy(self.record(8), self.states / 'issue-8.old.env')
        os.utime(self.states / 'issue-8.old.env', (1, 1))
        self.databases(main_copy={}, main_i20={}, main_copy_i4={})
        text = self.health('leftovers', '--all', ODOO_TEMPLATE_DB='main_i20')
        safe, look, keep = (self.section(text, title) for title in ('Safe to remove', 'Look first', 'Keep'))
        self.assertEqual([line.strip() for line in safe.strip().splitlines()[1:]], ['issue record issue 8: its checkout is gone'], safe)
        self.assertIn('issue 1: merged into origin/main, but holds 1 file that Git ignores and that exist only there: sale_x/__manifest__.py', look)
        self.assertIn('issue 2: a merge or rebase is not finished', keep)
        self.assertIn('recent: merged into origin/main, but used in the last two days', look)
        self.assertIn('issue 3: clean and merged into origin/main, but its process number now belongs to another program', look)
        self.assertIn('issue 4: clean and merged into origin/main, but its database is on another server, db2.example:5432', look)
        self.assertIn(f'checkout entry {self.trees}/issue-5: Git knows it, but the folder is not there', look)
        self.assertIn('issue 6: its checkout is gone, but its branch issue-6-x is not merged', look)
        self.assertIn('issue 20: its checkout is gone, but its database main_i20 may be needed: new issues start from it', look)
        self.assertRegex(look, 'issue record .*issue-8.old.env|issue 8.*: this report cannot read it')
        (self.root / 'no-lsof').touch()
        self.record(3)
        self.assertIn('issue 3: merged into origin/main, but it cannot be seen whether a program is working in it', self.health('leftovers', '--all'))
        shutil.move(self.root / 'addons.git', self.root / 'offline.git')
        self.assertIn('issue 3: the remote origin does not answer', self.health('leftovers', '--all'))

    def test_a_command_removes_the_issue_of_its_own_state_folder(self):
        uat = self.home / '.odoo-agent-uat'
        self.record(7, uat)
        self.record(7, **CRASHED)
        self.databases(main_copy={}, main_copy_i7={'busy': 1})
        commands = self.health('leftovers', '--commands', ODOO_AGENT_STATE=str(uat))
        subprocess.run(['bash', '-euc', commands], env=self.env, cwd=self.root, check=True, capture_output=True)
        self.assertFalse((uat / 'issue-7.env').exists())
        self.assertTrue((self.states / 'issue-7.env').exists())
        self.assertIn('main_copy_i7', json.loads((self.root / 'databases.json').read_text()))

    def test_leftovers_changes_nothing(self):
        self.checkout(1, merge=True)
        self.record(10)
        self.databases(main_copy={}, main_copy_i10={})
        def everything():
            return {str(path): (path.stat().st_mtime_ns, path.read_bytes() if path.is_file() else b'')
                    for path in self.root.rglob('*') if path.name != 'calls' and path != self.root}
        before = everything()
        for command in (['check'], ['templates'], ['leftovers'], ['leftovers', '--commands']):
            subprocess.run([sys.executable, str(self.harness / 'scripts/odoo-agent-health.py'), *command], env=self.env, cwd=self.root, capture_output=True)
        self.assertEqual(before, everything())
        self.assertEqual({name for name, _, _ in self.calls()}, {'psql'})
        for _, args, options in self.calls():
            self.assertIn('default_transaction_read_only=on', options)
            self.assertTrue(args[args.index('-c' if '-c' in args else '-tAc') + 1].strip().startswith('SELECT'))

    def test_printed_commands_remove_only_the_safe_things(self):
        self.checkout(1, merge=True)
        self.git(self.repo, 'push', '-q', 'origin', '--delete', 'issue-1-x')  # as after a merge on GitHub
        self.checkout(2)
        self.checkout(8, merge=True, record=False)
        self.record(10, **CRASHED)
        self.record(14, self.home / '.odoo-agent-uat')
        self.databases(main_copy={}, main_copy_i10={}, main_copy_i99={}, own={})
        for name in ('main_copy', 'main_copy_i10'):
            (self.root / 'filestore' / name).mkdir()
        for name in ('port-8100.lock', 'issue-10.lock'):
            (self.states / name).mkdir()
        commands = self.health('leftovers', '--commands')
        result = subprocess.run(['bash', '-euc', commands], env=self.env, cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(sorted(path.name for path in self.trees.iterdir()), ['issue-2'], result.stdout)
        self.assertEqual([path.name for path in self.states.iterdir()], ['issue-2.env'])
        self.assertEqual(sorted(json.loads((self.root / 'databases.json').read_text())), ['main_copy', 'main_copy_i99', 'own'])
        self.assertEqual([path.name for path in (self.root / 'filestore').iterdir()], ['main_copy'])
        after = self.health('leftovers')
        self.assertIn('Safe to remove: nothing', after)
        self.assertNotIn('--commands', after)

    def test_down_keeps_commits_that_no_remote_has(self):
        path = self.checkout(3, push=False)
        result = self.script('odoo-agent-down.sh', '3')
        self.assertIn('retained with state', result.stdout)
        self.assertTrue(path.is_dir())

    def test_down_deletes_a_branch_only_when_another_one_has_its_commits(self):
        for issue, merge in ((3, False), (4, True)):
            self.checkout(issue, merge=merge)
            self.assertIn(f'issue {issue} removed', self.script('odoo-agent-down.sh', str(issue)).stdout)
        self.assertEqual(self.git(self.repo, 'branch', '--list', 'issue-*'), 'issue-3-x')


if __name__ == '__main__':
    unittest.main()
