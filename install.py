"""Install a small launcher for this checkout. No network or admin access."""
import argparse
import curses
from pathlib import Path
import os
import shlex
import sys
import tempfile

MARKER = '# Loop Tutor launcher (managed by install.py)'


def install(prefix):
    app = Path(__file__).resolve().with_name('loop.py')
    if not app.is_file() or sys.version_info < (3, 9):
        raise SystemExit('Keep install.py beside loop.py and use Python 3.9 or newer.')
    folder = prefix.expanduser().resolve() / 'bin'
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / 'loop-tutor'
    if target.is_symlink() or (target.exists() and
            (not target.is_file() or not target.read_bytes().startswith(('#!/bin/sh\n'+MARKER+'\n').encode()))):
        raise SystemExit(f'An unrelated file already exists at {target}. Choose another --prefix.')
    command = shlex.join([sys.executable, str(app)])
    with tempfile.NamedTemporaryFile('w', dir=folder, delete=False) as stream:
        stream.write(f'#!/bin/sh\n{MARKER}\nexec {command} "$@"\n')
    temp = Path(stream.name)
    try:
        temp.chmod(0o755)
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)
    print('Ready. Keep this project folder in place.')
    entry = 'loop-tutor' if str(folder) in os.get_exec_path() else shlex.quote(str(target))
    print(f'Run {entry} --offline')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prefix', type=Path, default=Path.home()/'.local')
    install(parser.parse_args().prefix)
