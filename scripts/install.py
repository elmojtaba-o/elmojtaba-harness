#!/usr/bin/env python3
"""Install the general harness into a Git repository without replacing files."""
import argparse
from pathlib import Path
import shutil
import subprocess

SOURCE = Path(__file__).resolve().parents[1]


def install(target):
    target = target.expanduser().resolve()
    root = Path(subprocess.check_output(['git', '-C', str(target), 'rev-parse', '--show-toplevel'], text=True).strip()).resolve()
    if root != target:
        raise ValueError('Choose the Git repository root.')
    files = {SOURCE / 'scripts/harness.py': target / 'scripts/harness.py',
             SOURCE / 'HARNESS.md': target / 'HARNESS.md',
             SOURCE / 'LICENSE': target / 'HARNESS-LICENSE',
             SOURCE / 'THIRD_PARTY.md': target / 'HARNESS-DEPENDENCIES.md',
             SOURCE / 'templates/harness.json': target / 'harness.json'}
    for source in (SOURCE / 'skills').rglob('*.md'):
        files[source] = target / '.agents/skills' / source.relative_to(SOURCE / 'skills')
    for source in (SOURCE / 'templates/product').glob('*.md'):
        files[source] = target / 'docs/product' / source.name
    conflicts = []
    for source, destination in files.items():
        parents = [p for p in destination.parents if p != target and target in p.parents]
        if destination.is_symlink() or any(p.is_symlink() for p in parents):
            conflicts.append(str(destination.relative_to(target)) + ' (symlink)')
        elif any(p.exists() and not p.is_dir() for p in parents):
            conflicts.append(str(destination.relative_to(target)) + ' (parent is not a directory)')
        elif destination.exists() and (not destination.is_file() or destination.read_bytes() != source.read_bytes()):
            conflicts.append(str(destination.relative_to(target)))
    if conflicts:
        raise ValueError('No files copied. Resolve conflicting paths manually:\n' + '\n'.join(conflicts))
    for source, destination in files.items():
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    print(f'Installed {len(files)} files. Read HARNESS.md and complete docs/product/brief.md.')
    print('No stack, packages, services, global configuration, commit or publication created.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', required=True, type=Path)
    args = parser.parse_args()
    try:
        install(args.target)
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
