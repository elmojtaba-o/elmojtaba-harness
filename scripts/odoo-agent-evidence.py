#!/usr/bin/env python3
"""Bind an evidence video to a clean Git commit, and verify it before sharing."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def git(*args):
    return subprocess.check_output(['git', *args], text=True).strip()


def clean_head():
    if git('status', '--porcelain', '--untracked-files=all'):
        raise SystemExit('Evidence requires a clean checkout. Commit the implementation and spec first.')
    return git('rev-parse', 'HEAD')


def digest(path):
    result = hashlib.sha256()
    with open(path, 'rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(chunk)
    return result.hexdigest()


def main():
    mode, *args = sys.argv[1:]
    if mode == 'snapshot':
        Path(args[0]).write_text(clean_head())
    elif mode == 'concat':
        # FFmpeg concat escaping, including apostrophes in user directory names.
        videos = sorted(Path(args[0]).rglob('*.webm'))
        with open(args[1], 'w') as stream:
            for video in videos:
                value = str(video.resolve())
                if '\n' in value or '\r' in value:
                    raise SystemExit('Video path cannot contain a newline')
                stream.write("file '" + value.replace("'", "'\\''") + "'\n")
    elif mode == 'finalize':
        snapshot, video, metadata, issue, db, spec = args
        head = clean_head()
        if head != Path(snapshot).read_text():
            raise SystemExit('HEAD changed during recording; rerun the evidence step')
        data = dict(commit=head, issue=int(issue), database=db, spec=spec,
                    odoo_version=os.environ.get("ODOO_VERSION"),
                    odoo_runtime_version=os.environ.get("ODOO_RUNTIME_VERSION"),
                    recorded_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    video_sha256=digest(video))
        Path(metadata).write_text(json.dumps(data, indent=2) + '\n')
    elif mode == 'verify':
        video, metadata = args
        data = json.loads(Path(metadata).read_text())
        if data['commit'] != clean_head() or data['video_sha256'] != digest(video):
            raise SystemExit('Evidence is stale or modified; record again before sharing')
        print('Evidence verified for commit ' + data['commit'])
    else:
        raise SystemExit('Unknown evidence operation')


if __name__ == '__main__':
    main()
