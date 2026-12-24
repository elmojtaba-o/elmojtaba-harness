"""Exercise real shell scripts and Git worktrees; PostgreSQL/Odoo/video tools are fakes.

Run: python3 -m unittest discover -s tests/harness -v
No production services, network or third-party Python packages are used.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(os.environ.get('AGENT_SCRIPT_SOURCE', Path(__file__).resolve().parents[2]))

FAKE = r'''
import os, pathlib, subprocess, sys, time
name = pathlib.Path(sys.argv[0]).name
args = sys.argv[1:]
root = pathlib.Path(os.environ['FAKE_ROOT'])
dbs = root / 'dbs'
def option(flag):
    return args[args.index(flag) + 1]
if name == 'psql':
    if '-lqt' in args:
        print('\n'.join(p.name + ' | owner |' for p in dbs.iterdir()))
    elif '-tAc' in args:
        query = option('-tAc')
        if 'latest_version' in query:
            print(os.environ.get('FAKE_TEMPLATE_VERSION', '17.0.1.0'))
        elif 'EXISTS' in query:
            db = query.split("datname = '")[1].split("'")[0]
            print('t' if (dbs / db).exists() else 'f')
        else:
            print('1 MB')
    elif '-c' not in args:
        sql = sys.stdin.read()
        if 'UPDATE res_users' in sql:
            (root / 'admin-reset').touch()
        if os.environ.get('FAIL_ADMIN'):
            sys.exit(9)
elif name == 'createdb':
    (dbs / args[-1]).touch()
elif name == 'dropdb':
    (dbs / args[-1]).unlink(missing_ok=True)
elif name == 'lsof':
    if os.environ.get('BUSY_PORT') and any(os.environ['BUSY_PORT'] in a for a in args):
        print('999999')
    else:
        sys.exit(1)
elif name == 'curl':
    sys.exit(22 if os.environ.get('NOT_READY') else 0)
elif name == 'gh':
    print('[]')
elif name == 'fake-python':
    if '--version' in args:
        print('Odoo Server ' + os.environ.get('FAKE_RUNTIME_VERSION', '17.0'))
    elif '--help' in args:
        print('--http-port --http-interface --data-dir --addons-path ' + os.environ.get('FAKE_EVENT_FLAG', '--gevent-port'))
    elif args and args[0] == '-c':
        print('fake-password-hash')
    else:
        os.execv(sys.executable, [sys.executable] + args)
elif name == 'npx':
    if os.environ.get('FAIL_TEST'):
        sys.exit(1)
    dest = pathlib.Path(option('--output'))
    for i in range(int(os.environ.get('CLIPS', '1'))):
        clip = dest / ('clip' + str(i)) / 'video.webm'
        clip.parent.mkdir(parents=True, exist_ok=True)
        clip.write_bytes(b'new video')
    if os.environ.get('CHANGE_DURING_TEST'):
        pathlib.Path('tracked').write_text('changed while recording')
elif name == 'ffmpeg':
    assert '-y' in args, 'repeat recordings must allow replacement'
    pathlib.Path(args[-1]).write_bytes(b'joined video')
'''


class Scripts(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='agent-harness-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.repo = self.root / 'repo'
        self.repo.mkdir()
        shutil.copytree(SOURCE / 'scripts', self.repo / 'scripts')
        (self.repo / '.gitignore').write_text('.agent-*\nevidence/\n')
        (self.repo / 'tracked').write_text('baseline')
        self.git('init', '-b', 'main')
        self.git('add', '.')
        self.git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit', '-qm', 'baseline')
        origin = self.root / 'origin.git'
        subprocess.run(['git', 'clone', '--bare', str(self.repo), str(origin)], check=True, capture_output=True)
        self.git('remote', 'add', 'origin', str(origin))
        self.git('fetch', 'origin')
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        for name in ['psql', 'createdb', 'dropdb', 'lsof', 'curl', 'gh', 'fake-python', 'npx', 'ffmpeg']:
            path = self.bin / name
            path.write_text('#!' + sys.executable + '\n' + FAKE)
            path.chmod(0o755)
        (self.root / 'dbs').mkdir()
        (self.root / 'dbs' / 'fixture').touch()
        self.fs = self.root / 'data' / 'filestore'
        (self.fs / 'fixture').mkdir(parents=True)
        (self.fs / 'fixture' / 'attachment').write_text('fixture')
        self.odoo = self.root / 'fake-odoo.py'
        self.odoo.write_text('import time\ntime.sleep(300)\n')
        self.env = dict(os.environ, PATH=str(self.bin) + os.pathsep + os.environ['PATH'],
                        FAKE_ROOT=str(self.root), ODOO_REPO_ROOT=str(self.repo),
                        ODOO_AGENT_STATE=str(self.root / 'state'),
                        ODOO_WORKTREE_ROOT=str(self.root / 'worktrees'),
                        ODOO_FILESTORE_ROOT=str(self.fs), ODOO_TEMPLATE_DB='fixture',
                        ODOO_BIN=str(self.odoo), ODOO_PYTHON=str(self.bin / 'fake-python'),
                        ODOO_ADDONS_EXTRA='', ODOO_READY_ATTEMPTS='1', ODOO_READY_INTERVAL='0',
                        ODOO_AGENT_CONFIG=str(self.root / 'unused.conf'))
        # Scripts never target a real database even if the developer has PG* set.
        self.env.update(PGUSER='test', PGHOST='127.0.0.1', PGPORT='5432', PGPASSWORD='')
        self.state = self.root / 'state' / 'issue-7.env'
        self.wt = self.root / 'worktrees' / 'issue-7'
        self.addCleanup(self.stop_owned_processes)

    def git(self, *args):
        return subprocess.run(['git', '-C', str(self.repo), *args], check=True,
                              capture_output=True, text=True).stdout.strip()

    def run_script(self, name, *args, ok=True, **overrides):
        result = subprocess.run(['/bin/bash', str(self.repo / 'scripts' / ('odoo-agent-' + name + '.sh')), *args],
                                env=dict(self.env, **overrides), capture_output=True, text=True, timeout=20)
        if ok:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def stop_owned_processes(self):
        # Only our fake Python server, including a leaked process in a failing baseline test.
        output = subprocess.run(['ps', '-axo', 'pid=,command='], capture_output=True, text=True).stdout
        for line in output.splitlines():
            if str(self.odoo) in line:
                try:
                    os.kill(int(line.split()[0]), 15)
                except ProcessLookupError:
                    pass

    def test_keep_resume_and_final_cleanup(self):
        self.run_script('up', '7', 'probe', '--regular')
        self.run_script('down', '7', '--keep-worktree')
        self.assertTrue(self.state.exists(), 'retained worktree lost its recovery state')
        self.assertTrue(self.wt.exists())
        self.assertFalse((self.root / 'dbs' / 'fixture_i7').exists())
        self.run_script('up', '7', 'probe', '--regular')
        self.assertTrue((self.root / 'dbs' / 'fixture_i7').exists())
        self.run_script('down', '7', '--force')
        self.assertFalse(self.state.exists())
        self.assertFalse(self.wt.exists())

    def test_conflicting_modes_fail_before_setup(self):
        for flags in [('--regular', '--fast'), ('--fast', '--regular')]:
            result = self.run_script('up', '7', 'probe', *flags, ok=False)
            self.assertIn('select only one mode', result.stderr)
            self.assertFalse(self.state.exists())

    def test_default_resume_is_fast(self):
        self.run_script('up', '7', 'probe', '--regular')
        # Plain up means fast, so the message must name the mode.
        self.assertIn('resume with up 7 probe --regular', self.run_script('down', '7', '--keep-worktree').stdout)
        self.run_script('up', '7', 'probe')
        self.assertIn('MODE=fast', self.state.read_text())
        self.assertFalse((self.root / 'dbs' / 'fixture_i7').exists())

    def test_fast_mode_creates_checkout_only_and_promotes_to_regular(self):
        (self.root / 'dbs' / 'fixture').unlink()
        result = self.run_script('up', '7', 'probe')
        self.assertIn('mode fast', result.stdout)
        self.assertTrue(self.wt.exists())
        self.assertIn('MODE=fast', self.state.read_text())
        self.assertIn('PHASE=suspended', self.state.read_text())
        self.assertFalse((self.root / 'dbs' / 'fixture_i7').exists())
        self.assertFalse((self.root / 'admin-reset').exists())
        self.assertFalse((self.wt / '.agent-odoo.conf').exists())
        self.run_script('up', '7', 'probe', '--fast')
        result = self.run_script('evidence', '7', 'spec.ts', ok=False)
        self.assertIn('fast-mode issue has no database', result.stderr)
        (self.root / 'dbs' / 'fixture').touch()
        self.run_script('up', '7', 'probe', '--regular')
        self.assertTrue((self.root / 'dbs' / 'fixture_i7').exists())
        self.assertIn('MODE=regular', self.state.read_text())
        self.run_script('down', '7', '--force')
        self.assertFalse(self.state.exists())
        self.assertFalse(self.wt.exists())

    def test_second_target_branch_lives_beside_the_first(self):
        # The recipe in skills/harness-execution/delivery.md for a further branch of the same issue.
        self.git('branch', 'UAT')
        self.git('push', '-q', 'origin', 'UAT')
        (self.repo / 'tracked').write_text('only on main')
        self.git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit', '-qam', 'main moves on')
        self.git('push', '-q', 'origin', 'main')
        self.run_script('up', '7', 'example', '--fast')
        self.assertIn('resume with up 7 example --fast', self.run_script('down', '7', '--keep-worktree').stdout)
        second = self.root / 'worktrees' / 'uat' / 'issue-7'
        self.run_script('up', '7', 'uat', '--fast', ODOO_BASE_REF='origin/UAT',
                        ODOO_AGENT_STATE=str(self.root / 'state-uat'), ODOO_WORKTREE_ROOT=str(second.parent),
                        ODOO_TEMPLATE_DB='no_uat_template')
        self.assertEqual((self.wt / 'tracked').read_text(), 'only on main')
        self.assertEqual((second / 'tracked').read_text(), 'baseline')
        self.assertIn('BRANCH=issue-7-example', self.state.read_text())
        self.assertIn('BRANCH=issue-7-uat', (self.root / 'state-uat' / 'issue-7.env').read_text())

    def test_partial_creation_failure_cleans_database(self):
        result = self.run_script('up', '7', 'probe', '--regular', ok=False, FAIL_ADMIN='1')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / 'dbs' / 'fixture_i7').exists())
        self.assertTrue(self.state.exists(), 'preserve failed checkout for inspection and retry')

    def test_unready_server_fails_and_cleans_runtime(self):
        result = self.run_script('up', '7', 'probe', '--regular', ok=False, NOT_READY='1')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / 'dbs' / 'fixture_i7').exists())

    def test_failed_recording_removes_old_success(self):
        self.run_script('up', '7', 'probe', '--regular')
        out = self.wt / 'evidence'
        out.mkdir()
        video = out / 'issue-7-success.webm'
        video.write_bytes(b'stale success')
        self.run_script('evidence', '7', 'tests/probe.spec.ts', ok=False, FAIL_TEST='1')
        self.assertFalse(video.exists(), 'a failed run must invalidate the previous success')

    def test_repeated_multiclip_evidence_has_commit_and_digest(self):
        self.run_script('up', '7', 'probe', '--regular')
        for _ in range(2):
            self.run_script('evidence', '7', 'tests/probe.spec.ts', CLIPS='2')
        metadata = json.loads((self.wt / 'evidence' / 'issue-7-success.json').read_text())
        self.assertEqual(metadata['commit'], self.git('rev-parse', 'HEAD'))
        self.assertEqual(metadata['issue'], 7)
        self.assertEqual(len(metadata['video_sha256']), 64)

    def test_changes_during_recording_reject_success(self):
        self.run_script('up', '7', 'probe', '--regular')
        result = self.run_script('evidence', '7', 'tests/probe.spec.ts', ok=False, CHANGE_DURING_TEST='1')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.wt / 'evidence' / 'issue-7-success.webm').exists())

    def test_paths_with_spaces_and_template_change_preserve_resume_identity(self):
        self.env['ODOO_WORKTREE_ROOT'] = str(self.root / 'work trees')
        self.wt = self.root / 'work trees' / 'issue-7'
        self.run_script('up', '7', 'probe', '--regular')
        self.run_script('down', '7', '--keep-worktree')
        self.run_script('up', '7', 'probe', '--regular', ODOO_TEMPLATE_DB='different_template')
        self.assertTrue((self.root / 'dbs' / 'fixture_i7').exists())
        self.run_script('down', '7', '--force')

    def test_dirty_checkout_survives_normal_cleanup(self):
        self.run_script('up', '7', 'probe', '--regular')
        (self.wt / 'tracked').write_text('user edits')
        self.run_script('down', '7')
        self.assertTrue(self.state.exists())
        self.assertEqual((self.wt / 'tracked').read_text(), 'user edits')
        self.run_script('up', '7', 'probe', '--regular')
        self.assertEqual((self.wt / 'tracked').read_text(), 'user edits')

    def test_normal_cleanup_does_not_escalate_git_refusal(self):
        self.run_script('up', '7', 'probe', '--regular')
        self.git('worktree', 'lock', str(self.wt))
        result = self.run_script('down', '7', ok=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(self.state.exists())
        self.assertTrue(self.wt.exists())
        self.git('worktree', 'unlock', str(self.wt))
        self.run_script('down', '7')
        self.assertFalse(self.state.exists())

    def test_gevent_collision_does_not_create_resources(self):
        result = self.run_script('up', '7', 'probe', '--regular', ok=False, BUSY_PORT='8115')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.root / 'dbs' / 'fixture_i7').exists())
        self.assertFalse(self.state.exists())

    def test_evidence_verification_rejects_tampering_and_dirty_checkout(self):
        self.run_script('up', '7', 'probe', '--regular')
        self.run_script('evidence', '7', 'tests/probe.spec.ts')
        self.run_script('evidence', '7', '--verify')
        video = self.wt / 'evidence' / 'issue-7-success.webm'
        video.write_bytes(b'altered')
        self.assertNotEqual(self.run_script('evidence', '7', '--verify', ok=False).returncode, 0)
        (self.wt / 'tracked').write_text('uncommitted')
        self.assertNotEqual(self.run_script('evidence', '7', 'tests/probe.spec.ts', ok=False).returncode, 0)
        self.assertFalse(video.exists())

    def test_no_video_and_partial_failure_leave_no_success(self):
        self.run_script('up', '7', 'probe', '--regular')
        self.run_script('evidence', '7', 'tests/probe.spec.ts')
        result = self.run_script('evidence', '7', 'tests/probe.spec.ts', ok=False, CLIPS='0')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.wt / 'evidence' / 'issue-7-success.webm').exists())
        self.assertFalse((self.wt / 'evidence' / 'issue-7-success.json').exists())

    def test_explicit_version_matches_runtime_and_is_saved(self):
        self.run_script('up', '7', 'probe', '--regular', '--odoo-version', '17')
        state = self.state.read_text()
        self.assertIn('ODOO_VERSION=17.0', state)
        self.assertIn('TEMPLATE_VERSION=17.0.1.0', state)
        self.assertIn('ODOO_PYTHON=', state)
        self.assertIn('ADDONS_EXTRA=', state)

    def test_runtime_version_mismatch_creates_nothing(self):
        result = self.run_script('up', '7', 'probe', '--regular', '--odoo-version', '18', ok=False,
                                 ODOO_ALLOW_UNTESTED='1')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('runtime reports 17.0', result.stderr)
        self.assertFalse(self.state.exists())
        self.assertFalse(self.wt.exists())
        self.assertFalse((self.root / 'dbs' / 'fixture_i7').exists())

    def test_template_version_mismatch_creates_nothing(self):
        result = self.run_script('up', '7', 'probe', '--regular', ok=False, FAKE_TEMPLATE_VERSION='18.0.1.0')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('template version mismatch', result.stderr)
        self.assertFalse(self.state.exists())
        self.assertFalse(self.wt.exists())

    def test_untested_version_requires_opt_in(self):
        result = self.run_script('up', '7', 'probe', '--regular', '--odoo-version', '18', ok=False,
                                 FAKE_RUNTIME_VERSION='18.0', FAKE_TEMPLATE_VERSION='18.0.1.0')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('untested', result.stderr)
        self.assertFalse(self.state.exists())

    def test_profile_selects_entire_runtime_and_preserves_non17_accounts(self):
        profiles = self.root / 'profiles'
        profiles.mkdir()
        version_dir = self.root / 'runtime18'
        version_dir.mkdir()
        python = version_dir / 'fake-python'
        shutil.copy2(self.bin / 'fake-python', python)
        self.odoo = version_dir / 'odoo18.py'
        self.odoo.write_text('import time\ntime.sleep(300)\n')
        (self.root / 'dbs' / 'fixture18').touch()
        (profiles / '18.0.sh').write_text(
            f'ODOO_PROFILE_VERSION=18.0\nODOO_BIN={self.odoo}\nODOO_PYTHON={python}\n'
            'ODOO_ADDONS_EXTRA=/version18/addons\nODOO_TEMPLATE_DB=fixture18\n'
            'ODOO_ALLOW_UNTESTED=1\nODOO_ACCOUNT_MODE=preserve\n')
        self.env.update(ODOO_VERSION_PROFILES_DIR=str(profiles), FAKE_RUNTIME_VERSION='18.0',
                        FAKE_TEMPLATE_VERSION='18.0.1.0')
        self.run_script('up', '7', 'probe', '--regular', '--odoo-version', '18')
        self.assertTrue((self.root / 'dbs' / 'fixture18_i7').exists())
        self.assertFalse((self.root / 'admin-reset').exists())
        self.assertIn('ADDONS_EXTRA=/version18/addons', self.state.read_text())
        self.run_script('down', '7', '--keep-worktree')
        # Profile edits must not replace the retained issue's verified identity.
        (profiles / '18.0.sh').write_text('ODOO_BIN=/missing\n')
        self.run_script('up', '7', 'probe', '--regular', ODOO_PYTHON='/missing', ODOO_BIN='/missing')
        self.assertTrue((self.root / 'dbs' / 'fixture18_i7').exists())
        self.run_script('down', '7', '--force')

    def test_resume_rejects_another_version_and_changed_template(self):
        self.run_script('up', '7', 'probe', '--regular')
        self.run_script('down', '7', '--keep-worktree')
        old_state = self.state.read_text()
        result = self.run_script('up', '7', 'probe', '--regular', '--odoo-version', '18', ok=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('cannot resume', result.stderr)
        result = self.run_script('up', '7', 'probe', '--regular', ok=False, FAKE_TEMPLATE_VERSION='17.0.2.0')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('retained template version changed', result.stderr)
        self.assertEqual(self.state.read_text(), old_state)
        self.assertFalse((self.root / 'dbs' / 'fixture_i7').exists())

    def test_resume_rejects_runtime_changed_in_place(self):
        self.run_script('up', '7', 'probe', '--regular')
        self.run_script('down', '7', '--keep-worktree')
        result = self.run_script('up', '7', 'probe', '--regular', ok=False, FAKE_RUNTIME_VERSION='18.0')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('runtime reports 18.0', result.stderr)
        self.assertFalse((self.root / 'dbs' / 'fixture_i7').exists())

    def test_non17_reset_is_rejected_and_event_port_is_probed(self):
        result = self.run_script('up', '7', 'probe', '--regular', '--odoo-version', '16', ok=False,
                                 ODOO_ALLOW_UNTESTED='1', ODOO_ACCOUNT_MODE='reset')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('reset is validated only', result.stderr)
        self.run_script('up', '7', 'probe', '--regular', '--odoo-version', '16', ODOO_ALLOW_UNTESTED='1',
                        FAKE_RUNTIME_VERSION='16.0', FAKE_TEMPLATE_VERSION='16.0.1.0',
                        FAKE_EVENT_FLAG='--longpolling-port')
        self.assertIn('longpolling_port = 8115', (self.wt / '.agent-odoo.conf').read_text())
        self.assertFalse((self.root / 'admin-reset').exists())

    def test_versioned_template_pointer_does_not_replace_legacy_pointer(self):
        self.state.parent.mkdir()
        (self.state.parent / 'template').write_text('legacy17\n')
        self.run_script('template', 'set', 'fixture18', '--odoo-version', '18',
                        FAKE_TEMPLATE_VERSION='18.0.1.0')
        self.assertEqual((self.state.parent / 'template-18.0').read_text().strip(), 'fixture18')
        self.assertEqual((self.state.parent / 'template').read_text().strip(), 'legacy17')

    def test_incomplete_profile_cannot_inherit_another_runtime(self):
        profiles = self.root / 'profiles'
        profiles.mkdir()
        (profiles / '18.0.sh').write_text('ODOO_PROFILE_VERSION=18.0\nODOO_ALLOW_UNTESTED=1\n')
        result = self.run_script('up', '7', 'probe', '--regular', '--odoo-version', '18', ok=False,
                                 ODOO_VERSION_PROFILES_DIR=str(profiles))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('profile must define', result.stderr)
        self.assertFalse(self.state.exists())

    def test_legacy_state_remains_cleanable_without_guessing_resume_identity(self):
        self.run_script('up', '7', 'probe', '--regular')
        self.run_script('down', '7', '--keep-worktree')
        self.state.write_text(self.state.read_text().replace('STATE_FORMAT=2', 'STATE_FORMAT=1'))
        result = self.run_script('up', '7', 'probe', '--regular', ok=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('legacy state', result.stderr)
        self.run_script('down', '7')
        self.assertFalse(self.state.exists())
        self.assertFalse(self.wt.exists())


if __name__ == '__main__':
    unittest.main()
