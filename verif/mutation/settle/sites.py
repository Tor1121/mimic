# SPDX-License-Identifier: Apache-2.0
"""Bind the open ledger rows to the original generator and exact E1 bytes."""
from pathlib import Path
import hashlib
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import mutate

SRC = mutate.SRC
TREE = '945759f056e7526925df7302ee953326daeafea7'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def cases():
    require(subprocess.check_output(['git', 'rev-parse', 'HEAD:src'], cwd=mutate.ROOT,
                                    text=True).strip() == TREE, 'wrong src')
    subprocess.run(['git', 'diff', '--exit-code', 'HEAD', '--', 'src'], cwd=mutate.ROOT, check=True)
    lines = (HERE.parent / 'e1-results.tsv').read_text().splitlines()[1:]
    found = {}
    for row in lines:
        index, label, result, reason, digest = row.split('\t')
        if result == 'open':
            require(reason == 'no difference', row)
            found[label] = int(index), digest
    files = sorted({name.split(':')[0] for name in found})
    variants = {}
    for name, pos, length, replacement, label in mutate.all_candidates(files):
        if label not in found:
            continue
        i, digest = found[label]
        text = (SRC / name).read_text()
        other = text[:pos] + replacement + text[pos+length:]
        require(text != other and hashlib.sha256(other.encode()).hexdigest() == digest, label)
        require(i not in variants, label)
        variants[i] = name, other
    require(len(lines) == 417 and len(variants) == len(found) == 83, 'wrong ledger')
    return variants
