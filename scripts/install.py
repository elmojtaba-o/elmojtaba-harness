#!/usr/bin/env python3
"""Copy the harness into an existing Git repository without overwriting user files."""
import argparse
from pathlib import Path
import shutil
import subprocess

SOURCE = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', required=True, type=Path)
    parser.add_argument('--skip-test-scaffold', action='store_true',
                        help='Keep your existing package.json and Playwright config; install scripts/skills only')
    args = parser.parse_args()
    target = args.target.resolve()
    try:
        root = Path(subprocess.check_output(['git', '-C', str(target), 'rev-parse', '--show-toplevel'], text=True).strip()).resolve()
    except subprocess.CalledProcessError:
        raise SystemExit('Target must be an existing Git repository')
    if root != target:
        raise SystemExit('Use the target repository root, not a subdirectory')
    files = list((SOURCE / 'scripts').glob('odoo-agent-*'))
    files += [path for path in (SOURCE / 'skills').rglob('*')
              if path.is_file() and not path.name.startswith('.')]
    files += [SOURCE / 'HARNESS.md', SOURCE / 'LICENSE', SOURCE / 'THIRD_PARTY.md']
    if not args.skip_test_scaffold:
        files += [SOURCE / 'package.json', SOURCE / 'package-lock.json', SOURCE / 'playwright.config.ts',
                  SOURCE / 'tests' / 'harness-login.spec.ts']
    def destination_for(file):
        relative = file.relative_to(SOURCE)
        notices = {'LICENSE': 'HARNESS-LICENSE', 'THIRD_PARTY.md': 'HARNESS-DEPENDENCIES.md'}
        return target / notices.get(str(relative), relative)
    conflicts = []
    for file in files:
        destination = destination_for(file)
        parents = [parent for parent in destination.parents if parent != target and target in parent.parents]
        if any(parent.exists() and not parent.is_dir() for parent in parents):
            conflicts.append(str(destination.relative_to(target)) + ' (parent is not a directory)')
        elif destination.is_symlink() or any(parent.is_symlink() for parent in parents):
            conflicts.append(str(destination.relative_to(target)) + ' (symlink)')
        elif destination.exists() and (not destination.is_file() or destination.read_bytes() != file.read_bytes()):
            conflicts.append(str(destination.relative_to(target)))
    if conflicts:
        raise SystemExit('No files copied. Merge these existing files manually, or use --skip-test-scaffold for test setup conflicts:\n' + '\n'.join(conflicts))
    for file in files:
        destination = destination_for(file)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file, destination)
    print(f'Installed {len(files)} files into {target}. No Git commit or configuration change was made.')
    print('Read HARNESS.md, configure your local runtime, then commit the installed files on the intended base branch.')


if __name__ == '__main__':
    main()
