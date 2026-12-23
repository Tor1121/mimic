# SPDX-License-Identifier: Apache-2.0
"""Rerun the follow-up and require the reviewed results for every open ID."""
import subprocess
import sys

from pins import LATCH, PROVE
from reset import RESET
from sites import HERE, cases, require


def run(script):
    result = subprocess.run([sys.executable, '-B', HERE / script], stdout=subprocess.PIPE,
                            text=True, check=True)
    print(result.stdout, end='', flush=True)
    return result.stdout.splitlines()


def verify():
    edits = cases()
    ledger = (HERE / 'results.tsv').read_text().splitlines()[1:]
    expected = {}
    for line in ledger:
        site, method, output, clean, planted = line.split('\t')
        i = int(site)
        require(i not in expected, site)
        expected[i] = (method, output, clean, planted)
    require(expected.keys() == edits.keys(), 'different IDs')
    observed = {}
    for line in run('pins.py'):
        site, storage, channel, clean, planted = line.split('\t')
        i = int(site)
        require(i not in observed and i not in PROVE and clean != planted, line)
        require(storage == ('latch' if i in LATCH else 'ff'), line)
        observed[i] = ('pins-' + storage, channel, clean, planted)
    require(set(observed) == edits.keys() - PROVE, 'pin test coverage')
    rx = run('receiver.py')
    require(rx[0] == '94 FAIL', 'receiver negative control')
    for line in rx[1:]:
        site, status = line.split()
        i = int(site)
        require(i not in observed and i in PROVE - RESET.keys() and status == 'PASS', line)
        observed[i] = ('receiver', 'induction', '-', '-')
    # reset.py fails unless every exact graph matches and both storage
    # implementations pass the base, step and negative control.
    graph = run('reset.py')
    require(graph.count('PASS startup, induction, and required invalid-data counterexample') == 2,
            'incomplete reset proof')
    for i, wires in RESET.items():
        require(i not in observed, i)
        observed[i] = ('both', 'induction' if wires else 'identical', '-', '-')
    require(observed == expected, 'changed observations or incomplete partition')
    print(f'{len(edits)-len(PROVE)} package detections, {len(PROVE)} machine proofs, 0 open')


if __name__ == '__main__':
    verify()
