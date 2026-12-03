"""User guide step: template, checks, Markdown comment, PDF link and posting.

Run: python3 -m unittest discover -s tests/harness -v
PDF rendering needs Chromium and Google Fonts, so it is not run here; `gh` is a fake.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(os.environ.get('AGENT_SCRIPT_SOURCE', Path(__file__).resolve().parents[2]))
GUIDE = SOURCE / 'scripts' / 'odoo-agent-guide.py'

SAMPLE = '''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Payment Hold Guide</title>
<style>.ui { border: 1px solid #000; }</style></head>
<body><main class="page">
  <header>
    <div class="eyebrow">Payments · version 17.0.1.2.0</div>
    <h1>Payment Hold Guide</h1>
    <p>You can now hold a payment.</p>
  </header>
  {banner}
  <div class="who">
    <div><b>Hold</b><span>For the <b>Payments Manager</b> group.</span></div>
    <div><b>Search</b><span>For everyone.</span></div>
  </div>
  <section>
    <h2>Hold a payment</h2>
    <ol class="steps">
      <li><div>
        <p>Go to <span class="path">Payments → Lists</span> and open the list.</p>
        <p>Click <span class="ui">Hold | <bdi lang="ar">إيقاف</bdi></span>.</p>
      </div></li>
      <li><div><p>Click <span class="ui">Save</span>.</p></div></li>
    </ol>
    <div class="example" aria-label="Example">
      <h3>Example</h3>
      <div class="row"><span>Before: <b>1 row</b></span><span>After: <b>2 rows</b></span></div>
    </div>
    <div class="sub">
      <h3>What to fill in</h3>
      <div class="table-wrap"><table class="fields">
        <thead><tr><th>Field</th><th>What to enter</th></tr></thead>
        <tbody><tr><td><span class="ui">Amount | <bdi lang="ar">المبلغ</bdi></span></td><td>The fee *before* VAT.</td></tr></tbody>
      </table></div>
    </div>
    <ul class="plain"><li><span class="ui">Discard</span> closes the dialog.</li></ul>
    <p class="tip warn">Rows in <b>orange</b> need a cost center.</p>
    <p class="tip">Check the status first.</p>
  </section>
  <section>
    <h2>When the system refuses</h2>
    <div class="table-wrap"><table class="refuse">
      <thead><tr><th>Situation</th><th>What you see</th><th>What to do</th></tr></thead>
      <tbody><tr><td>Nothing picked</td><td><span class="msg">"Pick at least one request to add to …"</span></td><td>Pick one.</td></tr></tbody>
    </table></div>
  </section>
  <footer>Payments 17.0.1.2.0 · issue 7 · December 2026</footer>
</main></body></html>
'''
def sample(banner):
    return SAMPLE.replace('{banner}', banner)


BANNER = '<p class="untested">Not tested yet. Try it on a test system first.</p>'

FAKE_GH = r'''#!/usr/bin/env python3
import json, os, re, sys
state_path = os.environ['FAKE_GH_STATE']
state = json.load(open(state_path))
args = sys.argv[1:]
with open(state_path + '.log', 'a') as log:
    log.write(' '.join(args) + '\n')
def save():
    json.dump(state, open(state_path, 'w'))
if args[:2] == ['repo', 'view']:
    print('owner/repo')
elif args[0] == 'api' and '-X' in args:
    method = args[args.index('-X') + 1]
    body = json.load(sys.stdin)['body']
    if method == 'POST':
        number = re.search(r'issues/(\d+)/comments', args[3]).group(1)
        comment = {'id': len(state['comments']) + 100, 'issue': number, 'body': body}
        state['comments'].append(comment)
    else:
        comment_id = int(args[3].rsplit('/', 1)[1])
        comment = next(c for c in state['comments'] if c['id'] == comment_id)
        comment['body'] = body
    save()
    print(json.dumps({'html_url': 'https://example.test/c/%d' % comment['id']}))
elif args[0] == 'api' and '--paginate' in args:
    number = re.search(r'issues/(\d+)/comments', args[2]).group(1)
    marker = re.search(r'startswith\("(.+?)"\)', args[-1]).group(1)
    for comment in state['comments']:
        if comment['issue'] == number and comment['body'].startswith(marker):
            print(comment['id'])
elif args[0] == 'api':
    number = args[1].rsplit('/', 1)[1]
    target = {'title': 'Target %s' % number}
    if number in state['prs']:
        target['pull_request'] = {}
    print(json.dumps(target))
else:
    sys.exit('unexpected gh call: %s' % args)
'''


class GuideStep(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.state = self.root / 'state'
        self.state.mkdir()
        self.env = dict(os.environ, ODOO_AGENT_STATE=str(self.state))

    def run_guide(self, *args, env=None, cwd=None):
        return subprocess.run([sys.executable, str(GUIDE), *map(str, args)], capture_output=True, text=True,
                              env=env or self.env, cwd=cwd)

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')
        return path

    def set_mode(self, issue, mode):
        (self.state / f'issue-{issue}.env').write_text(f'ISSUE={issue}\nMODE={mode}\n')

    def test_new_fills_issue_and_drops_untested_notice_unless_fast(self):
        regular, fast = self.root / 'regular.html', self.root / 'fast.html'
        self.assertEqual(self.run_guide('new', 7, regular).returncode, 0)
        self.set_mode(8, 'fast')
        self.assertEqual(self.run_guide('new', 8, fast).returncode, 0)
        self.assertNotIn('class="untested"', regular.read_text())
        self.assertIn('class="untested"', fast.read_text())
        self.assertNotIn('untested:start', fast.read_text())
        self.assertIn('· issue 7 ·', regular.read_text())
        self.assertNotIn('{{month}}', regular.read_text())
        again = self.run_guide('new', 7, regular)
        self.assertNotEqual(again.returncode, 0)
        self.assertIn('already exists', again.stderr)

    def test_untouched_template_is_refused(self):
        guide = self.root / 'guide.html'
        self.run_guide('new', 7, guide)
        result = self.run_guide('check', 7, guide)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('unfilled placeholders', result.stderr)

    def test_check_follows_the_issue_mode(self):
        plain = self.write('plain.html', sample(''))
        marked = self.write('marked.html', sample(BANNER))
        self.assertEqual(self.run_guide('check', 7, plain).returncode, 0, self.run_guide('check', 7, plain).stderr)
        self.set_mode(7, 'fast')
        result = self.run_guide('check', 7, plain)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Not tested yet', result.stderr)
        self.assertEqual(self.run_guide('check', 7, marked).returncode, 0)
        self.set_mode(7, 'regular')
        result = self.run_guide('check', 7, marked)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('remove the "Not tested yet" notice', result.stderr)
        self.assertEqual(self.run_guide('check', 9, plain, '--fast').returncode, 1)

    def test_check_refuses_code_terms_and_a_wrong_title(self):
        coded = self.write('coded.html', sample('').replace(
            'You can now hold a payment.', 'Set payment_state on account.move.'))
        result = self.run_guide('check', 7, coded)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('payment_state', result.stderr)
        self.assertIn('account.move', result.stderr)
        titled = self.write('titled.html', sample('').replace(
            '<h1>Payment Hold Guide</h1>', '<h1>Payment Hold</h1>'))
        self.assertIn('"<Feature> Guide"', self.run_guide('check', 7, titled).stderr)
        jargon = self.write('jargon.html', sample('').replace(
            'You can now hold a payment.', 'A wizard opens.'))
        result = self.run_guide('check', 7, jargon)
        self.assertEqual(result.returncode, 0)
        self.assertIn('wizard', result.stderr)

    def test_comment_markdown(self):
        guide = self.write('guide.html', sample(BANNER))
        pdf = self.write('guide.pdf', '%PDF /Type /Pages /Type /Page /Type /Page')
        out = self.root / 'comment.md'
        result = self.run_guide('comment', 7, guide, pdf, out, '--url', 'https://example.test/guide.pdf')
        self.assertEqual(result.returncode, 0, result.stderr)
        text = out.read_text()
        self.assertTrue(text.startswith('<!-- odoo-agent-guide:issue-7 -->\n'))
        expected = [
            '**User guide (PDF):** [guide.pdf](https://example.test/guide.pdf) · A4, 2 pages',
            '<sub>Payments · version 17.0.1.2.0</sub>\n\n# Payment Hold Guide',
            '> [!CAUTION]\n> Not tested yet.',
            '| Hold | Search |\n| --- | --- |\n| For the **Payments Manager** group. | For everyone. |',
            '1. Go to **Payments → Lists** and open the list.\n\n   Click **Hold | إيقاف**.\n\n2. Click **Save**.',
            '> **Example**\n>\n> - Before: **1 row**\n> - After: **2 rows**',
            '| **Amount \\| المبلغ** | The fee \\*before\\* VAT. |',
            '- **Discard** closes the dialog.',
            '> [!WARNING]\n> Rows in **orange** need a cost center.',
            '> [!TIP]\n> Check the status first.',
            '| Nothing picked | *"Pick at least one request to add to …"* | Pick one. |',
            '---\n\n<sub>Payments 17.0.1.2.0 · issue 7 · December 2026</sub>',
        ]
        for fragment in expected:
            self.assertIn(fragment, text)

    def git(self, cwd, *args):
        subprocess.run(['git', '-C', str(cwd), *args], check=True, capture_output=True, text=True)

    def test_comment_links_the_pdf_at_a_pushed_commit(self):
        remote, repo = self.root / 'remote.git', self.root / 'repo'
        subprocess.run(['git', 'init', '-q', '--bare', str(remote)], check=True)
        subprocess.run(['git', 'init', '-q', '-b', 'main', str(repo)], check=True)
        self.git(repo, 'config', 'user.email', 'test@example.test')
        self.git(repo, 'config', 'user.name', 'Test')
        self.git(repo, 'remote', 'add', 'origin', str(remote))
        self.git(repo, 'commit', '-q', '--allow-empty', '-m', 'base')
        self.git(repo, 'push', '-q', 'origin', 'main')
        self.git(repo, 'remote', 'set-url', 'origin', 'git@github.com:owner/repo.git')
        self.git(repo, 'config', 'remote.origin.pushurl', str(remote))
        guide = self.write('guide.html', sample(''))
        pdf = repo / 'payments' / 'doc' / 'guides' / 'issue-7-guide.pdf'
        pdf.parent.mkdir(parents=True)
        pdf.write_text('%PDF /Type /Page')
        out = self.root / 'comment.md'

        result = self.run_guide('comment', 7, guide, pdf, out)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('uncommitted', result.stderr)
        self.git(repo, 'add', '.')
        self.git(repo, 'commit', '-q', '-m', 'guide')
        result = self.run_guide('comment', 7, guide, pdf, out)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('not pushed', result.stderr)
        self.git(repo, 'push', '-q', 'origin', 'main')
        self.git(repo, 'fetch', '-q', str(remote), 'main:refs/remotes/origin/main')
        result = self.run_guide('comment', 7, guide, pdf, out)
        self.assertEqual(result.returncode, 0, result.stderr)
        sha = subprocess.check_output(['git', '-C', str(repo), 'rev-parse', 'HEAD'], text=True).strip()
        self.assertIn(f'https://github.com/owner/repo/blob/{sha}/payments/doc/guides/issue-7-guide.pdf',
                      out.read_text())
        self.assertIn('A4, 1 page ·', out.read_text())
        dry = self.run_guide('comment', 7, guide, pdf, self.root / 'dry.md', '--dry-run')
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn('/blob/COMMIT/', (self.root / 'dry.md').read_text())

    def test_post_creates_then_updates_and_checks_the_target(self):
        bin_dir = self.root / 'bin'
        bin_dir.mkdir()
        gh = bin_dir / 'gh'
        gh.write_text(FAKE_GH)
        gh.chmod(0o755)
        state = self.write('gh.json', json.dumps({'prs': ['42'], 'comments': []}))
        env = dict(self.env, PATH=f'{bin_dir}{os.pathsep}{os.environ["PATH"]}', FAKE_GH_STATE=str(state))
        guide = self.write('guide.html', sample(''))
        pdf = self.write('guide.pdf', '%PDF /Type /Page')
        comment = self.root / 'comment.md'
        self.run_guide('comment', 7, guide, pdf, comment, '--url', 'https://example.test/a.pdf')

        first = self.run_guide('post', comment, '--pr', 42, env=env)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertIn('Posted the guide on PR #42', first.stdout)
        comment.write_text(comment.read_text().replace('a.pdf', 'b.pdf'))
        second = self.run_guide('post', comment, '--pr', 42, env=env)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertIn('Updated the guide on PR #42', second.stdout)
        comments = json.loads(state.read_text())['comments']
        self.assertEqual(len(comments), 1)
        self.assertIn('b.pdf', comments[0]['body'])

        self.assertEqual(self.run_guide('post', comment, '--issue', 5, env=env).returncode, 0)
        self.assertEqual(len(json.loads(state.read_text())['comments']), 2)
        wrong = self.run_guide('post', comment, '--issue', 42, env=env)
        self.assertNotEqual(wrong.returncode, 0)
        self.assertIn('is a pull request', wrong.stderr)
        wrong = self.run_guide('post', comment, '--pr', 5, env=env)
        self.assertIn('is an issue, not a pull request', wrong.stderr)

        dry = self.root / 'dry.md'
        dry.write_text(comment.read_text().replace('https://example.test/b.pdf', 'https://github.com/o/r/blob/COMMIT/x.pdf'))
        refused = self.run_guide('post', dry, '--pr', 42, env=env)
        self.assertIn('dry-run comment', refused.stderr)
        unmarked = self.write('unmarked.md', 'hello')
        self.assertIn('marker', self.run_guide('post', unmarked, '--pr', 42, env=env).stderr)


if __name__ == '__main__':
    unittest.main()
