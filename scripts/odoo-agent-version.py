#!/usr/bin/env python3
"""Probe the selected interpreter/odoo-bin pair without opening a database."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--python', required=True)
    parser.add_argument('--bin', required=True)
    parser.add_argument('--expected', required=True)
    args = parser.parse_args()
    interpreter = shutil.which(args.python)
    if not interpreter:
        raise SystemExit('Selected Odoo Python interpreter was not found')
    # Preserve virtualenv symlinks: resolving them could bypass the venv.
    interpreter = os.path.abspath(interpreter)
    binary = os.path.abspath(args.bin)
    if not Path(binary).is_file():
        raise SystemExit('Selected odoo-bin was not found')
    if any(c in interpreter + binary for c in '\t\r\n'):
        raise SystemExit('Runtime paths cannot contain tabs or newlines')
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
    def probe(flag):
        try:
            result = subprocess.run([interpreter, binary, flag], env=env, text=True,
                                    capture_output=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise SystemExit('Cannot inspect the selected Odoo runtime: ' + str(error))
        if result.returncode:
            raise SystemExit('Odoo runtime probe failed; check the selected Python dependencies.\n' + result.stderr[-1500:])
        return result.stdout
    version_output = probe('--version')
    match = re.search(r'^Odoo Server\s+(\d+\.\d+(?:[^\s]*)?)\s*$', version_output, re.M)
    if not match:
        raise SystemExit('Cannot identify a stable Odoo runtime from --version')
    actual = match.group(1)
    series = '.'.join(actual.split('.')[:2])
    if series != args.expected:
        raise SystemExit(f'Odoo version mismatch: selected {args.expected}, runtime reports {actual}. No instance created.')
    help_output = probe('--help')
    required = ['--http-port', '--http-interface', '--data-dir', '--addons-path']
    if any(flag not in help_output for flag in required):
        raise SystemExit('This runtime lacks CLI options required by the local harness')
    if '--gevent-port' in help_output:
        port_key = 'gevent_port'
    elif '--longpolling-port' in help_output:
        port_key = 'longpolling_port'
    else:
        raise SystemExit('Cannot identify the runtime event-port setting')
    print('\t'.join([actual, port_key, interpreter, binary]))


if __name__ == '__main__':
    main()
