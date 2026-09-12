#!/usr/bin/env python3
"""Stack-neutral Git workspaces and commit-bound check evidence. Python 3.10+."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from datetime import datetime, timezone


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], text=True).strip()


def repo_root(path):
    return Path(git(path, 'rev-parse', '--show-toplevel')).resolve()


def clean(root):
    if git(root, 'status', '--porcelain', '--untracked-files=all'):
        raise ValueError('Commit or preserve pending changes before recording evidence.')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def evidence_path(root):
    common = Path(git(root, 'rev-parse', '--git-common-dir'))
    if not common.is_absolute():
        common = root / common
    key = hashlib.sha256(str(root).encode()).hexdigest()[:24]
    return common.resolve() / 'product-harness' / (key + '.json')


def config(root):
    path = root / 'harness.json'
    data = json.loads(path.read_text())
    if not isinstance(data, dict) or data.get('schema_version') != 1:
        raise ValueError('harness.json requires schema_version 1.')
    checks = data.get('checks')
    if not isinstance(checks, list) or not checks:
        raise ValueError('Define at least one real acceptance check in harness.json.')
    names = set()
    for check in checks:
        if not isinstance(check, dict):
            raise ValueError('Each check must be an object.')
        name = check.get('name')
        if not isinstance(name, str) or not name or name in names:
            raise ValueError('Checks require unique, nonempty names.')
        names.add(name)
        command = check.get('command')
        if not isinstance(command, list) or not command or any(not isinstance(s, str) or not s for s in command):
            raise ValueError('Each command must be a nonempty argument array.')
        timeout = check.get('timeout_seconds', 300)
        if type(timeout) is not int or not 1 <= timeout <= 86400:
            raise ValueError('timeout_seconds must be an integer from 1 to 86400.')
    return data


def start(root, name, path):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,62}', name):
        raise ValueError('Use a short task name containing lowercase letters, digits and hyphens.')
    clean(root)
    git(root, 'rev-parse', '--verify', 'HEAD')
    destination = path.expanduser().resolve()
    if destination.exists() or destination == root or root in destination.parents:
        raise ValueError('Choose a new worktree directory outside the current repository.')
    subprocess.run(['git', '-C', str(root), 'worktree', 'add', '-b', 'task/' + name,
                    str(destination), 'HEAD'], check=True)
    print(f'Created task/{name} at {destination}. Runtime setup remains project-specific.')


def check(root):
    report = evidence_path(root)
    # A failed/preflight attempt must never leave yesterday's success usable.
    report.unlink(missing_ok=True)
    clean(root)
    head = git(root, 'rev-parse', 'HEAD')
    data = config(root)
    config_hash = digest(root / 'harness.json')
    results = []
    for item in data['checks']:
        print('Running ' + item['name'], flush=True)
        result = subprocess.run(item['command'], cwd=root,
                                timeout=item.get('timeout_seconds', 300))
        results.append({'name': item['name'], 'exit_code': result.returncode})
        if result.returncode:
            raise ValueError('Check failed: ' + item['name'] + '. No success evidence saved.')
    clean(root)
    if git(root, 'rev-parse', 'HEAD') != head or digest(root / 'harness.json') != config_hash:
        raise ValueError('Code or check configuration changed while checks ran.')
    report.parent.mkdir(parents=True, exist_ok=True)
    payload = {'schema_version': 1, 'commit': head, 'config_sha256': config_hash,
               'workspace': str(root), 'created_at': datetime.now(timezone.utc).isoformat(),
               'checks': results}
    temporary = report.with_suffix('.tmp')
    temporary.write_text(json.dumps(payload, indent=2) + '\n')
    os.replace(temporary, report)
    print(f'Passed {len(results)} checks. Evidence saved locally in Git metadata.')


def verify(root):
    clean(root)
    data = config(root)
    report = json.loads(evidence_path(root).read_text())
    expected = [{'name': item['name'], 'exit_code': 0} for item in data['checks']]
    if (not isinstance(report, dict) or report.get('schema_version') != 1 or report.get('workspace') != str(root)
            or report.get('commit') != git(root, 'rev-parse', 'HEAD')
            or report.get('config_sha256') != digest(root / 'harness.json')
            or report.get('checks') != expected):
        raise ValueError('Evidence does not match this commit, workspace and check configuration.')
    print('Verified: configured checks passed for this clean commit. Review acceptance coverage separately.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest='action', required=True)
    task = commands.add_parser('start', help='Create a task branch and worktree from current HEAD')
    task.add_argument('name')
    task.add_argument('--path', type=Path, required=True)
    commands.add_parser('check', help='Run trusted project check commands and record passing evidence')
    commands.add_parser('verify', help='Check that evidence still matches the clean checkout')
    args = parser.parse_args()
    try:
        root = repo_root(args.repo)
        if args.action == 'start':
            start(root, args.name, args.path)
        elif args.action == 'check':
            check(root)
        else:
            verify(root)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        print(f'Harness: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
