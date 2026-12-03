#!/usr/bin/env python3
"""End-user guide for a harness PR: start it from the template, check it, print
it to PDF, turn it into the PR comment, and post or update that comment.

  new     <issue> <guide.html> [--fast]
  check   <issue> <guide.html> [--fast]
  render  <issue> <guide.html> <guide.pdf> [--fast]
  comment <issue> <guide.html> <guide.pdf> <comment.md> [--dry-run | --url URL] [--repo OWNER/NAME]
  post    <comment.md> (--pr N | --issue N) [--repo OWNER/NAME]

The guide HTML stays local (evidence/issue-N-guide.html); the PDF is committed
with the module (<module>/doc/guides/issue-N-guide.pdf). See
skills/harness-execution/user-guide.md.
"""
import argparse
import datetime
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import quote

SCRIPT_DIR = Path(__file__).resolve().parent
TEMPLATE = SCRIPT_DIR / 'odoo-agent-guide-template.html'
RENDERER = SCRIPT_DIR / 'odoo-agent-guide-pdf.mjs'
MARKER = '<!-- odoo-agent-guide:issue-{} -->'
MARKER_RE = re.compile(r'<!-- odoo-agent-guide:issue-(\d+) -->')
COMMENT_LIMIT = 65536
UNTESTED_BLOCK = re.compile(r'[ \t]*<!-- untested:start.*?<!-- untested:end -->[ \t]*\n?', re.S)
VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr'}
BLOCK = {'p', 'div', 'section', 'header', 'footer', 'main', 'ol', 'ul', 'table', 'h1', 'h2', 'h3', 'h4'}
CODE_TERM = re.compile(r'\b[a-z][a-z0-9]*_[a-z0-9_]+\b|\b[a-z]{2,}(?:\.[a-z_]{2,}){1,}\b')
JARGON = re.compile(r'\b(many2one|one2many|many2many|wizard|recordset|ORM|ACL|XML|onchange|sudo|superuser|'
                    r'record rule|compute[ds]?|cron|context|res_id|xmlid|traceback)\b', re.I)


def die(message):
    raise SystemExit('odoo-agent-guide: ' + message)


# ---------------------------------------------------------------- HTML tree

class Node:
    def __init__(self, tag, attrs=(), parent=None):
        self.tag, self.attrs, self.parent, self.children = tag, dict(attrs), parent, []

    @property
    def classes(self):
        return (self.attrs.get('class') or '').split()

    def has(self, cls):
        return cls in self.classes

    def elements(self):
        return [child for child in self.children if isinstance(child, Node)]

    def walk(self):
        for child in self.elements():
            yield child
            yield from child.walk()

    def find_all(self, tag=None, cls=None):
        return [node for node in self.walk()
                if (tag is None or node.tag == tag) and (cls is None or node.has(cls))]

    def text(self):
        return ''.join(child.text() if isinstance(child, Node) else child for child in self.children)

    def plain(self):
        return ' '.join(self.text().split())


class TreeBuilder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node('#root')
        self.current = self.root

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.current)
        self.current.children.append(node)
        if tag not in VOID:
            self.current = node

    def handle_startendtag(self, tag, attrs):
        self.current.children.append(Node(tag, attrs, self.current))

    def handle_endtag(self, tag):
        node = self.current
        while node is not self.root and node.tag != tag:
            node = node.parent
        if node is not self.root:
            self.current = node.parent

    def handle_data(self, data):
        if self.current.tag not in ('style', 'script'):
            self.current.children.append(data)


def parse(path):
    builder = TreeBuilder()
    builder.feed(Path(path).read_text(encoding='utf-8'))
    builder.close()
    return builder.root


# ---------------------------------------------------------------- mode and checks

def issue_mode(issue, fast_flag):
    """fast, regular, or None when no harness state exists for the issue."""
    if fast_flag:
        return 'fast'
    state_root = Path(os.environ.get('ODOO_AGENT_STATE') or Path.home() / '.odoo-agent')
    state = state_root / f'issue-{issue}.env'
    if not state.is_file():
        return None
    for line in state.read_text().splitlines():
        if line.startswith('MODE='):
            return line[5:].strip().strip('\'"') or 'regular'
    return 'regular'


def check(issue, html_path, fast_flag):
    source = Path(html_path).read_text(encoding='utf-8')
    root = parse(html_path)
    errors, warnings = [], []
    body = (root.find_all('body') or [root])[0]
    visible = body.plain()

    left = sorted(set(re.findall(r'\{\{[^}]*\}\}', re.sub(r'<!--.*?-->', '', source, flags=re.S))))
    if left:
        errors.append('unfilled placeholders: ' + ', '.join(left[:8]) + (' …' if len(left) > 8 else ''))
    titles = root.find_all('title')
    headings = body.find_all('h1')
    if len(headings) != 1:
        errors.append(f'expected one <h1>, found {len(headings)}')
    elif not headings[0].plain().endswith('Guide'):
        errors.append('the <h1> must be "<Feature> Guide"')
    elif not titles or titles[0].plain() != headings[0].plain():
        errors.append('<title> must match the <h1>')
    if not body.find_all(cls='eyebrow'):
        errors.append('missing the eyebrow line (module · version)')
    if not body.find_all('footer'):
        errors.append('missing the footer')

    mode = issue_mode(issue, fast_flag)
    banner = body.find_all(cls='untested')
    if mode == 'fast' and not banner:
        errors.append('fast-mode issue: keep the "Not tested yet" notice (class="untested")')
    if mode == 'regular' and banner:
        errors.append('this issue ran in a database: remove the "Not tested yet" notice')

    terms = sorted(set(CODE_TERM.findall(visible)))
    if terms:
        errors.append('code terms in the text, use what the screen says instead: ' + ', '.join(terms[:8]))
    jargon = sorted(set(match.lower() for match in JARGON.findall(visible)))
    if jargon:
        warnings.append('developer words to rephrase, unless the screen uses them: ' + ', '.join(jargon))
    return errors, warnings, mode


def report(errors, warnings):
    for warning in warnings:
        print('warning: ' + warning, file=sys.stderr)
    if errors:
        die('guide not ready:\n  ' + '\n  '.join(errors))


# ---------------------------------------------------------------- Markdown

ESCAPE = re.compile(r'([\\`*_\[\]<>~|])')


def escape(text, table=False):
    text = ESCAPE.sub(r'\\\1', text)
    return text if table else text.replace('\\|', '|')


def wrap(inner, mark):
    stripped = inner.strip()
    if not stripped:
        return inner
    lead = inner[:len(inner) - len(inner.lstrip())]
    trail = inner[len(inner.rstrip()):]
    return f'{lead}{mark}{stripped}{mark}{trail}'


def inline(node, table=False, bold=False):
    out = []
    for child in node.children:
        if not isinstance(child, Node):
            out.append(escape(re.sub(r'\s+', ' ', child), table))
            continue
        tag = child.tag
        strong = tag in ('b', 'strong') or child.has('ui') or child.has('path')
        if tag == 'br':
            out.append('<br>')
        elif strong:
            text = inline(child, table, True)
            out.append(text if bold else wrap(text, '**'))
        elif tag in ('i', 'em') or child.has('msg'):
            out.append(wrap(inline(child, table, bold), '*'))
        elif tag == 'a' and child.attrs.get('href'):
            out.append(f'[{inline(child, table, bold).strip()}]({child.attrs["href"]})')
        elif tag == 'code':
            out.append('`' + child.plain() + '`')
        else:
            out.append(inline(child, table, bold))
    return re.sub(r' {2,}', ' ', ''.join(out))


def para(node, table=False):
    text = inline(node, table).strip()
    # Text that would start a heading, list or quote stays text.
    text = re.sub(r'^([#+-])(?=\s)', r'\\\1', text)
    return re.sub(r'^(\d+)([.)])(?=\s)', r'\1\\\2', text)


def quote_block(lines):
    return '\n'.join(('> ' + line).rstrip() for line in lines)


def indent(text, prefix):
    return '\n'.join((prefix + line) if line else '' for line in text.split('\n'))


def table_md(node):
    head = [para(cell, True) for cell in node.find_all('th')]
    rows = []
    for row in node.find_all('tr'):
        cells = [para(cell, True) for cell in row.elements() if cell.tag == 'td']
        if cells:
            rows.append(cells)
    width = max([len(head)] + [len(row) for row in rows])
    head = head or [''] * width
    lines = ['| ' + ' | '.join(head) + ' |', '|' + ' --- |' * width]
    lines += ['| ' + ' | '.join(row + [''] * (width - len(row))) + ' |' for row in rows]
    return '\n'.join(lines)


def who_md(node):
    columns = [child for child in node.elements() if child.tag == 'div']
    head, cells = [], []
    for column in columns:
        title = next((child for child in column.elements() if child.tag in ('b', 'strong', 'h3')), None)
        head.append(para(title, True) if title else '')
        rest = Node('div')
        rest.children = [child for child in column.children if child is not title]
        cells.append(para(rest, True))
    return '\n'.join(['| ' + ' | '.join(head) + ' |', '|' + ' --- |' * len(columns),
                      '| ' + ' | '.join(cells) + ' |'])


def steps_md(node):
    items = []
    for number, item in enumerate((child for child in node.elements() if child.tag == 'li'), 1):
        body = blocks(item)
        label = f'{number}. '
        items.append(label + indent(body, ' ' * len(label)).lstrip())
    return '\n\n'.join(items)


def plain_list_md(node):
    items = []
    for item in (child for child in node.elements() if child.tag == 'li'):
        items.append('- ' + indent(blocks(item), '  ').lstrip())
    return '\n'.join(items)


def example_md(node):
    lines = []
    for child in node.elements():
        if child.tag in ('h3', 'h4'):
            lines.append('**' + child.plain() + '**')
        elif child.has('row'):
            lines.append('')
            lines += ['- ' + para(span) for span in child.elements()]
        else:
            lines += ['', para(child)]
    return quote_block(lines)


def blocks(node):
    """Markdown for a container's children, separated by blank lines."""
    out, loose = [], []

    def flush():
        text = inline_of(loose)
        if text:
            out.append(text)
        loose.clear()

    for child in node.children:
        if isinstance(child, Node) and (child.tag in BLOCK or child.tag == 'li'):
            flush()
            text = block(child)
            if text:
                out.append(text)
        else:
            loose.append(child)
    flush()
    return '\n\n'.join(out)


def inline_of(children):
    holder = Node('span')
    holder.children = children
    return para(holder)


def block(node):
    tag = node.tag
    if tag == 'h1':
        return '# ' + para(node)
    if tag == 'h2':
        return '## ' + para(node)
    if tag in ('h3', 'h4'):
        return '### ' + para(node)
    if node.has('eyebrow'):
        return '<sub>' + para(node) + '</sub>'
    if node.has('untested'):
        return quote_block(['[!CAUTION]', para(node)])
    if node.has('tip'):
        return quote_block(['[!WARNING]' if node.has('warn') else '[!TIP]', para(node)])
    if node.has('who'):
        return who_md(node)
    if node.has('example'):
        return example_md(node)
    if tag == 'ol':
        return steps_md(node)
    if tag == 'ul':
        return plain_list_md(node)
    if tag == 'table':
        return table_md(node)
    if tag == 'footer':
        return '---\n\n<sub>' + para(node) + '</sub>'
    if tag == 'p':
        return para(node)
    return blocks(node)


def to_markdown(root):
    main = (root.find_all('main') or root.find_all('body') or [root])[0]
    text = blocks(main)
    return re.sub(r'\n{3,}', '\n\n', text).strip() + '\n'


# ---------------------------------------------------------------- Git and GitHub

def git(cwd, *args):
    result = subprocess.run(['git', '-C', str(cwd), *args], capture_output=True, text=True)
    if result.returncode:
        die(f'git {" ".join(args)} failed: {result.stderr.strip()}')
    return result.stdout.strip()


def remote_repo(root):
    remote = os.environ.get('ODOO_GIT_REMOTE') or 'origin'
    url = git(root, 'remote', 'get-url', remote)
    match = re.match(r'^(?:git@([^:]+):|ssh://git@([^/]+)/|https?://(?:[^@/]+@)?([^/]+)/)(.+?)(?:\.git)?/?$', url)
    if not match:
        die(f'cannot read the GitHub repository from remote {remote}: {url}')
    host = next(group for group in match.groups()[:3] if group)
    return host, match.group(4)


def pdf_link(pdf, repo_override, dry_run):
    pdf = Path(pdf).resolve()
    root = Path(git(pdf.parent, 'rev-parse', '--show-toplevel')).resolve()
    relative = pdf.relative_to(root).as_posix()
    host, repo = remote_repo(root)
    repo = repo_override or repo
    if dry_run:
        sha = 'COMMIT'
    else:
        if git(root, 'status', '--porcelain', '--', relative):
            die(f'{relative} has uncommitted changes; commit the rendered PDF first')
        sha = git(root, 'log', '-1', '--format=%H', '--', relative)
        if not sha:
            die(f'{relative} is not committed')
        if not git(root, 'branch', '-r', '--contains', sha):
            die(f'commit {sha[:12]} is not pushed; push the branch before posting the guide')
    return f'https://{host}/{repo}/blob/{sha}/{quote(relative)}', relative


def page_count(pdf):
    data = Path(pdf).read_bytes()
    return len(re.findall(rb'/Type\s*/Page(?![a-zA-Z])', data))


def gh(*args, payload=None):
    result = subprocess.run(['gh', *args], input=payload, capture_output=True, text=True)
    if result.returncode:
        die(f'gh {" ".join(args[:3])} failed: {result.stderr.strip()}')
    return result.stdout


# ---------------------------------------------------------------- commands

def cmd_new(args):
    out = Path(args.guide)
    if out.exists():
        die(f'{out} already exists; edit it instead')
    text = TEMPLATE.read_text(encoding='utf-8')
    if issue_mode(args.issue, args.fast) == 'fast':
        text = re.sub(r'[ \t]*<!-- untested:(?:start|end)[^>]*-->\n', '', text)
    else:
        text = UNTESTED_BLOCK.sub('', text)
    text = text.replace('{{issue}}', f'issue {args.issue}')
    text = text.replace('{{month}}', datetime.date.today().strftime('%B %Y'))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding='utf-8')
    print(f'Started {out}. Fill it in, then: render {args.issue} {out} <module>/doc/guides/issue-{args.issue}-guide.pdf')


def cmd_check(args):
    errors, warnings, mode = check(args.issue, args.guide, args.fast)
    report(errors, warnings)
    print(f'Guide checked ({mode or "no harness state"} mode).')


def cmd_render(args):
    errors, warnings, _ = check(args.issue, args.guide, args.fast)
    report(errors, warnings)
    result = subprocess.run(['node', str(RENDERER), args.guide, args.pdf], capture_output=True, text=True)
    sys.stderr.write(result.stderr)
    if result.returncode:
        raise SystemExit(result.returncode)
    info = json.loads(result.stdout.strip().splitlines()[-1])
    print(f'PDF {info["pdf"]}: {info["pages"]} A4 page(s), {info["bytes"] // 1024} KB. '
          'Look at every page before committing it.')


def cmd_comment(args):
    if args.url:
        url, relative = args.url, Path(args.pdf).name
    else:
        url, relative = pdf_link(args.pdf, args.repo, args.dry_run)
    pages = page_count(args.pdf)
    size = f'A4, {pages} page{"s" if pages != 1 else ""}' if pages else 'A4'
    name = Path(relative).name
    header = (f'{MARKER.format(args.issue)}\n'
              f'**User guide (PDF):** [{name}]({url}) · {size} · for printing or emailing to users. '
              'The same guide follows as text.')
    body = header + '\n\n' + to_markdown(parse(args.guide))
    if len(body) > COMMENT_LIMIT:
        die(f'comment is {len(body)} characters; GitHub allows {COMMENT_LIMIT}. Shorten the guide.')
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(body, encoding='utf-8')
    if args.dry_run:
        print('warning: dry run, the PDF link has no commit yet', file=sys.stderr)
    print(f'Comment {out} ({len(body)} characters), PDF link {url}')


def cmd_post(args):
    body = Path(args.comment).read_text(encoding='utf-8')
    marker = MARKER_RE.search(body.split('\n', 1)[0])
    if not marker:
        die('the comment does not start with the guide marker; build it with the comment command')
    if '/blob/COMMIT/' in body:
        die('this is a dry-run comment; build it again after the PDF is committed and pushed')
    repo = args.repo or gh('repo', 'view', '--json', 'nameWithOwner', '-q', '.nameWithOwner').strip()
    number = args.pr or args.issue
    target = json.loads(gh('api', f'repos/{repo}/issues/{number}'))
    is_pr = 'pull_request' in target
    if args.pr and not is_pr:
        die(f'#{number} is an issue, not a pull request')
    if args.issue and is_pr:
        die(f'#{number} is a pull request; use --pr')
    existing = gh('api', '--paginate', f'repos/{repo}/issues/{number}/comments',
                  '--jq', f'.[] | select(.body | startswith("{marker.group(0)}")) | .id').split()
    payload = json.dumps({'body': body})
    if existing:
        result = gh('api', '-X', 'PATCH', f'repos/{repo}/issues/comments/{existing[-1]}', '--input', '-',
                    payload=payload)
        action = 'Updated'
    else:
        result = gh('api', '-X', 'POST', f'repos/{repo}/issues/{number}/comments', '--input', '-',
                    payload=payload)
        action = 'Posted'
    kind = 'PR' if is_pr else 'issue'
    print(f'{action} the guide on {kind} #{number} ({target.get("title", "")}): {json.loads(result)["html_url"]}')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    issue = argparse.ArgumentParser(add_help=False)
    issue.add_argument('issue', type=int)
    issue.add_argument('guide')
    fast = argparse.ArgumentParser(add_help=False)
    fast.add_argument('--fast', action='store_true', help='the issue is in fast mode (also read from harness state)')

    sub.add_parser('new', parents=[issue, fast]).set_defaults(run=cmd_new)
    sub.add_parser('check', parents=[issue, fast]).set_defaults(run=cmd_check)
    render = sub.add_parser('render', parents=[issue, fast])
    render.add_argument('pdf')
    render.set_defaults(run=cmd_render)
    comment = sub.add_parser('comment', parents=[issue])
    comment.add_argument('pdf')
    comment.add_argument('out')
    links = comment.add_mutually_exclusive_group()
    links.add_argument('--dry-run', action='store_true', help='skip the commit and push checks')
    links.add_argument('--url', help='link the PDF here instead of the commit permalink')
    comment.add_argument('--repo', help='OWNER/NAME, when it differs from the remote')
    comment.set_defaults(run=cmd_comment)
    post = sub.add_parser('post')
    post.add_argument('comment')
    target = post.add_mutually_exclusive_group(required=True)
    target.add_argument('--pr', type=int)
    target.add_argument('--issue', type=int)
    post.add_argument('--repo', help='OWNER/NAME, default: the current repository')
    post.set_defaults(run=cmd_post)

    args = parser.parse_args()
    args.run(args)


if __name__ == '__main__':
    main()
