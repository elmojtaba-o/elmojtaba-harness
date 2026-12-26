"""Installer never overwrites existing project files or follows destination links."""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[2]


class Install(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name) / 'target'
        self.repo.mkdir()
        subprocess.run(['git', 'init', '-q', str(self.repo)], check=True)

    def run_install(self, *args):
        return subprocess.run(['python3', str(SOURCE / 'scripts/install.py'), '--target', str(self.repo), *args],
                              capture_output=True, text=True)

    def test_install_is_repeatable_and_preserves_agent_rules(self):
        (self.repo / 'AGENTS.md').write_text('Existing rules')
        for _ in range(2):
            result = self.run_install()
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.repo / 'AGENTS.md').read_text(), 'Existing rules')
        self.assertEqual((self.repo / 'HARNESS-LICENSE').read_text(), (SOURCE / 'LICENSE').read_text())
        self.assertTrue((self.repo / 'scripts/odoo-agent-version.py').exists())
        self.assertTrue((self.repo / 'skills/elmojtaba-harness/SKILL.md').exists())
        self.assertTrue((self.repo / 'skills/harness-execution/user-guide.md').exists())
        self.assertTrue((self.repo / 'skills/harness-execution/delivery.md').exists())
        self.assertTrue((self.repo / 'scripts/odoo-agent-check.py').exists())
        self.assertTrue((self.repo / 'scripts/odoo-agent-health.py').exists())
        self.assertTrue((self.repo / 'skills/elmojtaba-harness/upkeep.md').exists())
        self.assertTrue((self.repo / 'skills/elmojtaba-harness/lessons.md').exists())
        self.assertTrue((self.repo / 'skills/harness-planning/premise.md').exists())
        self.assertTrue((self.repo / 'skills/harness-planning/saved-plan.md').exists())
        self.assertTrue((self.repo / 'skills/harness-planning/situation.md').exists())
        self.assertTrue((self.repo / 'skills/harness-planning/full-plan.md').exists())
        self.assertTrue((self.repo / 'skills/harness-planning/checklists.md').exists())
        self.assertIn('Lauren Tan', (self.repo / 'skills/harness-planning/premise-LICENSE.txt').read_text())
        self.assertTrue((self.repo / 'scripts/odoo-agent-guide-template.html').exists())

    def test_links_between_installed_skills_resolve(self):
        self.assertEqual(self.run_install().returncode, 0)
        anchor = lambda title: re.sub(r'[^\w -]', '', title.lower()).strip().replace(' ', '-')
        for page in (self.repo / 'skills').rglob('*.md'):
            for file, part in re.findall(r'\]\((?!https?:)([^)#\s]*)(?:#([^)\s]+))?\)', page.read_text()):
                goal = (page.parent / file) if file else page
                with self.subTest(page=page.name, link=file, part=part):
                    self.assertTrue(goal.is_file())
                    if part:
                        self.assertIn(part, [anchor(title) for title in re.findall(r'^#+ (.+)$', goal.read_text(), re.M)])

    def test_conflicts_abort_before_any_files_are_copied(self):
        (self.repo / 'package.json').write_text('{"name":"existing"}')
        result = self.run_install()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.repo / 'scripts').exists())
        self.assertEqual((self.repo / 'package.json').read_text(), '{"name":"existing"}')
        result = self.run_install('--skip-test-scaffold')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_destination_symlink_is_rejected(self):
        external = Path(self.temp.name) / 'external'
        external.mkdir()
        (self.repo / 'scripts').symlink_to(external)
        result = self.run_install()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(list(external.iterdir()), [])

    def test_parent_file_conflict_aborts_before_copy(self):
        (self.repo / 'skills').write_text('existing file')
        result = self.run_install()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.repo / 'scripts').exists())
        self.assertEqual((self.repo / 'skills').read_text(), 'existing file')
