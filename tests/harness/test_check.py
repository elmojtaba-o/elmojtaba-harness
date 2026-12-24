"""Static checker: each check fails on a seeded mistake, and stays quiet on a sound change.

Run: python3 -m unittest discover -s tests/harness -v
Real Git repositories with small made-up addons; no Odoo, database or network.
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(os.environ.get('AGENT_SCRIPT_SOURCE', Path(__file__).resolve().parents[2]))
CHECK = SOURCE / 'scripts' / 'odoo-agent-check.py'

MANIFEST = """{
    'name': 'Demo Loan',
    'version': '17.0.1.2.0',
    'depends': ['base'],
    'data': ['security/ir.model.access.csv', 'views/loan_views.xml'],
}
"""
LOAN = """from odoo import fields, models


class DemoLoan(models.Model):
    _name = 'demo.loan'
    _description = 'Loan'

    name = fields.Char()
    project_id = fields.Many2one('demo.project')
    manager_code = fields.Char()

    def action_confirm(self):
        return self.env.ref('demo_loan.view_demo_loan_form')

    def action_close(self):
        return True

    def action_open(self):
        return True
"""
VIEWS = """<?xml version="1.0" encoding="utf-8"?>
<odoo>
    <record id="view_demo_loan_form" model="ir.ui.view">
        <field name="name">demo.loan.form</field>
        <field name="model">demo.loan</field>
        <field name="arch" type="xml"><form><field name="name"/></form></field>
    </record>
</odoo>
"""
ACCESS = 'id,name,model_id:id,group_id:id,perm_read\naccess_loan,loan,model_demo_loan,base.group_user,1\n' \
         'access_project,project,model_demo_project,base.group_user,1\n'
# A second module that uses the first one the way the October incident did.
REPORT = """from odoo import models


class DemoReport(models.AbstractModel):
    _name = 'demo.report'

    def loans(self, project, line):
        found = self.env['demo.loan'].sudo().search([('project_id', '=', project.id)])
        return found or line.loan_id.project_id
"""
LINE = """from odoo import fields, models


class DemoLine(models.Model):
    _name = 'demo.line'

    loan_id = fields.Many2one('demo.loan')
    project_id = fields.Many2one('demo.project')
"""
BASE = {
    'demo_loan/__init__.py': 'from . import models\n',
    'demo_loan/__manifest__.py': MANIFEST,
    'demo_loan/models/__init__.py': 'from . import loan, project\n',
    'demo_loan/models/loan.py': LOAN,
    'demo_loan/models/project.py': "from odoo import models\n\n\nclass DemoProject(models.Model):\n    _name = 'demo.project'\n",
    'demo_loan/tests/__init__.py': 'from . import test_loan\n',
    'demo_loan/tests/test_loan.py': 'from odoo.tests import TransactionCase\n\n\nclass TestLoan(TransactionCase):\n    pass\n',
    'demo_loan/views/loan_views.xml': VIEWS,
    'demo_loan/security/ir.model.access.csv': ACCESS,
    'demo_loan/migrations/17.0.1.1.0/post-migrate.py': 'def migrate(cr, version):\n    pass\n',
    'demo_report/__init__.py': 'from . import models\n',
    'demo_report/__manifest__.py': "{'name': 'Demo Report', 'version': '1.4', 'depends': ['demo_loan'], 'data': ['security/ir.model.access.csv']}\n",
    'demo_report/models/__init__.py': 'from . import line, report\n',
    'demo_report/models/report.py': REPORT,
    'demo_report/models/line.py': LINE,
    'demo_report/security/ir.model.access.csv': 'id,name,model_id:id,group_id:id,perm_read\naccess_line,line,model_demo_line,base.group_user,1\n',
    'README.md': 'demo\n',
}
BUMP = {'demo_loan/__manifest__.py': MANIFEST.replace('1.2.0', '1.3.0')}


class Check(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='agent-check-')
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name) / 'addons'
        self.repo.mkdir()
        self.env = {key: value for key, value in os.environ.items() if not key.startswith(('GIT_', 'ODOO_'))}
        self.env.update(ODOO_PYTHON=sys.executable, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', 'Test')
        self.git('config', 'user.email', 'test@example.invalid')
        self.commit(BASE)
        self.git('checkout', '-q', '-b', 'issue-7-change')

    def git(self, *args):
        return subprocess.run(['git', '-C', str(self.repo), *args], check=True, capture_output=True, text=True,
                              env=self.env).stdout.strip()

    def write(self, files):
        for name, text in files.items():
            path = self.repo / name
            if text is None:
                path.unlink()
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(text if isinstance(text, bytes) else text.encode('utf-8'))

    def commit(self, files, message='change'):
        self.write(files)
        self.git('add', '-A')
        self.git('commit', '-q', '-m', message)

    def run_check(self, *args, code=None, **env):
        result = subprocess.run([sys.executable, str(CHECK), '--repo', str(self.repo), *args],
                                capture_output=True, text=True, env=dict(self.env, **env), timeout=60)
        if code is not None:
            self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        return result.stdout + result.stderr

    def reported(self, output):
        """The kinds listed under New problems."""
        block = output.split('New problems:')[1].split('\n\n')[0] if 'New problems:' in output else ''
        return sorted(line.split(']')[0].strip(' [') for line in block.splitlines() if line.startswith('  ['))

    def expect(self, cases, bump=True):
        """name -> (files on the base, files of the change, expected kinds)"""
        start = self.git('rev-parse', 'main')
        for name, (base, change, kinds) in cases.items():
            with self.subTest(name):
                self.git('checkout', '-q', '-f', '-B', 'main', start)
                if base:
                    self.commit(base)
                self.git('checkout', '-q', '-B', 'issue-7-change')
                self.commit({**(BUMP if bump else {}), **change})
                output = self.run_check('check', '--base', 'main', code=1 if kinds else 0)
                self.assertEqual(self.reported(output), sorted(kinds), output)

    def test_sound_change_passes_and_leaves_the_repository_alone(self):
        self.commit({**BUMP, 'demo_loan/models/loan.py': LOAN.replace('return True', 'return False', 1)})
        self.write({'demo_loan/doc/notes.md': 'uncommitted'})
        before = (self.git('status', '--porcelain'), self.git('count-objects', '-v'), self.git('for-each-ref'),
                  (self.repo / '.git/index').read_bytes())
        output = self.run_check('check', '--base', 'main', code=0)
        self.assertIn('No new problems', output)
        self.assertIn('plus uncommitted work', output)
        self.assertIn('does not show that the change works in Odoo', output)
        self.assertEqual(before, (self.git('status', '--porcelain'), self.git('count-objects', '-v'),
                                  self.git('for-each-ref'), (self.repo / '.git/index').read_bytes()))

    def test_each_seeded_mistake_is_reported_alone(self):
        view = lambda text: {'demo_loan/views/loan_views.xml': VIEWS.replace('</odoo>', text + '</odoo>')}
        cases = {
            'syntax': {'demo_loan/models/loan.py': LOAN + '\n    def broken(self:\n', 'demo_loan/__manifest__.py': MANIFEST},
            'undefined-name': {'demo_loan/models/loan.py': LOAN.replace('return True', 'return settlement.id', 1)},
            'defined-twice': {'demo_loan/models/loan.py': LOAN + '\n    def action_close(self):\n        return False\n'},
            'not-imported': {'demo_loan/tests/test_more.py': BASE['demo_loan/tests/test_loan.py']},
            'missing-file': {'demo_loan/__manifest__.py': BUMP['demo_loan/__manifest__.py'].replace("'views/", "'views/gone.xml', 'views/")},
            'not-in-manifest': {'demo_loan/views/extra_views.xml': '<odoo/>'},
            'manifest': {'demo_loan/__manifest__.py': "{'name': NAME}\n"},
            'broken-xml': {'demo_loan/views/loan_views.xml': VIEWS.replace('</record>', '')},
            'missing-id': view('<menuitem id="menu_loan" action="action_nowhere"/>'),
            'no-access-rule': {'demo_loan/models/project.py': BASE['demo_loan/models/project.py']
                               + "\n\nclass DemoWizard(models.TransientModel):\n    _name = 'demo.wizard'\n"},
        }
        for kind, files in cases.items():
            with self.subTest(kind=kind):
                self.git('reset', '-q', '--hard', 'main')
                self.commit({**BUMP, **files})
                output = self.run_check('check', '--base', 'main', code=1)
                found = self.reported(output)
                # An unreadable file also hides what it defined; nothing else may be reported.
                extra = {'broken-xml': ['missing-id']}.get(kind, [])
                self.assertEqual([item for item in found if item not in extra], [kind], output)
                self.assertIn('Fix: ', output)

    def test_ids_groups_and_calls_are_followed(self):
        good = '''    <record id="group_loan" model="res.groups"><field name="name">Loan</field></record>
    <record id="action_loan" model="ir.actions.act_window">
        <field name="domain">[('id', '=', ref('view_demo_loan_form'))]</field>
        <field name="binding_model_id" ref="model_demo_loan"/>
    </record>
    <menuitem id="menu_loan" action="action_loan" groups="demo_loan.group_loan,base.group_user"/>
    <!-- <menuitem id="menu_old" action="action_nowhere"/> -->
'''
        self.commit({**BUMP, 'demo_loan/views/loan_views.xml': VIEWS.replace('</odoo>', good + '</odoo>')})
        self.run_check('check', '--base', 'main', code=0)
        for bad in ("groups=\"demo_loan.group_gone\"", "action=\"%(demo_loan.gone)d\"", 'parent="menu_gone"', 'action="gone"'):
            with self.subTest(bad=bad):
                self.write({'demo_loan/views/loan_views.xml': VIEWS.replace('</odoo>', f'{good}<menuitem id="m2" {bad}/></odoo>')})
                self.assertEqual(self.reported(self.run_check('check', '--base', 'main', code=1)), ['missing-id'])
        self.write({'demo_loan/views/loan_views.xml': VIEWS, 'demo_loan/models/loan.py':
                    LOAN.replace("self.env.ref('demo_loan.view_demo_loan_form')", "self.env.ref('demo_loan.gone', raise_if_not_found=False)")})
        self.run_check('check', '--base', 'main', code=0)

    def test_removing_an_id_another_module_uses_is_reported(self):
        self.git('checkout', '-q', 'main')
        self.commit({'demo_report/views/menu.xml': '<odoo><menuitem id="m" action="demo_loan.view_demo_loan_form"/></odoo>',
                     'demo_report/__manifest__.py': BASE['demo_report/__manifest__.py'].replace("'data': [", "'data': ['views/menu.xml', ")})
        self.git('checkout', '-q', '-B', 'issue-7-change')
        self.commit({**BUMP, 'demo_loan/views/loan_views.xml': '<odoo/>', 'demo_loan/models/loan.py':
                     LOAN.replace("self.env.ref('demo_loan.view_demo_loan_form')", 'True')})
        output = self.run_check('check', '--base', 'main', code=1)
        self.assertEqual(self.reported(output), ['missing-id'])
        self.assertIn('demo_report/views/menu.xml:1', output)

    def test_old_problems_are_counted_not_reported_and_scan_lists_them(self):
        self.git('checkout', '-q', 'main')
        self.commit({'demo_loan/tests/test_old.py': BASE['demo_loan/tests/test_loan.py']})
        self.git('checkout', '-q', '-B', 'issue-7-change')
        self.commit({**BUMP, 'demo_loan/models/loan.py': LOAN.replace('return True', 'return False', 1)})
        output = self.run_check('check', '--base', 'main', code=0)
        self.assertIn('not counted: 1', output)
        self.assertNotIn('test_old', output)
        self.assertIn('demo_loan/tests/test_old.py', self.run_check('scan', 'main', 'demo_loan', code=0))
        self.assertIn('Could not check', self.run_check('scan', 'main', 'demo_gone', code=2))

    def test_uncommitted_and_untracked_work_is_checked(self):
        self.write({**BUMP, 'demo_loan/models/loan.py': LOAN.replace('return True', 'return lost', 1),
                    'demo_loan/tests/test_new.py': BASE['demo_loan/tests/test_loan.py']})
        self.assertEqual(self.reported(self.run_check('check', '--base', 'main', code=1)), ['not-imported', 'undefined-name'])

    def test_version_and_script_are_compared_with_the_branch_as_it_is_now(self):
        script = 'demo_loan/migrations/17.0.1.3.0/post-migrate.py'
        self.commit({**BUMP, script: 'def migrate(cr, version):\n    pass\n',
                     'demo_loan/views/loan_views.xml': VIEWS.replace('demo.loan.form', 'demo.loan.form.new')})
        self.run_check('check', '--base', 'main', code=0)
        # Another change takes 17.0.1.3.0 on main first. Git merges the two without a conflict.
        self.git('checkout', '-q', 'main')
        self.commit({**BUMP, 'README.md': 'other change'})
        self.git('checkout', '-q', 'issue-7-change')
        output = self.run_check('check', '--base', 'main', code=1)
        self.assertEqual(self.reported(output), ['migration', 'version'])
        self.assertIn('never runs: the branch is already at 17.0.1.3.0', output)

    def test_script_above_the_manifest_does_not_run(self):
        self.commit({**BUMP, 'demo_loan/migrations/17.0.1.4.0/post-migrate.py': 'def migrate(cr, version):\n    pass\n'})
        self.assertIn('the manifest is only at 17.0.1.3.0', self.run_check('check', '--base', 'main', code=1))

    def test_short_and_long_versions_are_the_same(self):
        manifest = BASE['demo_report/__manifest__.py']
        self.commit({'demo_report/__manifest__.py': manifest.replace("'1.4'", "'17.0.1.4'").replace("'data': [", "'data': ['data/a.xml', "),
                     'demo_report/data/a.xml': '<odoo/>'})
        self.assertEqual(self.reported(self.run_check('check', '--base', 'main', code=1)), ['version'])
        self.write({'demo_report/__manifest__.py': (self.repo / 'demo_report/__manifest__.py').read_text().replace('17.0.1.4', '17.0.1.10')})
        self.run_check('check', '--base', 'main', code=0)

    def test_code_only_change_without_a_version_is_mentioned_not_failed(self):
        self.commit({'demo_loan/models/loan.py': LOAN.replace('return True', 'return False', 1),
                     'demo_loan/migrations/17.0.1.1.0/post-migrate.py': 'def migrate(cr, version):\n    return\n'})
        output = self.run_check('check', '--base', 'main', code=0)
        self.assertIn('Look at these: 2', output)
        self.assertIn('an old script is edited', output)
        self.git('reset', '-q', '--hard', 'main')
        self.commit({'demo_loan/doc/guide.md': 'x', 'demo_loan/tests/test_loan.py': BASE['demo_loan/tests/test_loan.py'] + '\n'})
        self.assertNotIn('Look at these', self.run_check('check', '--base', 'main', code=0))

    def test_only_what_an_upgrade_loads_needs_a_version(self):
        # Seen in real history: a manifest whose description was reworded is not a problem.
        self.commit({'demo_loan/__manifest__.py': MANIFEST.replace("'depends'", "'description': 'Reworded',\n    'depends'")})
        self.assertIn('Look at these: 1', self.run_check('check', '--base', 'main', code=0))
        self.commit({'demo_loan/__manifest__.py': MANIFEST.replace("['base']", "['base', 'demo_report']")})
        self.assertEqual(self.reported(self.run_check('check', '--base', 'main', code=1)), ['version'])

    def test_an_undefined_name_is_shown_where_it_is_used(self):
        # Another method uses the same name properly, and an old mistake elsewhere does not hide a new one.
        both = LOAN + '''
    def action_first(self):
        found = self.browse()
        return found

    def action_next(self):
        return [found.id for item in self]
'''
        line = both.splitlines().index('        return [found.id for item in self]') + 1
        self.git('checkout', '-q', 'main')
        self.commit({'demo_loan/models/project.py': BASE['demo_loan/models/project.py'] + '''
    def action_next(self):
        return found


class DemoOther(models.AbstractModel):
    _name = 'demo.other'

    def action_next(self):
        return True
'''})
        self.git('checkout', '-q', '-B', 'issue-7-change')
        self.commit({**BUMP, 'demo_loan/models/loan.py': both, 'demo_loan/models/project.py':
                     (self.repo / 'demo_loan/models/project.py').read_text().replace('return True', 'return found')})
        output = self.run_check('check', '--base', 'main', code=1)
        self.assertEqual(self.reported(output), ['undefined-name', 'undefined-name'])
        self.assertIn(f'demo_loan/models/loan.py:{line}\n      found is used in DemoLoan.action_next', output)
        self.assertIn('found is used in DemoOther.action_next', output)

    def test_a_clean_merge_that_duplicates_a_method_is_caught(self):
        extra = '    def action_cancel(self):\n        return True\n\n'
        self.commit({**BUMP, 'demo_loan/models/loan.py': LOAN.replace('    def action_confirm', extra + '    def action_confirm')})
        self.run_check('check', '--base', 'main', code=0)
        self.git('checkout', '-q', 'main')
        self.commit({'demo_loan/models/loan.py': LOAN + '\n' + extra.rstrip('\n') + '\n'})
        self.git('checkout', '-q', 'issue-7-change')
        self.assertEqual(self.reported(self.run_check('check', '--base', 'main', code=1)), ['defined-twice'])

    def test_conflict_is_a_problem_and_the_branch_is_still_checked(self):
        self.commit({**BUMP, 'demo_loan/models/loan.py': LOAN.replace('return True', 'return lost', 1)})
        self.git('checkout', '-q', 'main')
        self.commit({'demo_loan/models/loan.py': LOAN.replace('return True', 'return None', 1)})
        self.git('checkout', '-q', 'issue-7-change')
        output = self.run_check('check', '--base', 'main', code=1)
        self.assertEqual(self.reported(output), ['conflict', 'undefined-name'])
        self.assertEqual(self.git('status', '--porcelain'), '')

    def test_what_cannot_be_checked_is_never_a_pass(self):
        self.assertIn('no difference from main', self.run_check('check', '--base', 'main', code=2))
        self.commit({**BUMP, 'demo_loan/models/loan.py': LOAN + '\n'})
        self.assertIn('is not a commit here', self.run_check('check', '--base', 'origin/gone', code=2))
        self.assertIn('set ODOO_PYTHON', self.run_check('check', '--base', 'main', code=2, ODOO_PYTHON='/nonexistent/python'))
        outside = subprocess.run([sys.executable, str(CHECK), '--repo', self.temp.name, 'check', '--base', 'main'],
                                 capture_output=True, text=True, env=self.env)
        self.assertEqual(outside.returncode, 2, outside.stderr)

    def test_syntax_is_read_by_the_interpreter_saved_for_the_issue(self):
        # A stand-in for an older Odoo Python that refuses what this one accepts.
        old = Path(self.temp.name) / 'old python'
        old.write_text('#!/bin/sh\necho \'{"version": "3.10", "bad": {}}\'\n')
        old.chmod(0o755)
        state = Path(self.temp.name) / 'state'
        state.mkdir()
        (state / 'issue-7.env').write_text('ODOO_PYTHON=' + str(old).replace(' ', '\\ ') + '\n')
        self.commit({**BUMP, 'demo_loan/models/loan.py': LOAN + '\n'})
        env = {'ODOO_PYTHON': '', 'ODOO_AGENT_STATE': str(state)}
        self.assertIn('read by Python 3.10.', self.run_check('check', '--base', 'main', code=0, **env))
        (state / 'issue-7.env').unlink()
        self.assertIn('not known to be the one Odoo runs on', self.run_check('check', '--base', 'main', code=0, **env))

    def test_uses_of_a_removed_field_are_listed(self):
        self.commit({**BUMP, 'demo_loan/models/loan.py': LOAN.replace("    project_id = fields.Many2one('demo.project')\n", '')
                     .replace('    manager_code = fields.Char()\n', '    # manager_code was removed\n')})
        output = self.run_check('check', '--base', 'main', code=0)
        # demo.line keeps its own project_id: only the uses on demo.loan count.
        self.assertIn('demo.loan.project_id is removed but still used at demo_report/models/report.py:8, demo_report/models/report.py:9\n', output)
        self.assertNotIn('manager_code is removed', output)

    def test_moving_a_field_to_a_parent_model_is_not_a_removal(self):
        mixin = "\n\nclass DemoMixin(models.AbstractModel):\n    _name = 'demo.mixin'\n\n    project_id = fields.Many2one('demo.project')\n"
        self.commit({**BUMP, 'demo_loan/models/loan.py': LOAN.replace("    project_id = fields.Many2one('demo.project')\n", '')
                     .replace("    _name = 'demo.loan'\n", "    _name = 'demo.loan'\n    _inherit = ['demo.mixin']\n") + mixin})
        self.assertNotIn('is removed', self.run_check('check', '--base', 'main', code=0))

    def test_removed_model_still_named_elsewhere_is_listed(self):
        self.commit({**BUMP, 'demo_loan/models/project.py': 'from odoo import models\n',
                     'demo_loan/security/ir.model.access.csv': '\n'.join(ACCESS.splitlines()[:2]) + '\n'})
        self.assertIn('model demo.project is removed but still used', self.run_check('check', '--base', 'main', code=0))

    def test_reasons_for_a_regular_run(self):
        entry = LOAN.replace('return True', "return self.env['account.move'].create({'ref': self.name})", 1)
        rule = '<record id="rule_loan" model="ir.rule"><field name="model_id" ref="model_demo_loan"/></record>'
        cases = {
            'stored fields: demo.loan.amount': {'demo_loan/models/loan.py': LOAN.replace('    name =', '    amount = fields.Float()\n    name =')},
            'accounting: demo_loan/models/loan.py DemoLoan.action_close': {'demo_loan/models/loan.py': entry},
            'migration: demo_loan/migrations/17.0.1.3.0': {'demo_loan/migrations/17.0.1.3.0/post-migrate.py': 'def migrate(cr, version):\n    pass\n'},
            'access rights: demo_loan/views/loan_views.xml': {'demo_loan/views/loan_views.xml': VIEWS.replace('</odoo>', rule + '</odoo>')},
            'access rights: demo_loan/security/ir.model.access.csv': {'demo_loan/security/ir.model.access.csv': ACCESS.replace('group_user,1', 'group_system,1', 1)},
        }
        for reason, files in cases.items():
            with self.subTest(reason=reason):
                self.git('reset', '-q', '--hard', 'main')
                self.commit({**BUMP, **files})
                output = self.run_check('check', '--base', 'main', code=0)
                self.assertIn('A regular run is the default for this change:\n  ' + reason, output)
        # A label, a computed field, a report reading entries and a new wizard's own access line ask for nothing.
        quiet = LOAN.replace('name = fields.Char()', "name = fields.Char(string='Title')\n    total = fields.Float(compute='action_open')") \
            .replace('return True', "return self.env['account.move'].search([('debit', '>', 0)])", 1)
        self.git('reset', '-q', '--hard', 'main')
        self.commit({**BUMP, 'demo_loan/models/loan.py': quiet, 'demo_loan/models/project.py': BASE['demo_loan/models/project.py']
                     + "\n\nclass DemoWizard(models.TransientModel):\n    _name = 'demo.wizard'\n",
                     'demo_loan/security/ir.model.access.csv': ACCESS + 'access_wizard,wizard,model_demo_wizard,base.group_user,1\n'})
        self.assertNotIn('A regular run is the default', self.run_check('check', '--base', 'main', code=0))

    def twin(self, **options):
        return self.run_check('twin', '--base', 'uat', '--head', 'issue-7-uat', '--other', 'issue-7-change', '--other-base', 'main', **options)

    def test_twin_compares_the_change_not_the_branches(self):
        change = LOAN.replace('return True', 'return False', 1)
        self.commit({**BUMP, 'demo_loan/models/loan.py': change})
        self.git('checkout', '-q', '-b', 'uat', 'main')
        self.commit({'demo_loan/__manifest__.py': MANIFEST.replace('1.2.0', '1.8.0')})
        self.git('checkout', '-q', '-b', 'issue-7-uat')
        self.commit({'demo_loan/__manifest__.py': MANIFEST.replace('1.2.0', '1.9.0'), 'demo_loan/models/loan.py': change})
        output = self.twin(code=0)
        self.assertIn('Same change: 1 files, 2 lines.', output)
        self.assertIn('identical on both branches', output)

        self.commit({'demo_loan/models/loan.py': LOAN.replace('return True', 'return None', 1)})
        output = self.twin(code=1)
        self.assertIn('DIFFER in 1 of 1 files', output)
        self.assertIn('demo_loan/models/loan.py: only for uat: +        return None', output)

    def test_twin_accepts_a_migration_moved_to_the_branch_version(self):
        script = 'def migrate(cr, version):\n    cr.execute("SELECT 1")\n'
        self.commit({**BUMP, 'demo_loan/migrations/17.0.1.3.0/post-migrate.py': script})
        self.git('checkout', '-q', '-b', 'uat', 'main')
        self.commit({'demo_loan/__manifest__.py': MANIFEST.replace('1.2.0', '1.8.0')})
        self.git('checkout', '-q', '-b', 'issue-7-uat')
        moved = 'demo_loan/migrations/17.0.1.9.0/post-migrate.py'
        self.commit({'demo_loan/__manifest__.py': MANIFEST.replace('1.2.0', '1.9.0'), moved: script})
        self.assertIn('identical on both branches', self.twin(code=0))
        self.commit({moved: script.replace('SELECT 1', 'SELECT 2')})
        self.assertIn(moved + ': only for uat: +    cr.execute("SELECT 2")', self.twin(code=1))

    def test_twin_names_files_that_already_differed(self):
        self.commit({**BUMP, 'demo_loan/models/loan.py': LOAN.replace('return True', 'return False', 1)})
        self.git('checkout', '-q', '-b', 'uat', 'main')
        other = LOAN.replace('    name = fields.Char()', "    name = fields.Char(required=True)")
        self.commit({'demo_loan/models/loan.py': other})
        self.git('checkout', '-q', '-b', 'issue-7-uat')
        self.commit({**BUMP, 'demo_loan/models/loan.py': other.replace('return True', 'return False', 1)})
        self.assertIn('may act differently there:\n  demo_loan/models/loan.py', self.twin(code=0))

    def test_twin_sees_where_a_line_changed_and_what_shares_the_version_line(self):
        first, second = LOAN.replace('return True', 'return False', 1), 'return False'.join(LOAN.rsplit('return True', 1))
        self.commit({**BUMP, 'demo_loan/models/loan.py': first})
        self.git('checkout', '-q', '-b', 'uat', 'main')
        self.commit({'README.md': 'uat'})
        self.git('checkout', '-q', '-b', 'issue-7-uat')
        self.commit({**BUMP, 'demo_loan/models/loan.py': second})
        output = self.twin(code=1)
        self.assertIn('only for uat: +        return False   (in DemoLoan.action_open)', output)
        self.assertIn('only for main: +        return False   (in DemoLoan.action_close)', output)
        self.commit({'demo_loan/models/loan.py': first, 'demo_loan/__manifest__.py':
                     MANIFEST.replace("'17.0.1.2.0',", "'17.0.1.3.0', 'auto_install': True,")})
        self.assertIn('demo_loan/__manifest__.py: changed only for uat', self.twin(code=1))

    # ---- Found in review: each of these once passed, crashed or cried wolf.

    def test_an_edit_in_the_same_second_as_the_last_commit_is_seen(self):
        for _ in range(3):
            self.commit({**BUMP, 'demo_loan/models/loan.py': LOAN.replace('return True', 'return None', 1)})
            self.write({'demo_loan/models/loan.py': LOAN.replace('return True', 'return lost', 1)})
            self.assertEqual(self.reported(self.run_check('check', '--base', 'main', code=1)), ['undefined-name'])
            self.git('reset', '-q', '--hard', 'main')

    def test_a_conflict_without_a_file_name_is_a_conflict(self):
        self.git('checkout', '-q', 'main')
        self.commit({f'demo_loan/wiz/{name}.txt': name * 40 for name in 'abcd'})
        self.git('checkout', '-q', '-B', 'issue-7-change')
        for name, folder in zip('abcd', 'xxyy'):
            self.write({f'demo_loan/{folder}/{name}.txt': name * 40, f'demo_loan/wiz/{name}.txt': None})
        self.commit(BUMP)
        self.git('checkout', '-q', 'main')
        self.commit({'demo_loan/wiz/e.txt': 'e' * 40})
        self.git('checkout', '-q', 'issue-7-change')
        self.assertEqual(self.reported(self.run_check('check', '--base', 'main', code=1)), ['conflict'])

    def test_a_merge_of_the_base_not_yet_committed_is_no_conflict(self):
        self.commit({**BUMP, 'demo_loan/models/loan.py': LOAN.replace('return True', 'return 1', 1)})
        self.git('checkout', '-q', 'main')
        self.commit({'demo_loan/models/loan.py': LOAN.replace('return True', 'return 2', 1)})
        self.git('checkout', '-q', 'issue-7-change')
        subprocess.run(['git', '-C', str(self.repo), 'merge', '-q', 'main'], capture_output=True, env=self.env)
        self.assertIn('syntax', self.reported(self.run_check('check', '--base', 'main', code=1)))  # the markers
        self.write({'demo_loan/models/loan.py': LOAN.replace('return True', 'return 3', 1)})
        self.git('add', '-A')
        self.run_check('check', '--base', 'main', code=0)

    def test_files_outside_a_module_are_named_and_no_module_is_no_pass(self):
        self.commit({**BUMP, 'tools/run.py': 'def broken(:\n'})
        self.assertIn('belong to no module: tools/run.py', self.run_check('check', '--base', 'main', code=0))
        self.git('checkout', '-q', '-f', '--orphan', 'empty')
        self.git('rm', '-q', '-r', '-f', '.')
        self.commit({'a.py': 'a = 1\n'})
        self.git('checkout', '-q', '-b', 'more')
        self.commit({'a.py': 'a = 2\n'})
        self.assertIn('no Odoo module', self.run_check('check', '--base', 'empty', code=2))

    def test_modules_of_one_name_and_a_module_at_the_root(self):
        self.expect({'same name twice': ({'old/demo_loan/__manifest__.py': "{'name': 'Old', 'version': '1.0'}\n"},
                                         {'demo_loan/models/loan.py': LOAN + '\n    def broken(self:\n'}, ['syntax'])})
        self.git('checkout', '-q', '-f', '--orphan', 'root')
        self.git('rm', '-q', '-r', '-f', '.')
        self.commit({name[len('demo_loan/'):]: text for name, text in BASE.items() if name.startswith('demo_loan/')})
        self.git('checkout', '-q', '-b', 'change')
        self.commit({'__manifest__.py': BUMP['demo_loan/__manifest__.py'], 'models/loan.py': LOAN + '\n    def broken(self:\n'})
        self.assertEqual(self.reported(self.run_check('check', '--base', 'root', code=1)), ['syntax'])

    def test_a_module_that_disappears(self):
        mine = [name for name in BASE if name.startswith('demo_loan/')]
        self.commit(dict.fromkeys(mine))
        output = self.run_check('check', '--base', 'main', code=1)
        self.assertEqual(self.reported(output), ['missing-module'])
        self.assertIn('module demo_loan is no longer in the repository', output)
        self.git('reset', '-q', '--hard', 'main')
        self.git('mv', 'demo_loan', 'demo_credit')
        self.commit({'demo_credit/models/loan.py': LOAN.replace('demo_loan.view', 'demo_credit.view')})
        self.assertEqual(self.reported(self.run_check('check', '--base', 'main', code=1)), ['missing-module'])
        self.git('reset', '-q', '--hard', 'main')
        self.commit({'demo_loan/__manifest__.py': None})
        self.assertEqual(self.reported(self.run_check('check', '--base', 'main', code=1)), ['manifest', 'missing-module'])
        # Moving a module to another folder changes nothing for a database.
        self.git('reset', '-q', '--hard', 'main')
        (self.repo / 'addons').mkdir()
        self.git('mv', 'demo_loan', 'addons/demo_loan')
        self.commit({})
        self.assertNotIn('Look at these', self.run_check('check', '--base', 'main', code=0))

    def test_migrations_that_never_run(self):
        script = 'def migrate(cr, version):\n    pass\n'
        at = lambda name, text=script: {'demo_loan/migrations/' + name: text}
        higher = {'demo_loan/__manifest__.py': MANIFEST.replace('1.2.0', '1.4.0')}
        self.expect({
            'another Odoo': ({}, {**higher, **at('16.0.1.3.0/post-a.py')}, ['migration']),
            'not a version': ({}, at('v1.3.0/post-a.py'), ['migration']),
            'too many numbers': ({}, at('17.0.1.3.0.1/post-a.py'), ['migration']),
            'file name': ({}, at('17.0.1.3.0/post_a.py'), ['migration']),
            'no folder': ({}, at('post-a.py'), ['migration']),
            'no function': ({}, at('17.0.1.3.0/post-a.py', 'x = 1\n'), ['migration']),
            'zero with a new version': ({}, at('0.0.0/post-a.py'), []),
            'short folder': ({}, at('1.3.0/end-a.py'), []),
            'helper beside a script': ({}, {**at('17.0.1.3.0/post-a.py'), **at('17.0.1.3.0/helper.py', 'x = 1\n')}, []),
            'tests of migrations': ({}, at('tests/test_a.py', 'x = 1\n'), []),
        })
        self.expect({'zero without a new version': ({}, at('0.0.0/post-a.py'), ['migration'])}, bump=False)

    def test_two_digit_versions_are_not_an_odoo_series(self):
        old, new = (BASE['demo_report/__manifest__.py'].replace("'1.4'", f"'{version}'") for version in ('9.9', '10.0.1'))
        self.expect({'9.9 to 10.0.1': ({'demo_report/__manifest__.py': old},
                                       {'demo_report/__manifest__.py': new, 'demo_report/data.xml': None or '<odoo/>'}, ['not-in-manifest'])})

    def test_what_only_an_upgrade_brings_needs_a_version(self):
        view = LOAN.replace("    _description = 'Loan'\n", "    _description = 'Loan'\n    _auto = False\n") + '''
    def init(self):
        self.env.cr.execute("CREATE VIEW demo_loan AS SELECT 1")
'''
        self.expect({
            'sql of a view': ({'demo_loan/models/loan.py': view},
                              {'demo_loan/models/loan.py': view.replace('SELECT 1', 'SELECT 2')}, ['version']),
            'sql constraint': ({}, {'demo_loan/models/loan.py': LOAN + "\n    _sql_constraints = [('a', 'unique(name)', 'x')]\n"}, ['version']),
            'model without fields': ({}, {'demo_loan/models/loan.py': LOAN + "\n\nclass M(models.AbstractModel):\n    _name = 'demo.m'\n"},
                                     ['version']),
            'helper of a view': ({'demo_loan/models/loan.py': view + '\n    def totals(self):\n        return 1\n'},
                                 {'demo_loan/models/loan.py': view + '\n    def totals(self):\n        return 2\n'}, []),
            'part of a view': ({'demo_loan/models/loan.py': view.replace('"CREATE VIEW demo_loan AS SELECT 1"', 'self._sql()')
                                + '\n    def _sql(self):\n        return "SELECT 1"\n'},
                               {'demo_loan/models/loan.py': view.replace('"CREATE VIEW demo_loan AS SELECT 1"', 'self._sql()')
                                + '\n    def _sql(self):\n        return "SELECT 2"\n'}, ['version']),
            'methods moved to another class': ({}, {'demo_loan/models/loan.py': LOAN.replace('\n    def action_open(self):\n        return True\n', ''),
                                                    'demo_loan/models/project.py': BASE['demo_loan/models/project.py'] + '''

class DemoLoanMore(models.Model):
    _inherit = 'demo.loan'

    def action_open(self):
        return True
'''}, []),
            'licence and translation template': ({}, {'demo_loan/LICENSE': 'x', 'demo_loan/i18n/demo_loan.pot': 'x'}, []),
        }, bump=False)

    def test_an_unlisted_file_is_not_excused_by_a_lookalike(self):
        js = lambda pattern: MANIFEST.replace('1.2.0', '1.3.0').replace("    'data'", f"    'assets': {{'web.assets_backend': ['{pattern}']}},\n    'data'")
        self.expect({
            'commented out': ({}, {'demo_loan/__manifest__.py': BUMP['demo_loan/__manifest__.py'].replace("    'data'", "    # 'views/extra_views.xml'\n    'data'"),
                                   'demo_loan/views/extra_views.xml': '<odoo/>'}, ['not-in-manifest']),
            'same name in another folder': ({}, {'demo_loan/wizard/loan_views.xml': '<odoo/>'}, ['not-in-manifest']),
            'part of a longer name': ({}, {'demo_loan/data/views.xml': '<odoo/>'}, ['not-in-manifest']),
            'names itself': ({}, {'demo_loan/data/me.xml': '<odoo><!-- me.xml --></odoo>'}, ['not-in-manifest']),
            'opened by the code': ({}, {'demo_loan/data/sample.csv': 'a\n', 'demo_loan/models/project.py':
                                        BASE['demo_loan/models/project.py'] + "\n    SAMPLE = 'demo_loan/data/sample.csv'\n"}, []),
            'asset below the folder': ({}, {'demo_loan/__manifest__.py': js('demo_loan/static/src/js/*.js'), 'demo_loan/static/src/js/b.js': '',
                                            'demo_loan/static/src/js/sub/a.js': ''}, ['not-in-manifest']),
            'asset at any depth': ({}, {'demo_loan/__manifest__.py': js('demo_loan/static/src/**/*.js'), 'demo_loan/static/src/b.js': '',
                                        'demo_loan/static/src/js/sub/a.js': ''}, []),
            'dot in the path': ({}, {'demo_loan/__manifest__.py': BUMP['demo_loan/__manifest__.py'].replace('views/loan', './views/loan')}, []),
        })

    def test_text_odoo_cannot_read(self):
        code, latin = LOAN.encode(), "    # caf\xe9\n".encode('latin-1')
        self.expect({
            'python': ({}, {'demo_loan/models/loan.py': code + latin}, ['syntax']),
            'python that says so': ({}, {'demo_loan/models/loan.py': b'# -*- coding: latin-1 -*-\n' + code + latin}, []),
            'byte order mark': ({}, {'demo_loan/models/loan.py': b'\xef\xbb\xbf' + code}, []),
            'xml': ({}, {'demo_loan/views/loan_views.xml': VIEWS.encode().replace(b'loan.form', b'loan\xff')}, ['broken-xml']),
            'csv': ({}, {'demo_loan/security/ir.model.access.csv': ACCESS.encode().replace(b',loan,', b',l\xea,')}, ['broken-csv']),
            'markers in a csv': ({}, {'demo_loan/security/ir.model.access.csv': ACCESS + '<<<<<<< HEAD\n=======\n>>>>>>> main\n'}, ['conflict']),
            'manifest that is not one dictionary': ({}, {'demo_loan/__manifest__.py': 'manifest = ' + BUMP['demo_loan/__manifest__.py']}, ['manifest']),
        })

    def test_an_old_mistake_does_not_hide_a_new_one(self):
        again = '\n    def action_close(self):\n        return False\n'
        self.expect({'third definition': ({'demo_loan/models/loan.py': LOAN + again}, {'demo_loan/models/loan.py': LOAN + again + again},
                                          ['defined-twice'])})

    def test_access_rules_that_count(self):
        project, manifest = BASE['demo_loan/models/project.py'], BUMP['demo_loan/__manifest__.py']
        wizard = {'demo_loan/models/project.py': project + "\n\nclass W(models.TransientModel):\n    _name = 'demo.wizard'\n"}
        rule = '<odoo><record id="a" model="ir.model.access"><field name="model_id" {}/></record></odoo>'
        listed = manifest.replace("'views/", "'security/more.xml', 'views/")
        self.expect({
            'direct import': ({}, {'demo_loan/models/project.py': project.replace('import models', 'import models\nfrom odoo.models import TransientModel')
                                   + "\n\nclass W(TransientModel):\n    _name = 'demo.wizard'\n"}, ['no-access-rule']),
            'two names at once': ({}, {'demo_loan/models/project.py': project
                                       + "\n\nclass W(models.Model):\n    _name = _description = 'demo.wizard'\n"}, ['no-access-rule']),
            'rule in a file that is not loaded': ({}, {**wizard, 'demo_loan/doc/x.csv': ACCESS + 'w,w,model_demo_wizard,base.group_user,1\n'},
                                                  ['no-access-rule']),
            'by search': ({}, {**wizard, 'demo_loan/__manifest__.py': listed, 'demo_loan/security/more.xml':
                               rule.format('''search="[('model', '=', 'demo.wizard')]"''')}, []),
            'by eval': ({}, {**wizard, 'demo_loan/__manifest__.py': listed, 'demo_loan/security/more.xml':
                             rule.format('''eval="ref('model_demo_wizard')"''')}, []),
        })

    def test_ids_odoo_creates_and_ids_in_templates(self):
        view = lambda text: {'demo_loan/views/loan_views.xml': VIEWS.replace('</odoo>', text + '</odoo>')}
        mail = BASE['demo_loan/models/project.py'] + "    _inherit = 'mail.thread'\n"
        self.expect({
            'model that is only a parent': ({}, {'demo_loan/models/project.py': mail, **view(
                '<record id="r" model="ir.rule"><field name="model_id" ref="model_mail_thread"/></record>')}, ['missing-id']),
            'model named by a constant': ({}, {'demo_loan/models/project.py': BASE['demo_loan/models/project.py']
                                               + "\n\nNAME = 'demo.' + 'odd'\n\n\nclass Odd(models.AbstractModel):\n    _name = NAME\n", **view(
                '<record id="r" model="ir.rule"><field name="model_id" ref="model_demo_odd"/></record>')}, []),
            'env behind an object': ({}, view('<template id="t"><t t-if="o.env.ref(\'demo_loan.gone\')"/></template>'), ['missing-id']),
            'percent in python code': ({}, view('<record id="s" model="ir.actions.server"><field name="code">log("%(count)d" % x)</field></record>'), []),
            'percent in a view': ({}, view('<record id="v" model="ir.ui.view"><field name="arch" type="xml"><form><button name="%(gone)d"/></form>'
                                           '</field></record>'), ['missing-id']),
        })

    def test_imports_of_missing_files(self):
        self.expect({
            'never added': ({}, {'demo_loan/models/__init__.py': 'from . import loan, project, settlement\n'}, ['missing-file']),
            'ignored by git': ({'.gitignore': 'settlement.py\n'}, {'demo_loan/models/__init__.py': 'from . import loan, project, settlement\n',
                                                                   'demo_loan/models/settlement.py': 'x = 1\n'}, ['missing-file']),
            'optional': ({}, {'demo_loan/models/project.py': 'try:\n    from . import extra\nexcept ImportError:\n    extra = None\n'
                              + BASE['demo_loan/models/project.py']}, []),
            'a name, not a file': ({}, {'demo_loan/models/__init__.py': 'LIMIT = 3\nfrom . import loan, project\n', 'demo_loan/models/project.py':
                                        BASE['demo_loan/models/project.py'] + '\nfrom . import LIMIT\nfrom .loan import DemoLoan\n'}, []),
        })

    def test_names_that_are_fine(self):
        self.expect({
            'annotation naming a class beside it': ({}, {'demo_loan/models/project.py': BASE['demo_loan/models/project.py']
                                                         + '\n    class Meta:\n        pass\n\n    def typed(self, meta: Meta) -> Meta:\n        return meta\n'}, []),
            'registered under a dummy name': ({}, {'demo_loan/models/project.py': BASE['demo_loan/models/project.py']
                                                   + '\n    def _(self):\n        pass\n\n    def _(self, x):\n        return __name__\n'}, []),
        })
        self.commit({'demo_loan/models/project.py': 'from os.path import *\n' + (self.repo / 'demo_loan/models/project.py').read_text()})
        self.assertIn('uses "import *"', self.run_check('check', '--base', 'main', code=0))

    def test_a_fault_in_the_checker_is_never_new_problems(self):
        self.commit({**BUMP, 'demo_loan/models/loan.py': LOAN + '\n'})
        blob = self.git('rev-parse', 'main:demo_loan/models/loan.py')  # only on the base
        stored = self.repo / '.git/objects' / blob[:2] / blob[2:]
        kept = stored.read_bytes()
        stored.unlink()
        self.assertIn('not in this clone', self.run_check('check', '--base', 'main', code=2))
        stored.write_bytes(kept)
        broken = 'import runpy, sys; sys.argv = sys.argv[1:]; import ast; ast.literal_eval = lambda text: 1 / 0; runpy.run_path(sys.argv[0], run_name="__main__")'
        result = subprocess.run([sys.executable, '-c', broken, str(CHECK), '--repo', str(self.repo), 'check', '--base', 'main'],
                                capture_output=True, text=True, env=self.env)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('ZeroDivisionError in the checker itself', result.stderr)
        self.git('reset', '-q', '--hard', 'main')
        self.commit({'demo_loan/__manifest__.py': BUMP['demo_loan/__manifest__.py'].replace("    'data'", "    'assets': {'web.assets_backend': [None]},\n    'data'"),
                     'demo_loan/models/project.py': BASE['demo_loan/models/project.py'] + "\n\nclass Odd:\n    _name = ['a.b']\n"})
        self.run_check('check', '--base', 'main', code=0)

    def test_repository_settings_and_names_change_nothing(self):
        hooks = Path(self.temp.name) / 'hooks'
        hooks.mkdir()
        (hooks / 'post-index-change').write_text('#!/bin/sh\ntouch .git/hook-ran\n')
        (hooks / 'post-index-change').chmod(0o755)
        self.commit({**BUMP, 'demo_loan/doc/caf\u00e9 "x".md': 'x'})
        self.git('config', 'core.splitIndex', 'true')
        self.git('config', 'core.hooksPath', str(hooks))
        (self.repo / 'main').mkdir()
        self.write({'main/notes.txt': 'a folder named like the base'})
        listing = lambda: sorted(str(path) for path in (self.repo / '.git').rglob('*'))
        before = listing()
        self.run_check('check', '--base', 'main', code=0)
        self.assertEqual(before, listing())
        odd = Path(self.temp.name) / 'od:d "q"'
        self.repo.rename(odd)
        self.repo = odd
        self.run_check('check', '--base', 'main', code=0)


if __name__ == '__main__':
    unittest.main()
