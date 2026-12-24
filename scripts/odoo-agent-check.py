#!/usr/bin/env python3
"""Check an Odoo change without a database: what would merging it break?

  check --base origin/main            new problems on the current checkout
  twin  --base origin/UAT --other issue-7-slug --other-base origin/main
                                      is a ported change the same as the first one?
  scan  [REF] [MODULE ...]            every problem already there

`check` merges the checkout (uncommitted work included) into the base branch in a
temporary place and compares the result with that branch. Problems the branch
already has are counted, not reported. Nothing is written to the repository, the
checkout or a database. Fetch the base branch first.

Exit codes: 0 no new problem (twin: same change), 1 new problems (twin: the
changes differ), 2 the check could not run. 2 is never a pass.
"""
import argparse
import ast
import builtins
import collections
import csv
import functools
import json
import os
from pathlib import Path
import posixpath
import re
import shutil
import subprocess
import symtable
import sys
import tempfile
import traceback
import warnings
from xml.parsers import expat

BUILTINS = set(dir(builtins)) | {'__file__', '__name__', '__doc__', '__path__', '__package__', '__spec__', '__class__',
                                 '__module__', '__qualname__', '__builtins__', '__annotations__', '__classdict__', '__conditional_annotations__'}
MIGRATIONS = ('migrations', 'upgrades')
# Files that never change what an installed module does.
NOT_RUNTIME = re.compile(r'(^|/)(doc|docs|tests|static/description)/|\.(md|rst|txt|pot)$|(^|/)(LICENSE|COPYRIGHT|\.[^/]+)$')
# The folder names Odoo accepts for a migration: 2 or 3 numbers, with or without the server's version before them.
FOLDER = re.compile(r'((6\.1|[6-9]\.0|[1-9]\d+\.0|(7|8|9|10)\.saas~[1-9]\d*|saas~(1[1-9]|[2-9]\d+)\.[1-9])\.)?\d+\.\d+(\.\d+)?')
# What a class says about its table; changing it needs an upgrade.
TABLE = ('_name', '_inherit', '_inherits', '_auto', '_table', '_sql_constraints', '_parent_store', '_log_access', '_description')
# Fields so many models have that the name alone does not tell which model is meant.
COMMON = {'name', 'active', 'state', 'sequence', 'type', 'code', 'date', 'note', 'description', 'color', 'amount', 'reference',
          'company_id', 'currency_id', 'partner_id', 'user_id', 'employee_id', 'department_id', 'project_id', 'product_id',
          'quantity', 'line_ids', 'parent_id', 'value', 'email', 'phone'}
# Runs under Odoo's own interpreter: a newer Python accepts syntax Odoo cannot load.
COMPILE = '''
import json, sys, warnings
warnings.simplefilter("ignore")
bad = {}
for key, source in json.load(sys.stdin).items():
    try:
        compile(source, key, "exec", dont_inherit=True)
    except (SyntaxError, ValueError) as error:
        bad[key] = [getattr(error, "lineno", 0) or 0, getattr(error, "msg", None) or str(error)]
json.dump({"version": "%d.%d" % sys.version_info[:2], "bad": bad}, sys.stdout)
'''
# Accounting means creating, posting, reconciling or cancelling entries; a report only reads them.
ENTRIES = re.compile(r"""account\.(move|payment|bank\.statement|asset)\b|['"](debit|credit)['"]\s*:""")
WRITES = re.compile(r'\.create\(|Command\.create|\(0,\s*0,|\.button_(draft|cancel)\(|\.unlink\(')
POSTS = re.compile(r'\.(action_post|_post|reconcile|js_assign_outstanding_line|remove_move_reconcile|_reverse_moves|reverse_moves)\(')
ACCESS = re.compile(r'ir\.model\.access|ir\.rule|res\.groups')

Finding = collections.namedtuple('Finding', 'check where text fix')


def die(message):
    print('Could not check: ' + message, file=sys.stderr)
    raise SystemExit(2)


# ---- Git: read any tree, merge in a throwaway object store -----------------

class Git:
    def __init__(self, path):
        self.path = str(path)
        self.env = dict(os.environ)
        self.blobs, self.bad, self.cache = {}, {}, {}
        top = self.run('rev-parse', '--path-format=absolute', '--show-toplevel', '--git-path', 'objects', ok=(0, 128))
        if top.returncode:
            die(f'{path} is not a Git checkout')
        self.path, objects = top.stdout.decode().split('\n')[:2]
        self.temp = tempfile.TemporaryDirectory(prefix='odoo-agent-check-')
        store = Path(self.temp.name) / 'objects'
        store.mkdir()
        # New objects go to the temporary store; the repository's are read-only. Quoted, for a path with a colon.
        others = ['"' + objects.replace('\\', '\\\\').replace('"', '\\"') + '"', os.environ.get('GIT_ALTERNATE_OBJECT_DIRECTORIES', '')]
        self.env.update(GIT_OBJECT_DIRECTORY=str(store), GIT_OPTIONAL_LOCKS='0',
                        GIT_ALTERNATE_OBJECT_DIRECTORIES=os.pathsep.join(filter(None, others)),
                        GIT_AUTHOR_NAME='check', GIT_AUTHOR_EMAIL='check@example.invalid',
                        GIT_COMMITTER_NAME='check', GIT_COMMITTER_EMAIL='check@example.invalid')

    def run(self, *args, ok=(0,), data=None, **env):
        # No hook, monitor or shared index: each would write into the repository.
        quiet = ['-c', 'core.hooksPath=' + os.devnull, '-c', 'core.splitIndex=false', '-c', 'core.fsmonitor=false']
        result = subprocess.run(['git', '-C', self.path, *quiet, *args], capture_output=True, input=data,
                                env=dict(self.env, **env))
        if result.returncode not in ok:
            die(f"git {args[0]} failed: {result.stderr.decode('utf8', 'replace').strip()[-400:]}")
        return result

    def text(self, *args):
        return self.run(*args).stdout.decode('utf8', 'replace').strip()

    def commit(self, ref):
        result = self.run('rev-parse', '--verify', '--quiet', ref + '^{commit}', ok=(0, 1, 128))
        if result.returncode:
            die(f'{ref} is not a commit here; fetch it or check its name')
        return result.stdout.decode().strip()

    def snapshot(self):
        """The checkout as it is on disk, as a commit in the temporary store."""
        head = self.commit('HEAD')
        index = Path(self.temp.name) / 'index'
        real = Path(self.text('rev-parse', '--path-format=absolute', '--git-path', 'index'))
        if real.exists():
            shutil.copy2(real, index)  # with its time: Git uses it to notice an edit made within the same second
        self.run('add', '-A', GIT_INDEX_FILE=str(index))
        tree = self.run('write-tree', GIT_INDEX_FILE=str(index)).stdout.decode().strip()
        merging = self.run('rev-parse', '--verify', '--quiet', 'MERGE_HEAD', ok=(0, 1, 128)).stdout.decode().split()
        if tree == self.text('rev-parse', 'HEAD^{tree}') and not merging:
            return head, False
        heads = [word for parent in [head, *merging] for word in ('-p', parent)]
        return self.text('commit-tree', tree, *heads, '-m', 'checkout'), True

    def merge(self, target, change):
        """(tree, what is in conflict) of merging change into target."""
        result = self.run('merge-tree', '--write-tree', '--name-only', '--no-messages', target, change, ok=(0, 1))
        lines = result.stdout.decode('utf8', 'replace').splitlines()
        conflicts = sorted(set(filter(None, lines[1:])))
        if result.returncode and not conflicts:  # such as a folder renamed in two ways: Git names no file
            told = self.run('merge-tree', '--write-tree', '--name-only', target, change, ok=(0, 1)).stdout.decode('utf8', 'replace')
            conflicts = [line for line in told.splitlines()[1:] if line.startswith('CONFLICT')] or ['Git gives no file']
        return lines[0], conflicts

    def load(self, oids):
        need = sorted(set(oids) - self.blobs.keys())
        if not need:
            return
        raw = self.run('cat-file', '--batch', data='\n'.join(need).encode() + b'\n').stdout
        at = 0
        for oid in need:
            end = raw.index(b'\n', at)
            if raw[at:end].endswith(b' missing'):
                die(f'the file content {oid} is not in this clone; fetch it first')
            size = int(raw[at:end].split()[-1])
            data = raw[end + 1:end + 1 + size]
            try:
                self.blobs[oid] = data.decode('utf-8-sig')
            except UnicodeDecodeError as error:
                self.blobs[oid] = data.decode('utf8', 'backslashreplace')
                # Fine when the first lines name another encoding.
                if not re.search(rb'(coding[:=]\s*|encoding=)["\']?(?!utf-?8)[\w-]+', data[:200], re.I):
                    self.bad[oid] = data.count(b'\n', 0, error.start) + 1
            at = end + 2 + size

    def fact(self, kind, reader, oid):
        """reader(text), once per file content: two trees share most files."""
        if (kind, oid) not in self.cache:
            self.load([oid])
            self.cache[kind, oid] = reader(self.blobs[oid])
        return self.cache[kind, oid]


class Tree:
    """The addon modules of one Git tree."""

    def __init__(self, git, ref):
        self.git = git
        self.files, self.links = {}, set()
        for row in git.run('ls-tree', '-r', '-z', ref).stdout.decode('utf8', 'replace').split('\0'):
            if row:
                meta, path = row.split('\t', 1)
                mode, kind, oid = meta.split()
                if kind == 'blob' and mode != '120000':
                    self.files[path] = oid
                else:
                    self.links.add(path)
        if '__manifest__.py' in self.files:  # the repository is itself one module
            self.files, self.links = {'./' + path: oid for path, oid in self.files.items()}, {'./' + path for path in self.links}
        self.dirs = {}  # module name -> its folder
        for path in sorted(self.files, key=lambda path: (path.count('/'), path)):
            folder, name = posixpath.split(path)
            if name == '__manifest__.py' and folder:
                named = posixpath.basename(git.path if folder == '.' else folder)
                # Two folders may hold a module of the same name: the second goes by its folder.
                self.dirs[folder if named in self.dirs else named] = folder
        self.owner = {folder: name for name, folder in self.dirs.items()}
        self.paths = collections.defaultdict(list)
        for path in sorted(self.files):
            if self.module(path):
                self.paths[self.module(path)].append(path)

    def module(self, path):
        parts = path.split('/')
        for end in range(len(parts) - 1, 0, -1):
            if '/'.join(parts[:end]) in self.owner:
                return self.owner['/'.join(parts[:end])]
        return None

    def inside(self, path):
        """(module, path within it), or (None, path)."""
        module = self.module(path)
        return module, path[len(self.dirs[module]) + 1:] if module else path

    def has(self, path):
        """Whether the path exists, a link or something behind a link included."""
        return path in self.files or any(path == link or path.startswith(link + '/') for link in self.links)

    @functools.cached_property
    def series(self):
        """The Odoo series the manifests name, such as 17.0."""
        found = collections.Counter(match[1] for match in (re.match(r'(\d\d\.0)\.\d+\.\d', self.version(module)) for module in self.dirs) if match)
        return found.most_common(1)[0][0] if found else '17.0'

    def parts(self, version):
        """Comparable version. Odoo reads 1.16 and 17.0.1.16 as the same one."""
        version = str(version)
        numbers = [int(number) for number in re.findall(r'\d+', version[len(self.series) + 1:] if version.startswith(self.series + '.') else version)]
        while numbers and not numbers[-1]:
            numbers.pop()
        return tuple(numbers)

    @functools.cached_property
    def assets(self):
        """What each module's files are matched against: every asset path in any manifest, by module."""
        found = collections.defaultdict(list)
        for module in self.dirs:
            for name in asset_files(self.manifest(module) or {}):
                found[name.partition('/')[0]].append(name.partition('/')[2])
        return {module: re.compile('|'.join(f'(?:{glob_pattern(name)})' for name in names) + r'\Z') for module, names in found.items()}

    def load(self, *suffixes):
        self.git.load(oid for path, oid in self.files.items() if path.endswith(suffixes))

    def text(self, path):
        self.git.load([self.files[path]])
        return self.git.blobs[self.files[path]]

    def python(self, path):
        return self.git.fact('py', Python, self.files[path])

    def xml(self, path):
        return self.git.fact('xml', Xml, self.files[path])

    def manifest(self, module):
        return self.git.fact('manifest', read_manifest, self.files[self.dirs[module] + '/__manifest__.py'])

    def version(self, module):
        return str((self.manifest(module) or {}).get('version', '1.0'))

    def model_ids(self, module):
        """model_x external ids Odoo creates for the models a module declares or extends."""
        names = set()
        for path in self.paths[module]:
            if path.endswith('.py'):
                facts = self.python(path)
                # A file with a syntax error is reported itself, not the models it would have declared.
                names.update(re.findall(r'''^\s*_(?:name|inherit)\s*=\s*['"]([\w.]+)''', facts.text, re.M) if facts.error
                             else [model.name for model in facts.models] + [None] * facts.unclear)
        # None: a class names its model by a constant or a call, so the list is not complete.
        return {name and 'model_' + name.replace('.', '_') for name in names}


# ---- Facts read from one file ----------------------------------------------

def read_manifest(text):
    try:
        value = ast.literal_eval(text)  # exactly as Odoo reads it
        return value if isinstance(value, dict) else None
    except (SyntaxError, ValueError, TypeError, MemoryError, RecursionError):
        return None


def glob_pattern(name):
    """A manifest's asset path as a regular expression: * stays within one folder, ** does not."""
    result = ''
    for part in re.findall(r'\*\*/|\*\*|\*|\?|\[[^\]]+\]|[^*?\[]+|\[', name):
        result += {'**/': '(?:.*/)?', '**': '.*', '*': '[^/]*', '?': '[^/]'}.get(part) \
            or ('[' + part[1:-1].replace('!', '^', 1) + ']' if part[0] == '[' and part[-1] == ']' else re.escape(part))
    return result


def literal(node):
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return None


def call_name(node):
    if isinstance(node, ast.Call):
        return getattr(node.func, 'attr', getattr(node.func, 'id', ''))
    return ''


class Model:
    """A class that declares or extends an Odoo model."""

    def __init__(self, node):
        values = {}
        self.line, self.fields, self.table, self.node = node.lineno, {}, {}, node
        for item in node.body:
            for key in [target.id for target in getattr(item, 'targets', ()) if isinstance(target, ast.Name)]:
                if key.startswith('_'):
                    values[key] = literal(item.value)
                    self.table[key] = item.value
                elif isinstance(item.value, ast.Call) and ast.unparse(item.value.func).startswith('fields.'):
                    self.fields[key] = item.value
        inherit = values.get('_inherit') or []
        self.inherit = [inherit] if isinstance(inherit, str) else [name for name in inherit if isinstance(name, str)]
        name = values.get('_name')
        self.name = name if name and isinstance(name, str) else self.inherit[0] if self.inherit and '_name' not in values else None
        self.unclear = '_name' in values and not self.name
        self.new = bool(self.name) and self.name not in self.inherit
        bases = [getattr(base, 'attr', getattr(base, 'id', '')) for base in node.bases]
        self.kind = next((base for base in bases if base in ('Model', 'TransientModel', 'AbstractModel')), '')
        if values.get('_abstract'):
            self.kind = 'AbstractModel'

    def upgraded(self):
        """What of this class only an upgrade brings into the database: (model, what, how) for each."""
        found = [(key, ast.dump(value)) for key, value in self.table.items() if key in TABLE and key not in ('_name', '_inherit')]
        found += [('field ' + name, ast.dump(call)) for name, call in self.fields.items()]
        found += [('new', '')] * self.new + [('parent', name) for name in self.inherit if name != self.name]
        # The table or view is built by init and what it calls; a report's extension replaces one of the parts.
        methods = {item.name: item for item in self.node.body if isinstance(item, ast.FunctionDef)}
        parts = {'init', '_auto_init', '_select', '_from', '_join', '_where', '_group_by', '_with', '_query'}
        todo, seen = sorted(parts & methods.keys()), set()
        if '_table_query' in methods or not {'init', '_auto_init'} & methods.keys() and literal(self.table.get('_auto')) is not False \
                and self.new:
            todo = [name for name in todo if name in ('init', '_auto_init')]  # read when used, or an ordinary method
        while todo:
            name = todo.pop()
            if name in seen:
                continue
            seen.add(name)
            source = methods.get(name) or self.table.get(name)
            if source is not None:
                found.append((name, ast.dump(source)))
                todo += [item.attr for item in ast.walk(source) if isinstance(item, ast.Attribute)
                         and isinstance(item.value, ast.Name) and item.value.id in ('self', 'cls')]
        return {(self.name, *item) for item in found}

    def stored(self, field):
        call = self.fields[field]
        options = {word.arg: word.value for word in call.keywords}
        if self.kind != 'Model':
            return False
        if 'store' in options:
            return literal(options['store']) is not False
        return not {'compute', 'related'} & options.keys()

    def shape(self, field):
        """What decides the column: type, first argument and storage options."""
        call = self.fields[field]
        keep = ('comodel_name', 'compute', 'related', 'store', 'required', 'digits', 'size', 'ondelete',
                'company_dependent', 'selection', 'selection_add', 'relation')
        first = call.args[0] if call.args and call.func.attr in ('Many2one', 'One2many', 'Many2many', 'Selection') else None
        return (call.func.attr, first and ast.dump(first),
                tuple(sorted((word.arg, ast.dump(word.value)) for word in call.keywords if word.arg in keep)))


class Python:
    def __init__(self, text):
        self.undefined, self.twice, self.imports, self.models, self.refs = [], [], [], [], []
        self.text, self.odoo, self.command, self.error = text, False, False, None
        self.star, self.unclear, self.opens, self.top = False, False, set(), set()
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                tree = ast.parse(text)
                table = symtable.symtable(text, 'file', 'exec')
        except (SyntaxError, ValueError) as error:
            self.error = (getattr(error, 'lineno', 0) or 0, getattr(error, 'msg', None) or str(error))
            return
        # An import inside try may be missing on purpose.
        tried = {item for node in ast.walk(tree) if isinstance(node, ast.Try) for item in ast.walk(node)
                 if isinstance(item, ast.ImportFrom)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                self.imports += [(0, name.name, [], 0) for name in node.names]
                self.odoo |= any(name.name.split('.')[0] == 'odoo' for name in node.names)
            elif isinstance(node, ast.ImportFrom):
                names = [name.name for name in node.names]
                self.star |= '*' in names
                self.imports.append((node.level, node.module or '', names, 0 if node in tried else node.lineno))
                self.odoo |= not node.level and (node.module or '').split('.')[0] == 'odoo'
            elif isinstance(node, ast.ClassDef):
                self.read_class(node)
            elif isinstance(node, ast.Call):
                self.read_call(node)
            elif isinstance(node, ast.Compare) and isinstance(node.left, ast.Name) and node.left.id == '__name__':
                self.command = True
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and re.search(r'[\w-]\.\w{2,4}$', node.value):
                self.opens.add(posixpath.basename(node.value))
        self.top = {item.get_name() for item in table.get_symbols()
                    if item.is_assigned() or item.is_imported() or item.is_namespace()}
        if not self.star:
            self.read_names(table, tree)

    def read_class(self, node):
        seen = {}
        for item in node.body:
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                # A property setter or an overload repeats the name on purpose.
                if any(re.search(r'\.(setter|deleter|getter)$|overload$', ast.unparse(deco))
                       for deco in item.decorator_list):
                    continue
                name = item.name
            elif isinstance(item, ast.Assign) and isinstance(item.targets[0], ast.Name) \
                    and isinstance(item.value, ast.Call) and ast.unparse(item.value.func).startswith('fields.'):
                name = item.targets[0].id
            else:
                continue
            if name in seen and name != '_':
                self.twice.append((node.name, name, seen[name], item.lineno))
            seen[name] = item.lineno
        model = Model(node)
        self.unclear |= model.unclear
        if model.name:
            self.models.append(model)

    def read_call(self, node):
        name = call_name(node)
        first = literal(node.args[0]) if node.args else None
        if name in ('ref', '_for_xml_id') and isinstance(first, str) and len(node.args) == 1 and not node.keywords:
            self.refs.append((first, node.lineno))
        elif name == 'has_group' and isinstance(first, str):
            self.refs.append((first, node.lineno))
        for word in node.keywords:
            value = literal(word.value) if word.arg == 'groups' else None
            if isinstance(value, str):
                self.refs += [(group.strip().lstrip('!'), node.lineno) for group in value.split(',')]

    @functools.cached_property
    def functions(self):
        """Method -> (its code without comments, its source). Slow, so only read for changed files."""
        found = {}

        def visit(body, prefix):
            for node in body:
                if isinstance(node, ast.ClassDef):
                    visit(node.body, prefix + node.name + '.')
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    found[prefix + node.name] = (ast.dump(node), ast.get_source_segment(self.text, node) or '')
        if not self.error:
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                visit(ast.parse(self.text).body, '')
        return found

    def read_names(self, table, tree):
        top, used = set(self.top), []

        def visit(scope, name, start, known=frozenset()):
            for item in scope.get_symbols():
                if item.is_declared_global() and item.is_assigned():
                    top.add(item.get_name())
                if item.is_referenced() and (item.is_global() or scope is table) and item.get_name() not in known:
                    used.append((item.get_name(), name, start))
            for child in scope.get_children():
                if child.get_name() in ('__annotate__', '__annotate_func__'):
                    # Newer Pythons read annotations in a scope of their own, which sees the class around it.
                    visit(child, name, child.get_lineno(), {item.get_name() for item in scope.get_symbols() if item.is_assigned()})
                elif child.get_name() in ('lambda', 'listcomp', 'setcomp', 'dictcomp', 'genexpr'):
                    visit(child, name, child.get_lineno())  # reported under the method around it
                else:
                    visit(child, f'{name}.{child.get_name()}'.lstrip('.'), child.get_lineno())
        visit(table, '', 0)
        missing = sorted({use for use in used if use[0] not in top | BUILTINS})
        if missing:
            loads, ends = collections.defaultdict(list), {}
            for node in ast.walk(tree):
                if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                    loads[node.id].append(node.lineno)
                if hasattr(node, 'lineno'):
                    ends[node.lineno] = max(ends.get(node.lineno, 0), node.end_lineno)
            for name, scope, start in missing:
                lines = sorted(line for line in loads[name] if not start or start <= line <= ends.get(start, line))
                if lines:
                    self.undefined.append((name, scope, lines[0]))


class Xml:
    """External ids an XML data file defines and uses. Comments never count."""
    DEFINES = {'record', 'template', 'menuitem', 'act_window', 'report', 'asset'}

    def __init__(self, text):
        self.defined, self.refs, self.access, self.error, self.records = [], [], [], None, set()
        self.stack, self.record, self.arch = [], None, 0
        parser = expat.ParserCreate('utf-8')  # whatever the file declares
        parser.buffer_text = True
        parser.StartElementHandler = self.start
        parser.EndElementHandler = self.end
        parser.CharacterDataHandler = self.data
        self.parser = parser
        try:
            parser.Parse(text.encode('utf8'), True)
        except expat.ExpatError as error:
            self.error = (error.lineno, expat.errors.messages[error.code])
        del self.parser

    def use(self, name):
        if name:
            self.refs.append((name.strip().lstrip('!'), self.parser.CurrentLineNumber))

    def expressions(self, text):
        # %(id)d is an external id only where Odoo reads XML, not in the Python code of a server action.
        pattern = r'(?:(?<![\w.])|\benv\.)ref\(\s*[\'"]([\w.]+)[\'"]\s*\)|has_group\(\s*[\'"]([\w.]+)[\'"]'
        for name in re.findall(pattern + (r'|%\(([\w.]+)\)d' if self.arch else ''), text):
            self.use(next(filter(None, name)))

    def start(self, tag, attrs):
        opens = tag == 'template' or tag == 'field' and attrs.get('type') in ('xml', 'html')
        self.stack.append((tag, attrs.get('name'), opens))
        self.arch += opens
        if tag in self.DEFINES and attrs.get('id'):
            self.defined.append((attrs['id'], self.parser.CurrentLineNumber))
        if tag == 'record':
            self.record = attrs.get('model')
            self.records.add(self.record)
        if tag == 'field' and self.record == 'ir.model.access' and attrs.get('name') == 'model_id':
            named = re.search(r'''['"]model['"]\s*,\s*['"]=['"]\s*,\s*['"]([\w.]+)['"]''', attrs.get('search', ''))
            called = re.search(r'''ref\(\s*['"]([\w.]+)['"]''', attrs.get('eval', ''))
            self.access.append('model_' + named[1].replace('.', '_') if named else called[1] if called else attrs.get('ref', ''))
        for key, value in attrs.items():
            if '%(' in value and tag == 'menuitem':
                self.refs += [(name, self.parser.CurrentLineNumber) for name in re.findall(r'%\(([\w.]+)\)d', value)]
            elif '%(' in value:
                self.expressions(value)
            elif key == 'ref' and tag == 'field' or key in ('parent', 'action') and tag == 'menuitem' \
                    or key == 'inherit_id' and tag == 'template':
                self.use(value)
            elif key == 'groups':
                for name in value.split(','):
                    self.use(name)
            elif key == 't-call' and re.fullmatch(r'\w+\.\w+', value):
                self.use(value)
            else:
                self.expressions(value)

    def end(self, tag):
        self.arch -= self.stack.pop()[2]
        if tag == 'record':
            self.record = None

    def data(self, text):
        if self.stack and self.stack[-1][:2] == ('attribute', 'groups'):
            for name in text.split(','):
                self.use(name)
        else:
            self.expressions(text)


def read_csv(text):
    try:
        rows = list(csv.DictReader(text.splitlines()))
    except csv.Error:
        return []
    return [{key: value or '' for key, value in row.items() if key and not isinstance(value, list)} for row in rows]


# ---- Problems in one tree --------------------------------------------------

def data_files(tree, module):
    manifest = tree.manifest(module) or {}
    return [posixpath.normpath(str(name).lstrip('/')) for key in ('data', 'demo', 'init_xml', 'update_xml', 'demo_xml')
            for name in manifest.get(key) or []]


def asset_files(manifest):
    bundles = manifest.get('assets')
    for entries in bundles.values() if isinstance(bundles, dict) else ():
        for entry in entries if isinstance(entries, (list, tuple)) else ():
            for name in [entry] if isinstance(entry, str) else entry[1:] if isinstance(entry, (list, tuple)) else ():
                if isinstance(name, str) and '/' in name:
                    yield name.lstrip('/')


def loaded_python(tree, module, lost=None):
    """Files Python reaches from the module's own and tests' __init__. Collects imports of missing files in lost."""
    root = tree.dirs[module]
    todo, seen = [root + '/__init__.py', root + '/tests/__init__.py'], set()
    exists = lambda target: target + '.py' in tree.files or any(path.startswith(target + '/') for path in tree.paths[module])
    while todo:
        path = todo.pop()
        if path in seen or path not in tree.files:
            continue
        seen.add(path)
        for level, name, names, line in tree.python(path).imports:
            if level:
                base = path.split('/')[:-level]
            elif name.startswith('odoo.addons.' + module):
                base, name = root.split('/'), name[len('odoo.addons.' + module):].lstrip('.')
            else:
                continue
            base = '/'.join(base + [part for part in name.split('.') if part])
            for target in [base] + [base + '/' + item for item in names]:
                todo += [target + '.py', target + '/__init__.py']
            if lost is None or not level or not line or not base.startswith(root):
                continue
            here = tree.python(base + '/__init__.py') if base + '/__init__.py' in tree.files else None
            if name and not exists(base):
                lost.append((path, line, base[len(root) + 1:]))
            elif not name and here and not here.star:
                lost += [(path, line, (base + '/' + item)[len(root) + 1:]) for item in names
                         if item != '*' and item not in here.top - ({item} if path == base + '/__init__.py' else set())
                         and not exists(base + '/' + item)]
    return seen


def module_problems(tree, module, found):
    root, paths = tree.dirs[module], tree.paths[module]
    manifest = tree.manifest(module)
    if manifest is None:
        found['manifest', root] = Finding('manifest', root + '/__manifest__.py',
                                          'Odoo cannot read this manifest', 'make it one plain dictionary')
        return
    listed = data_files(tree, module)
    for name in listed:
        if not tree.has(f'{root}/{name}'):
            found['missing-file', root, name] = Finding(
                'missing-file', root + '/__manifest__.py', f'lists {name}, which does not exist',
                'add the file or remove the line; the module cannot install')
    for name in asset_files(manifest):
        owner, _, rest = name.partition('/')
        if owner in tree.dirs and not re.search(r'[*?\[]', rest) and not tree.has(f'{tree.dirs[owner]}/{rest}'):
            found['missing-file', root, name] = Finding(
                'missing-file', root + '/__manifest__.py', f'loads the asset {name}, which does not exist',
                'add the file or remove the line')
    mentions = None
    for path in paths:
        name = path[len(root) + 1:]
        if name.startswith('static/src/') and name.endswith(('.js', '.scss', '.css', '.xml')):
            if module in tree.assets and tree.assets[module].match(name):
                continue
        elif not name.endswith(('.xml', '.csv')) or name in listed or name.startswith(('static/', 'doc/', 'docs/', 'tests/')):
            continue
        # A file the code opens by name (a template, an import sample) is used.
        if mentions is None:
            mentions = {other: tree.git.fact('mentions', mentioned, tree.files[other]) if other.endswith(('.js', '.scss', '.xml'))
                        else tree.python(other).opens for other in paths
                        if other.endswith(('.py', '.js', '.scss', '.xml')) and not other.endswith('__manifest__.py')}
        if not any(posixpath.basename(name) in names for other, names in mentions.items() if other != path):
            found['not-in-manifest', path] = Finding(
                'not-in-manifest', path, 'is not listed in the manifest, so Odoo never loads it',
                f'list it in {root}/__manifest__.py or delete it')
    lost = []
    loaded = loaded_python(tree, module, lost)
    for path, line, target in lost:
        found['missing-file', path, target] = Finding(
            'missing-file', f'{path}:{line}', f'imports {target}, which does not exist',
            'add the file (is it ignored by Git?) or remove the import; the module cannot load')
    for path in paths:
        name = path[len(root) + 1:]
        if not path.endswith('.py') or path in loaded or name.split('/')[0] in MIGRATIONS or '__' in name:
            continue
        facts = tree.python(path)
        if facts.odoo and not facts.command:
            tests = '/tests/' in path
            found['not-imported', path] = Finding(
                'not-imported', path, 'is never imported, so ' + ('its tests never run' if tests else 'its code never loads'),
                f'import it in {posixpath.dirname(path)}/__init__.py')


def mentioned(text):
    """File names a script, style sheet or XML file names outside comments."""
    text = re.sub(r'<!--.*?-->|/\*.*?\*/', ' ', text, flags=re.S)
    return set(re.findall(r'[\w-][\w.-]*\.(?:xml|csv|js|scss|css)\b', text))


def file_problems(tree, path, found, syntax):
    oid = tree.files[path]
    if oid in tree.git.bad and path.endswith(('.py', '.xml', '.csv')):
        kind = 'syntax' if path.endswith('.py') else 'broken-xml' if path.endswith('.xml') else 'broken-csv'
        found[kind, path] = Finding(kind, f'{path}:{tree.git.bad[oid]}', 'is not UTF-8 text, so Odoo cannot read it', 'save it as UTF-8')
        return
    if path.endswith('.py'):
        error = syntax.get(oid)
        facts = tree.python(path)
        if facts.error and not error:
            die(f'{path} is newer Python than this one ({sys.version_info[0]}.{sys.version_info[1]}) can read: {facts.error[1]}. '
                'Run the check with the interpreter Odoo runs on')
        if error:
            line, message = error
            found['syntax', path] = Finding('syntax', f'{path}:{line}', f'Python cannot load it: {message}', 'fix the syntax')
            return
        if path.endswith('/__manifest__.py'):
            return
        for name, scope, line in facts.undefined:
            found['undefined-name', path, name, scope] = Finding(
                'undefined-name', f'{path}:{line}', f'{name} is used{" in " + scope if scope else ""} but defined nowhere',
                'define or import it; this fails as soon as the line runs')
        for number, (owner, name, first, second) in enumerate(facts.twice):
            again = sum(item[:2] == (owner, name) for item in facts.twice[:number])
            found['defined-twice', path, owner, name, again] = Finding(
                'defined-twice', f'{path}:{second}', f'{owner}.{name} is already defined at line {first}; the first one is ignored',
                'keep one of them')
    elif path.endswith(('.csv', '.js', '.scss', '.css', '.po')):
        marker = re.search(r'^(<<<<<<<|>>>>>>>) ', tree.text(path), re.M)
        if marker:
            line = tree.text(path).count('\n', 0, marker.start()) + 1
            found['conflict', path] = Finding('conflict', f'{path}:{line}', 'still has the markers of a merge conflict', 'resolve it')
    elif path.endswith('.xml') and tree.xml(path).error:
        line, message = tree.xml(path).error
        found['broken-xml', path] = Finding('broken-xml', f'{path}:{line}', message, 'fix the XML; the upgrade stops here')


def external_ids(tree):
    """(defined ids, uses) over every module: a removed id breaks other modules."""
    defined, uses = set(), []
    for module, paths in tree.paths.items():
        full = lambda name: name if '.' in name else f'{module}.{name}'
        for path in paths:
            name = path[len(tree.dirs[module]) + 1:]
            if name.startswith(('static/', 'doc/', 'docs/')):
                continue
            if path.endswith('.xml'):
                facts = tree.xml(path)
                defined.update(full(item) for item, _ in facts.defined)
                uses += [(full(item), path, line) for item, line in facts.refs]
            elif path.endswith('.csv'):
                for line, row in enumerate(tree.git.fact('csv', read_csv, tree.files[path]), 2):
                    for key, value in row.items():
                        if key == 'id' and value:
                            defined.add(full(value))
                        elif key.endswith((':id', '/id')):
                            uses += [(full(item.strip()), path, line) for item in value.split(',') if item.strip()]
            elif path.endswith('.py'):
                uses += [(item, path, line) for item, line in tree.python(path).refs if '.' in item]
    return defined, uses


def id_problems(tree, found, known):
    """Ids and modules that something, anywhere, needs and that are not there."""
    for module, root in tree.dirs.items():
        for name in (tree.manifest(module) or {}).get('depends') or ():
            if name in known and name not in tree.dirs:
                found['missing-module', root, name] = Finding(
                    'missing-module', root + '/__manifest__.py', f'depends on {name}, which is no longer in the repository',
                    'change the dependency too; the module cannot be installed or upgraded')
    defined, uses = external_ids(tree)
    models = {}
    for name, path, line in uses:
        module, _, item = name.partition('.')
        if module not in known or name in defined or not re.fullmatch(r'\w+', item):
            continue
        if item.startswith(('field_', 'selection__', 'constraint_', 'module_')):
            continue  # created by Odoo itself
        if item.startswith('model_'):
            if module in tree.dirs:
                names = models.setdefault(module, tree.model_ids(module))
                if item in names or None in names:
                    continue
            text, fix = (f'{name} does not exist: {module} neither declares nor extends that model',
                         "use the external id of the module that declares the model")
        else:
            text, fix = f'external id {name} is defined nowhere', 'correct the id or add the record'
        found['missing-id', path, name] = Finding('missing-id', f'{path}:{line}', text, fix)


def access_problems(tree, modules, found):
    granted = set()
    for module in tree.dirs:
        # Only a file the manifest lists grants anything.
        for path in [path for path in (f'{tree.dirs[module]}/{name}' for name in data_files(tree, module)) if path in tree.files]:
            if path.endswith('.csv'):
                for row in tree.git.fact('csv', read_csv, tree.files[path]):
                    granted.add((row.get('model_id:id') or row.get('model_id/id') or '').split('.')[-1])
            elif path.endswith('.xml'):
                granted.update(name.split('.')[-1] for name in tree.xml(path).access)
    for module in modules:
        # An unreadable manifest is reported itself, not everything that follows from it.
        for path in sorted(loaded_python(tree, module)) if tree.manifest(module) is not None else ():
            if '/tests/' in path:
                continue
            for model in tree.python(path).models:
                if model.new and model.kind in ('Model', 'TransientModel') \
                        and 'model_' + model.name.replace('.', '_') not in granted:
                    found['no-access-rule', path, model.name] = Finding(
                        'no-access-rule', f'{path}:{model.line}', f'model {model.name} has no access rule, so only the superuser can open it',
                        'add its line to security/ir.model.access.csv')


def problems(tree, modules, files, syntax, known):
    """Problems of a tree: per file for `files`, per module for `modules`, ids everywhere. known: every module name."""
    found = {}
    tree.load('.py', '.xml', '.csv')
    for path in files:
        if path in tree.files and tree.module(path):
            file_problems(tree, path, found, syntax)
    for module in modules:
        if module in tree.dirs:
            module_problems(tree, module, found)
    id_problems(tree, found, known)
    access_problems(tree, [module for module in modules if module in tree.dirs], found)
    return found


# ---- Problems of a change --------------------------------------------------

def differing(before, after):
    return sorted(path for path in before.files.keys() | after.files.keys()
                  if before.files.get(path) != after.files.get(path))


def needs_upgrade(target, after, module, name):
    """Whether Odoo must upgrade the module to take the change; plain code only needs a restart."""
    if not name.endswith('.py'):
        return not name.startswith('static/')
    paths = [(tree, f'{tree.dirs[module]}/{name}') for tree in (target, after)]
    if name == '__manifest__.py':
        # Odoo reads assets when it serves a page; the rest here is text for the Apps list.
        idle = ('version', 'assets', 'name', 'summary', 'description', 'author', 'maintainer', 'contributors', 'website',
                'support', 'license', 'images', 'live_test_url', 'price', 'currency')
        facts = [tree.manifest(module) or {} for tree in (target, after)]
        return any(facts[0].get(key) != facts[1].get(key) for key in facts[0].keys() | facts[1].keys() if key not in idle)
    shapes = [set().union(*(model.upgraded() for model in tree.python(path).models)) if path in tree.files else set()
              for tree, path in paths]
    # Nothing can be read from a file with a syntax error, which is reported itself.
    return shapes[0] != shapes[1] and not (paths[1][1] in after.files and after.python(paths[1][1]).error)


def version_problems(target, after, changed, found):
    """Compared with the branch as it is now: a version chosen earlier may be taken. Returns the milder cases."""
    runtime, scripts, looks = collections.defaultdict(set), collections.defaultdict(set), []
    for path in changed:
        module, name = (after if path in after.files else target).inside(path)
        if module not in target.dirs or module not in after.dirs or after.manifest(module) is None:
            continue
        oids = [tree.files.get(f'{tree.dirs[module]}/{name}') for tree in (target, after)]
        if oids[0] == oids[1]:
            continue  # the module moved to another folder with this file unchanged
        first, *rest = name.split('/')
        if first in MIGRATIONS:
            if oids[1] and name.endswith('.py') and rest[0] != 'tests' and rest[-1] != '__init__.py':
                scripts[module, first, rest[0] if len(rest) > 1 else ''].add(name)
        elif not NOT_RUNTIME.search(name):
            runtime[module].add(name)
    for module in sorted(runtime):
        old, new = target.version(module), after.version(module)
        if after.parts(new) > after.parts(old):
            continue
        root = after.dirs[module]
        needs = sorted((name for name in runtime[module] if needs_upgrade(target, after, module, name)),
                       key=lambda name: (name == '__manifest__.py', name))
        if needs:
            found['version', module] = Finding(
                'version', root + '/__manifest__.py', f'stays at {new}, and the branch is already at {old}: databases there will not '
                f'load {root}/{needs[0]}' + (f' and {len(needs) - 1} more' if len(needs) > 1 else ''), f'raise it above {old}')
        else:
            looks.append(Finding('version', root + '/__manifest__.py', f'stays at {new} while the code changes; it works after a restart, '
                                 f'but two different codes then carry version {new}', f'raise it above {old}'))
    for (module, first, folder), names in sorted(scripts.items()):
        old, new = target.version(module), after.version(module)
        rank, where = after.parts, posixpath.normpath(f'{after.dirs[module]}/{first}/{folder}')
        added = sorted(name for name in names if f'{target.dirs[module]}/{name}' not in target.files)

        def never(why, fix):
            found['migration', module, first, folder] = Finding('migration', where, 'never runs: ' + why, fix)
        if not added:
            if folder != '0.0.0':
                looks.append(Finding('migration', where, f'an old script is edited: databases already at {old} will not run it again',
                                     f'add a new script above {old} if they need the change'))
            continue
        scripted = [name for name in added if re.match(r'(pre|post|end)-', posixpath.basename(name))]
        silent = [name for name in scripted if 'migrate' not in after.python(f'{after.dirs[module]}/{name}').top]
        if not folder or not FOLDER.fullmatch(folder):
            never('Odoo only reads folders named after a version, such as 1.3.0', f'move it to {after.dirs[module]}/{first}/<version>/')
        elif folder.count('.') > 2 and not folder.startswith(after.series + '.'):
            never(f'the folder is for another Odoo than {after.series}', f'name it after a version above {old}')
        elif folder == '0.0.0':
            if rank(new) <= rank(old):
                never(f'the version stays at {new}', f'raise the manifest above {old}')
        elif rank(folder) > rank(new):
            never(f'the manifest is only at {new}', f'raise the manifest to {folder}')
        elif rank(folder) <= rank(old):
            never(f'the branch is already at {old}, and Odoo skips scripts at or below the installed version',
                  f'move it to a version above {old} and raise the manifest to it')
        elif not scripted and not any(re.match(r'(pre|post|end)-', posixpath.basename(path)) for path in after.paths[module]
                                      if path.startswith(where + '/')):
            never('a script must be named pre-, post- or end-something.py', f'rename {posixpath.basename(added[0])}')
        elif silent:
            never(f'{posixpath.basename(silent[0])} has no migrate(cr, version) function', 'add it')
    return looks


def dependents(tree, modules):
    """The modules and everything that depends on them, directly or not."""
    result, grew = set(modules), True
    while grew:
        more = {module for module in tree.dirs if set((tree.manifest(module) or {}).get('depends') or []) & result}
        grew = bool(more - result)
        result |= more
    return result


class Uses:
    """Where a Python file names fields, read once: attributes, dotted strings and calls on a model."""

    def __init__(self, text):
        self.attributes, self.strings, self.calls = (collections.defaultdict(set) for _ in range(3))
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                tree = ast.parse(text)
        except (SyntaxError, ValueError):
            return
        # Variables holding a model's records: Partner = self.env['res.partner'].sudo()
        self.holders = collections.defaultdict(set)
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        self.holders[target.id] |= self.models(node.value)
        self.visit(tree, None)

    def models(self, node):
        found = {item.slice.value for item in ast.walk(node) if isinstance(item, ast.Subscript)
                 and isinstance(item.slice, ast.Constant) and isinstance(item.slice.value, str) and '.' in item.slice.value}
        return found | set().union(*(self.holders.get(item.id, ()) for item in ast.walk(node) if isinstance(item, ast.Name)))

    def visit(self, node, model):
        if isinstance(node, ast.ClassDef):
            model = Model(node).name
        elif isinstance(node, ast.Attribute):
            owner = getattr(node.value, 'attr', getattr(node.value, 'id', ''))
            self.attributes[node.attr].add((node.end_lineno, owner, model))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and re.fullmatch(r'[\w.]+', node.value):
            for before, name in zip(['', *node.value.split('.')], node.value.split('.')):
                self.strings[name].add((node.lineno, before))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.args:
            for name in self.models(node.func.value):
                for argument in node.args:
                    for item in ast.walk(argument):
                        if isinstance(item, ast.Constant) and isinstance(item.value, str):
                            self.calls[name, item.value.split('.')[0]].add(item.lineno)
        for child in ast.iter_child_nodes(node):
            self.visit(child, model)

    def of(self, name, model, links):
        """Lines using a field: anywhere when links is None, else only where it is tied to the model."""
        if links is None:
            return sorted({use[0] for use in self.attributes.get(name, set()) | self.strings.get(name, set())})
        held = {holder for holder, models in getattr(self, 'holders', {}).items() if model in models}
        lines = {line for line, owner, own in self.attributes.get(name, ())
                 if owner in links or owner in held or owner == 'self' and own == model}
        lines |= {line for line, owner in self.strings.get(name, ()) if owner in links}
        return sorted(lines | self.calls.get((model, name), set()))


def without_comments(text):
    return re.sub(r'<!--.*?-->', lambda match: re.sub(r'[^\n]', ' ', match[0]), text, flags=re.S)


def xml_uses(text, name, model, links):
    spans, pattern = [(0, text)], rf'(?<![\w-]){name}(?![\w-])'
    if links is not None:
        spans = [(match.start(), match[0]) for match in re.finditer(r'<record\b.*?</record>', text, re.S)
                 if re.search(rf'name="model">\s*{re.escape(model)}\s*<', match[0])]
        pattern = rf'name="{name}"'
        if links:
            spans += [(match.start(), match[0]) for match in re.finditer(rf'\b(?:{"|".join(sorted(links))})\.{name}\b', text)]
            pattern += rf'|\.{name}\b'
    return sorted({text.count('\n', 0, start + match.start()) + 1 for start, part in spans for match in re.finditer(pattern, part)})


def removed_names(before, after, changed):
    """Uses left behind of the models and fields this change removes. To be looked at, not proof."""
    def models(tree, paths):
        return [(model, path) for path in paths if path in tree.files and path.endswith('.py') and tree.module(path)
                and '/tests/' not in path for model in tree.python(path).models]
    fields = lambda items: {(model.name, name) for model, _ in items for name in model.fields}
    if any(after.python(path).error for path in changed if path in after.files and path.endswith('.py') and after.module(path)):
        return []  # what an unreadable file still declares is unknown
    old, new = models(before, changed), models(after, changed)
    declared = {model.name for model, _ in old if model.new}
    if not fields(old) - fields(new) and not declared - {model.name for model, _ in new}:
        return []
    everywhere = models(after, after.files)
    present = {model.name for model, _ in everywhere}
    parents = collections.defaultdict(set)
    for model, _ in everywhere:
        parents[model.name].update(model.inherit)

    def family(name, seen=()):
        return {name}.union(*(family(parent, (*seen, name)) for parent in parents[name] - {name, *seen}))
    now = fields(everywhere)
    counts = collections.Counter(name for _, name in now)
    after.load('.js')
    sources = {path: after.text(path) for path in after.files if after.module(path) and path.endswith(('.py', '.xml', '.js'))
               and not re.search(r'/(migrations|upgrades|doc|docs|static/lib)/|/__manifest__\.py$', path)}
    result = []

    def add(kind, label, hits, fix):
        if hits:
            more = f' and {len(hits) - 5} more' if len(hits) > 5 else ''
            result.append(Finding(kind, hits[0], f'{label} is removed but still used at {", ".join(hits[:5])}{more}', fix))

    for name in sorted(declared - {model.name for model, _ in everywhere if model.new}):
        pattern = re.compile(rf"""['"]{re.escape(name)}['"]|>{re.escape(name)}<""")
        add('removed-model', f'model {name}', [f"{path}:{text.count(chr(10), 0, match.start()) + 1}" for path, text in sorted(sources.items())
                                               for match in pattern.finditer(text)], 'remove these uses too')
    for model, name in sorted(fields(old)):
        kin = family(model)
        if any((relative, name) in now for relative in kin) or model in declared and model not in present:
            continue
        links = None
        if counts[name] or name in COMMON:
            # Other models have a field of that name: count only uses tied to this model.
            links = {key for item, _ in everywhere for key, call in item.fields.items()
                     if call.func.attr == 'Many2one' and call.args and literal(call.args[0]) == model}
        near = dependents(after, {before.module(path) for item, path in old if item.name == model and name in item.fields})
        hits = []
        for path, text in sorted(sources.items()):
            if name not in text or links is None and after.module(path) not in near:
                continue
            if path.endswith('.py'):
                lines = after.git.fact('uses', Uses, after.files[path]).of(name, model, links)
            elif path.endswith('.xml'):
                lines = xml_uses(after.git.fact('plain', without_comments, after.files[path]), name, model, links)
            else:
                lines = [] if links is not None else [text.count('\n', 0, match.start()) + 1
                                                      for match in re.finditer(rf"""['".]{name}\b""", text)]
            hits += [f'{path}:{line}' for line in lines]
        add('removed-field', f'{model}.{name}', hits, 'remove these uses too, unless Odoo itself defines the field')
    return result


def needs_database(before, after, changed):
    """Reasons to run this change in a cloned database, by the harness's mode rule."""
    reasons = collections.defaultdict(list)
    ids = [{'model_' + model.name.replace('.', '_') for path in changed if path in tree.files and path.endswith('.py')
            and tree.module(path) for model in tree.python(path).models if model.new} for tree in (before, after)]
    fresh = ids[1] - ids[0]
    for path in changed:
        module, name = (after if after.module(path) else before).inside(path)
        if not module or NOT_RUNTIME.search(name):
            continue
        old = before.text(path) if path in before.files and path.endswith(('.py', '.xml', '.csv')) else ''
        new = after.text(path) if path in after.files and path.endswith(('.py', '.xml', '.csv')) else ''
        if name.split('/')[0] in MIGRATIONS:
            reasons['migration'].append(path)
        elif path.endswith('.csv') and ACCESS.search(path):
            # A line for a model this change adds takes nothing from anyone and gives nothing that existed.
            rows = [{tuple(row.items()) for row in read_csv(text)} for text in (old, new)]
            if any(dict(row).get('model_id:id', '').split('.')[-1] not in fresh for row in rows[0] ^ rows[1]):
                reasons['access rights'].append(path)
        elif path.endswith('.xml') and '/static/' not in path:
            lines = collections.Counter(new.splitlines())
            lines.subtract(collections.Counter(old.splitlines()))
            touched = any(ACCESS.search(line) for line, count in lines.items() if count)
            if touched or name.startswith('security/'):
                reasons['access rights'].append(path)
        elif path.endswith('.py'):
            facts = [tree.python(path) if path in tree.files else Python('') for tree in (before, after)]
            if facts[1].error:
                continue
            columns = [{(model.name, field): model.shape(field) for model in fact.models for field in model.fields
                        if model.stored(field)} for fact in facts]
            for key in sorted(columns[0].keys() | columns[1].keys()):
                if columns[0].get(key) != columns[1].get(key):
                    reasons['stored fields'].append('.'.join(key))
            for key, (shape, source) in facts[1].functions.items():
                if facts[0].functions.get(key, ('', ''))[0] != shape \
                        and (POSTS.search(source) or ENTRIES.search(source) and WRITES.search(source)):
                    reasons['accounting'].append(f'{path} {key}')
    return reasons


# ---- Commands --------------------------------------------------------------

def odoo_python(git, chosen):
    """Odoo's interpreter: --python, ODOO_PYTHON, else the one saved for this issue."""
    if chosen or os.environ.get('ODOO_PYTHON'):
        return chosen or os.environ['ODOO_PYTHON'], True
    root = Path(os.environ.get('ODOO_AGENT_STATE') or Path.home() / '.odoo-agent')
    issue = re.match(r'issue-(\d+)-', git.text('branch', '--show-current'))
    state = root / f'issue-{issue[1]}.env' if issue else None
    if state and state.is_file():
        saved = re.search(r'^ODOO_PYTHON=(.+)$', state.read_text(), re.M)
        if saved and Path(saved[1].replace('\\', '')).is_file():
            return saved[1].replace('\\', ''), True
    return sys.executable, False


def compile_all(git, python, oids):
    git.load(oids)
    try:
        result = subprocess.run([python, '-I', '-c', COMPILE], capture_output=True, text=True, encoding='utf8',
                                input=json.dumps({oid: git.blobs[oid] for oid in oids}))
        answer = json.loads(result.stdout)
    except (OSError, ValueError) as error:
        die(f'{python} could not compile the files ({error}); set ODOO_PYTHON to Odoo\'s interpreter')
    return answer['bad'], answer['version']


def change(git, base, head):
    """Merge a change into its base: (target, before, after, changed, conflicts, label)."""
    target = git.commit(base)
    if head:
        commit, dirty = git.commit(head), False
    else:
        commit, dirty = git.snapshot()
    merge_base = git.run('merge-base', target, commit, ok=(0, 1)).stdout.decode().split()
    if not merge_base:
        die(f'the change and {base} share no history')
    merged, conflicts = git.merge(target, commit)
    target_tree = Tree(git, target)
    if conflicts:
        # No clean result to look at: check the branch against where it started.
        before, after = Tree(git, merge_base[0]), Tree(git, commit)
    else:
        before, after = target_tree, Tree(git, merged)
    changed = differing(before, after)
    if not changed:
        die(f'no difference from {base}; is that the right base branch?')
    if not before.dirs and not after.dirs:
        die('there is no Odoo module (a folder with __manifest__.py) in this repository')
    named = head or git.text('branch', '--show-current') or 'the checkout'
    label = f"{named} at {git.text('rev-parse', '--short', head or 'HEAD')}{' plus uncommitted work' if dirty else ''}"
    return target_tree, before, after, changed, conflicts, label


def show(title, findings):
    print(f'\n{title}')
    for item in sorted(findings, key=lambda item: (item.check, item.where)):
        print(f'  [{item.check}] {item.where}\n      {item.text}\n      Fix: {item.fix}')


def lost_modules(before, after, found):
    """Modules the change takes away: a folder left without its manifest is a problem, the rest to be looked at."""
    looks = []
    for module in sorted(before.dirs.keys() - after.dirs.keys()):
        folder = before.dirs[module]
        if any(path.startswith(folder + '/') and path.endswith('.py') for path in after.files):
            found['manifest', folder] = Finding('manifest', folder, 'still has code but no __manifest__.py, so Odoo no longer sees the module',
                                                'restore the manifest or delete the folder')
        else:
            looks.append(Finding('removed-module', folder, f'module {module} is no longer in the repository; databases keep it as installed',
                                 'uninstall it there first, and check that nothing else needs it'))
    return looks


def cmd_check(args):
    git = Git(args.repo)
    target, before, after, changed, conflicts, label = change(git, args.base, args.head)
    modules = sorted({tree.module(path) for tree in (before, after) for path in changed if path in tree.files} - {None})
    python, sure = odoo_python(git, args.python)
    sources = [tree.files[path] for tree in (before, after) for path in changed
               if path in tree.files and path.endswith('.py') and tree.module(path)]
    syntax, version = compile_all(git, python, sources)
    known = before.dirs.keys() | after.dirs.keys()
    # Without a changed module both sides have the same problems.
    old, new = ({}, {}) if not modules else (problems(tree, modules, changed, syntax, known) for tree in (before, after))
    looks = version_problems(target, after, changed, new) + removed_names(before, after, changed)
    looks += lost_modules(before, after, new)
    looks += [Finding('not-checked', path, 'uses "import *", so undefined names in it were not looked for', 'read it for them')
              for path in changed if path in after.files and path.endswith('.py') and after.module(path) and after.python(path).star]
    fresh = [finding for key, finding in new.items() if key not in old]
    if conflicts:
        fresh.append(Finding('conflict', conflicts[0], f"does not merge cleanly into {args.base}: {', '.join(conflicts)}",
                             f'merge {args.base} into the branch, resolve, and check again; until then only the branch itself was checked'))
    tip = git.text('log', '-1', '--format=%h of %cd', '--date=format:%Y-%m-%d %H:%M', args.base, '--')
    print(f'Checked {label}, merged into {args.base} ({tip}).')
    print(f"{len(changed)} changed files; modules: {', '.join(modules) or 'none'}; syntax read by Python {version}"
          + ('' if sure else ' (not known to be the one Odoo runs on: set ODOO_PYTHON)') + '.')
    outside = [path for path in changed if not before.module(path) and not after.module(path)]
    if outside:
        print(f"Not checked, because they belong to no module: {', '.join(outside[:4])}" + (f' and {len(outside) - 4} more' if len(outside) > 4 else ''))
    if fresh:
        show(f'New problems: {len(fresh)}', fresh)
    else:
        print('\nNo new problems.')
    if looks:
        show(f'Look at these: {len(looks)}', looks)
    reasons = needs_database(before, after, changed)
    if reasons:
        print('\nA regular run is the default for this change:')
        for reason, items in reasons.items():
            unique = list(dict.fromkeys(items))
            print(f"  {reason}: {', '.join(unique[:4])}" + (f' and {len(unique) - 4} more' if len(unique) > 4 else ''))
    kept = len(old.keys() & new.keys())
    if kept:
        print(f'\nAlready on {args.base}, not counted: {kept}. List them with: scan {args.base} [module]')
    print('\nThis is a static check. It does not show that the change works in Odoo.')
    return 1 if fresh else 0


def cmd_scan(args):
    git = Git(args.repo)
    tree = Tree(git, git.commit(args.ref))
    unknown = [module for module in args.modules if module not in tree.dirs]
    if unknown:
        die(f"no module {', '.join(unknown)} on {args.ref}")
    if not tree.dirs:
        die(f'no Odoo module on {args.ref}')
    modules = args.modules or sorted(tree.dirs)
    files = [path for module in modules for path in tree.paths[module]]
    python, _ = odoo_python(git, args.python)
    syntax, version = compile_all(git, python, [tree.files[path] for path in files if path.endswith('.py')])
    found = [item for item in problems(tree, modules, files, syntax, tree.dirs.keys()).values()
             if tree.module(item.where.split(':')[0]) in modules]
    show(f'{args.ref}: {len(found)} problems in {len(modules)} modules, Python {version}', found)
    return 0


def places(path, text):
    """line -> what it belongs to: the method in Python, the record in XML."""
    found = {}
    if path.endswith('.py'):
        def visit(body, prefix):
            for node in body:
                if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    found.update(dict.fromkeys(range(node.lineno, node.end_lineno + 1), prefix + node.name))
                    visit(node.body, prefix + node.name + '.')
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('ignore')
                visit(ast.parse(text).body, '')
        except (SyntaxError, ValueError):
            pass
    elif path.endswith('.xml'):
        last = ''
        for number, line in enumerate(text.split('\n'), 1):
            last = (re.findall(r'\bid="([^"]+)"', line) or [last])[-1]
            found[number] = last
    return found


def patch(git, before, after, path):
    """The added and removed lines of one file, each with the place it belongs to."""
    old, new = before.files.get(path), after.files.get(path)
    empty = git.run('hash-object', '-t', 'blob', '-w', '--stdin', data=b'').stdout.decode().strip()
    raw = git.run('diff', '--no-color', '--no-ext-diff', '--no-textconv', '-U0', old or empty, new or empty).stdout
    text = raw.decode('utf8', 'backslashreplace')
    if '\n@@' not in text:
        return [(f'binary {new}', '')] if old != new else []
    marks = {sign: places(path, tree.text(path)) if path in tree.files else {} for sign, tree in (('-', before), ('+', after))}
    result, at = [], {}
    for line in text.split('\n'):
        hunk = re.match(r'@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@', line)
        if hunk:
            at = {'-': int(hunk[1]), '+': int(hunk[2])}
        elif at and line[:1] in ('+', '-'):
            place, at[line[0]] = marks[line[0]].get(at[line[0]], ''), at[line[0]] + 1
            if line[1:].strip() and not (path.endswith('__manifest__.py')
                                         and re.fullmatch(r"""[+-]\s*['"]version['"]\s*:\s*['"][^'"]*['"]\s*,?\s*""", line)):
                result.append((line, place))
    return result


def branch_free(paths):
    """path -> the path without the version of a migration folder, which each branch sets for itself."""
    folders = collections.defaultdict(set)
    pattern = re.compile(rf"^(.*/(?:{'|'.join(MIGRATIONS)}))/([\d.]+)/(.+)$")
    found = {path: pattern.match(path) for path in paths}
    for match in filter(None, found.values()):
        folders[match[1]].add(match[2])
    order = {root: sorted(names, key=lambda name: [int(part) for part in re.findall(r'\d+', name)]) for root, names in folders.items()}
    return {path: f'{match[1]}/#{order[match[1]].index(match[2])}/{match[3]}' if match else path
            for path, match in found.items()}


def cmd_twin(args):
    git = Git(args.repo)
    sides = []
    for base, head in ((args.base, args.head), (args.other_base, args.other)):
        _, before, after, changed, conflicts, label = change(git, base, head)
        if conflicts:
            die(f"{label} does not merge cleanly into {base}: {', '.join(conflicts)}")
        paths = [path for path in changed if (after.module(path) or before.module(path)) and not NOT_RUNTIME.search(path)
                 and not re.match(r'(\./)?evidence/', path)]
        patches = {path: patch(git, before, after, path) for path in paths}
        names = branch_free(path for path in paths if patches[path])
        sides.append((label, base, before, after, {name: (path, patches[path]) for path, name in names.items()}))
    (label, base, before, after, ours), (other, other_base, other_before, other_after, theirs) = sides

    def same(name, trees):
        """Whether a file is the same on both sides; a manifest may differ in its version and texts."""
        paths = ours[name][0], theirs[name][0]
        if name.endswith('__manifest__.py'):
            facts = [read_manifest(tree.text(path)) if path in tree.files else None for tree, path in zip(trees, paths)]
            return None not in facts and all(facts[0].get(key) == facts[1].get(key) for key in facts[0].keys() | facts[1].keys()
                                             if key not in ('version', 'description', 'summary'))
        return trees[0].files.get(paths[0]) == trees[1].files.get(paths[1])
    if not ours and not theirs:
        die('neither side changes the code of a module')
    print(f'{label} into {base}\n{other} into {other_base}')
    print('Compared: module code. Left out: documents, tests, the version line and the version of a migration folder.')
    different = sorted(name for name in ours.keys() | theirs.keys()
                       if name not in ours or name not in theirs or ours[name][1] != theirs[name][1]
                       or same(name, (before, other_before)) and not same(name, (after, other_after)))
    if different:
        print(f'\nThe changes DIFFER in {len(different)} of {len(ours.keys() | theirs.keys())} files:')
        for name in different:
            path = (ours.get(name) or theirs[name])[0]
            if name not in theirs or name not in ours:
                print(f"  {path}: changed only for {base if name in ours else other_base}")
                continue
            here, there = collections.Counter(ours[name][1]), collections.Counter(theirs[name][1])
            only = [list((here - there).elements()), list((there - here).elements())]
            if not any(only):
                print(f'  {path}: the same lines in another order or place')
            for side, lines in zip((base, other_base), only):
                for line, place in lines[:args.lines]:
                    print(f'  {path}: only for {side}: {line}' + (f'   (in {place})' if place else ''))
                if len(lines) > args.lines:
                    print(f'  {path}: only for {side}: {len(lines) - args.lines} more lines')
        print('\nExplain each difference in the PR, or make the two sides equal.')
        return 1
    apart = [path for name, (path, _) in sorted(ours.items()) if not same(name, (after, other_after))]
    print(f'\nSame change: {len(ours)} files, {sum(len(lines) for _, lines in ours.values())} lines.')
    if apart:
        print('These files already differed between the two branches, so the same change may act differently there:')
        for path in apart:
            print('  ' + path)
    else:
        print('The changed files are identical on both branches.')
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--repo', default='.', help='the checkout to work in (default: here)')
    commands = parser.add_subparsers(required=True, metavar='{check,twin,scan}')
    check = commands.add_parser('check', help='new problems of a change')
    check.add_argument('--base', required=True, help='the branch it goes to, for example origin/main')
    check.add_argument('--head', help='a branch or commit (default: the checkout with its uncommitted work)')
    check.add_argument('--python', help='the interpreter Odoo runs on (default: ODOO_PYTHON or the saved issue state)')
    check.set_defaults(run=cmd_check)
    twin = commands.add_parser('twin', help='compare a ported change with the first one')
    twin.add_argument('--base', required=True)
    twin.add_argument('--head')
    twin.add_argument('--other', required=True, help='the branch or commit of the first change')
    twin.add_argument('--other-base', required=True, help='the branch the first change goes to')
    twin.add_argument('--lines', type=int, default=5, help='differing lines shown per file and side')
    twin.set_defaults(run=cmd_twin)
    scan = commands.add_parser('scan', help='every problem already on a branch')
    scan.add_argument('ref', nargs='?', default='HEAD')
    scan.add_argument('modules', nargs='*')
    scan.add_argument('--python')
    scan.set_defaults(run=cmd_scan)
    args = parser.parse_args()
    try:
        return args.run(args)
    except BrokenPipeError:
        raise
    except Exception as error:  # a fault here must not read as "new problems"
        where = traceback.extract_tb(error.__traceback__)[-1]
        die(f'{type(error).__name__} in the checker itself, {where.name} line {where.lineno}: {str(error)[:300]}')


if __name__ == '__main__':
    sys.exit(main())
