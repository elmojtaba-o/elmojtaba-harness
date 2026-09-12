"""Exercise the public CLI with real Git repositories and real subprocess checks."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('harness', SOURCE / 'scripts/harness.py')
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)


class HarnessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'product'
        self.root.mkdir()
        self.git('init', '-q')
        self.git('config', 'user.name', 'Harness Test')
        self.git('config', 'user.email', 'test@example.invalid')
        self.git('config', 'commit.gpgsign', 'false')
        self.configure([sys.executable, '-c', 'assert 2 + 2 == 4'])
        self.commit()

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.root), *args], text=True).strip()

    def commit(self):
        self.git('add', '.')
        self.git('commit', '-qm', 'test snapshot')

    def configure(self, command, timeout=10):
        (self.root / 'harness.json').write_text(json.dumps({'schema_version': 1, 'checks': [
            {'name': 'acceptance', 'command': command, 'timeout_seconds': timeout}]}))

    def cli(self, *args, root=None):
        return subprocess.run([sys.executable, str(SOURCE / 'scripts/harness.py'),
                               '--repo', str(root or self.root), *args],
                              text=True, capture_output=True)

    def success(self, result):
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_pass_and_verify_do_not_dirty_project(self):
        self.success(self.cli('check'))
        self.success(self.cli('verify'))
        self.assertEqual(self.git('status', '--porcelain'), '')

    def test_failed_attempt_removes_old_success(self):
        self.configure([sys.executable, '-c', 'import os; assert not os.getenv("HARNESS_TEST_FAIL")'])
        self.commit()
        self.success(self.cli('check'))
        old = os.environ.get('HARNESS_TEST_FAIL')
        try:
            os.environ['HARNESS_TEST_FAIL'] = '1'
            self.assertNotEqual(self.cli('check').returncode, 0)
        finally:
            if old is None:
                os.environ.pop('HARNESS_TEST_FAIL', None)
            else:
                os.environ['HARNESS_TEST_FAIL'] = old
        self.assertNotEqual(self.cli('verify').returncode, 0)

    def test_dirty_preflight_invalidates_success(self):
        self.success(self.cli('check'))
        extra = self.root / 'untracked.txt'
        extra.write_text('unfinished work')
        self.assertNotEqual(self.cli('check').returncode, 0)
        extra.unlink()
        self.assertNotEqual(self.cli('verify').returncode, 0)

    def test_new_commit_rejects_stale_evidence(self):
        self.success(self.cli('check'))
        (self.root / 'feature.txt').write_text('new behavior')
        self.commit()
        self.assertNotEqual(self.cli('verify').returncode, 0)

    def test_command_that_changes_code_cannot_pass(self):
        self.configure([sys.executable, '-c', 'from pathlib import Path; Path("generated.txt").write_text("changed")'])
        self.commit()
        self.assertNotEqual(self.cli('check').returncode, 0)
        self.assertFalse(harness.evidence_path(self.root.resolve()).exists())

    def test_empty_checks_do_not_pass(self):
        (self.root / 'harness.json').write_text('{"schema_version":1,"checks":[]}')
        self.commit()
        self.assertNotEqual(self.cli('check').returncode, 0)

    def test_timeout_produces_no_success(self):
        self.configure([sys.executable, '-c', 'import time; time.sleep(5)'], timeout=1)
        self.commit()
        self.assertNotEqual(self.cli('check').returncode, 0)
        self.assertNotEqual(self.cli('verify').returncode, 0)

    def test_arguments_are_not_shell_expanded(self):
        self.configure([sys.executable, '-c', 'import sys; assert sys.argv[1] == "$(touch accidental)"', '$(touch accidental)'])
        self.commit()
        self.success(self.cli('check'))
        self.assertFalse((self.root / 'accidental').exists())

    def test_forged_incomplete_record_rejected(self):
        self.success(self.cli('check'))
        path = harness.evidence_path(self.root.resolve())
        data = json.loads(path.read_text())
        data['checks'] = []
        path.write_text(json.dumps(data))
        self.assertNotEqual(self.cli('verify').returncode, 0)

    def test_worktree_isolated_and_resumable(self):
        destination = Path(self.temp.name) / 'first-slice'
        self.success(self.cli('start', 'first-slice', '--path', str(destination)))
        self.assertEqual(subprocess.check_output(['git', '-C', str(destination), 'branch', '--show-current'], text=True).strip(), 'task/first-slice')
        self.success(self.cli('check', root=destination))
        self.success(self.cli('verify', root=destination))
        self.assertNotEqual(self.cli('verify').returncode, 0)
        self.assertNotEqual(self.cli('start', 'first-slice', '--path', str(destination)).returncode, 0)
        self.assertTrue((destination / 'harness.json').exists())

    def test_worktree_inside_repository_rejected(self):
        self.assertNotEqual(self.cli('start', 'bad-location', '--path', str(self.root / 'nested')).returncode, 0)
        self.assertFalse((self.root / 'nested').exists())

    def test_installed_product_acceptance_end_to_end(self):
        # Install into an empty repository, then create a real tiny product and tests.
        (self.root / 'harness.json').unlink()
        result = subprocess.run([sys.executable, str(SOURCE / 'scripts/install.py'), '--target', str(self.root)], capture_output=True, text=True)
        self.success(result)
        (self.root / '.gitignore').write_text('__pycache__/\n')
        (self.root / 'calculator.py').write_text('def total(prices):\n    return sum(prices)\n')
        (self.root / 'test_product.py').write_text('import unittest\nfrom calculator import total\nclass Product(unittest.TestCase):\n    def test_total(self):\n        self.assertEqual(total([10, 5]), 15)\n    def test_empty(self):\n        self.assertEqual(total([]), 0)\n')
        self.configure([sys.executable, '-m', 'unittest', 'test_product', '-v'])
        self.commit()
        installed = self.root / 'scripts/harness.py'
        for command in ['check', 'verify']:
            self.success(subprocess.run([sys.executable, str(installed), '--repo', str(self.root), command], capture_output=True, text=True))


if __name__ == '__main__':
    unittest.main()
