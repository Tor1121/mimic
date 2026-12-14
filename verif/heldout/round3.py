#!/usr/bin/env python3
"""The third held-out round: its pool (docs/held-out-3.md).

    python3 verif/heldout/round3.py                  the pool, one name a line
    python3 verif/heldout/round3.py task NAME        the text that starts NAME's task
    python3 verif/heldout/round3.py tasks            all 23 texts

This file is the rule of the third round. It was committed before any
task of the round was started.

The pool: the pool of the second round (round2.py beside this file), less
the eight the second round drew, less what has been worked on in this
repository since (touched3.tsv: one name).

No draw. The first two rounds drew eight names with a public random
number, because eight was what could be afforded and somebody had to
pick them without choosing. This round takes every name that is left.
Where nothing is picked, nothing has to be drawn.
"""
import importlib.util
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("heldout_round2", HERE / "round2.py")
second = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(second)

SECOND_ROUND = ("sda2506", "t55xx", "maple_bus", "ieee488", "flexray", "dcf77", "z80", "avr_pdi")
RUNS = HERE / "runs3"
SPECS = HERE / "specs3.tsv"


def worked_on_since():
    return {r[0]: r[1] for r in second.first.rows(HERE / "touched3.tsv")}


def pool():
    return sorted(set(second.pool()) - set(SECOND_ROUND) - set(worked_on_since()))


TASK = """Held-out round 3, protocol: {name}
Specification: {address}
({what})

First run this, so that you have the repository as it is now:

git fetch https://github.com/Tor1121/mimic.git '+refs/heads/main:refs/remotes/origin/main' && git checkout -B heldout3/{name} origin/main && git config user.name Codex && git config user.email 284363894+Tor1121@users.noreply.github.com

Then read verif/heldout/BRIEF3.md and do what it says for this protocol. That file is your whole brief: nothing else will be added and no question will be answered."""


def task(name):
    """What the owner pastes to start one task. The same for every
    protocol but for its name and its specification."""
    if name not in pool():
        raise ValueError(name + " is not in the pool")
    (address, what), = [r[1:] for r in second.first.rows(SPECS) if r[0] == name]
    return TASK.format(name=name, address=address, what=what)


def main(argv):
    if len(argv) == 1:
        print("\n".join(pool()))
        return 0
    if len(argv) == 3 and argv[1] == "task":
        print(task(argv[2]))
        return 0
    if len(argv) == 2 and argv[1] == "tasks":
        print(("\n\n" + "=" * 72 + "\n\n").join(task(n) for n in pool()))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
