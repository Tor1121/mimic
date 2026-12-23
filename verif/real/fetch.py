"""Fetch outside the tree. Check every object named in the selection."""
import csv
import hashlib
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SOURCE = '0ad13477abc959d37fc9a5acbd23901c371c9c76'
DECODER = '71f451443029322d57376214c330b518efd84f88'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows():
    with (HERE / 'plan.tsv').open() as f:
        yield from csv.DictReader(f, delimiter='\t')


def checkout(root, name, commit):
    path = root / name
    def git(*args):
        subprocess.run(['git', '-C', path, *args], check=True)
    if not path.exists():
        path.mkdir(parents=True)
        git('init', '-q')
        git('fetch', '--depth=1', 'https://github.com/sigrokproject/' + name, commit)
        git('checkout', '-q', '--detach', commit)
    if subprocess.check_output(['git','-C',path,'rev-parse','HEAD']).decode().strip() != commit:
        raise ValueError(path)
    git('diff', '--exit-code', 'HEAD')
    return path


if __name__ == '__main__':
    root = Path(sys.argv[1]).resolve()
    if root.is_relative_to(HERE.parents[1]):
        sys.exit('Choose a directory outside the checkout')
    checkout(root, 'libsigrokdecode', DECODER)
    dumps = checkout(root, 'sigrok-dumps', SOURCE)
    for row in rows():
        if digest(dumps / row['path']) != row['sha256']:
            raise ValueError(row['path'])
