"""Installer invariants for new and existing projects."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1]


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'target'
        self.root.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True)

    def install(self):
        return subprocess.run([sys.executable, str(SOURCE / 'scripts/install.py'), '--target', str(self.root)], capture_output=True, text=True)

    def test_repeatable_and_preserves_project_choices(self):
        (self.root / 'AGENTS.md').write_text('Project rules')
        (self.root / 'package.json').write_text('{"name":"existing"}')
        for _ in range(2):
            result = self.install()
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.root / 'AGENTS.md').read_text(), 'Project rules')
        self.assertEqual((self.root / 'package.json').read_text(), '{"name":"existing"}')
        self.assertTrue((self.root / '.agents/skills/product-harness/SKILL.md').is_file())
        self.assertEqual((self.root / 'HARNESS-LICENSE').read_bytes(), (SOURCE / 'LICENSE').read_bytes())

    def test_conflict_stops_all_copying(self):
        (self.root / 'harness.json').write_text('existing config')
        self.assertNotEqual(self.install().returncode, 0)
        self.assertFalse((self.root / 'scripts').exists())
        self.assertEqual((self.root / 'harness.json').read_text(), 'existing config')

    def test_symlink_not_followed(self):
        outside = Path(self.temp.name) / 'outside'
        outside.mkdir()
        (self.root / '.agents').symlink_to(outside)
        self.assertNotEqual(self.install().returncode, 0)
        self.assertEqual(list(outside.iterdir()), [])
        self.assertFalse((self.root / 'scripts').exists())

    def test_file_in_parent_path_not_replaced(self):
        (self.root / 'docs').write_text('keep me')
        self.assertNotEqual(self.install().returncode, 0)
        self.assertFalse((self.root / 'scripts').exists())
        self.assertEqual((self.root / 'docs').read_text(), 'keep me')


if __name__ == '__main__':
    unittest.main()
