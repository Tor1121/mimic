"""Every edit that the tool can make in the frozen chip, in seven batches.

Batch 0 is the edits on lines that changed after the last campaign. The others
are shuffled, so that each batch holds every part of the chip.

    python3 verif/mutation/final/batches.py          the counts
    python3 verif/mutation/final/batches.py 3        batch 3, as the workflow takes it
"""
from pathlib import Path
import random
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mutate  # noqa: E402

FROZEN = "cead8f6bb80344785020f25c9199155a7eeada99"
BEFORE = "49fe66de15e1633b7c4ee00e29d21606865d1d35"
BATCHES = 6


def git(*args):
    return subprocess.check_output(["git", *args], cwd=mutate.ROOT, text=True)


def batches():
    if git("diff", FROZEN, "--", "src", "verif/mutation/mutate.py"):
        raise SystemExit("the chip or the tool is not the frozen one")
    new, old = [], []
    for name in mutate.CORE + mutate.SHELL:
        changed = set()
        diff = git("diff", "--no-color", "-U0", BEFORE, FROZEN, "--", "src/" + name)
        for start, count in re.findall(r"^@@ -[0-9,]+ \+(\d+)(?:,(\d+))? @@", diff, re.M):
            changed.update(range(int(start), int(start) + int(count or 1)))
        for *_, edit in mutate.candidates(name):
            (new if int(edit.split(":")[1]) in changed else old).append(edit)
    random.Random(1).shuffle(old)
    return [new] + [old[i::BATCHES] for i in range(BATCHES)]


if __name__ == "__main__":
    groups = batches()
    edits = [e for g in groups for e in g]
    assert len(set(edits)) == len(edits)
    if len(sys.argv) > 1:
        assert not any(";" in e for e in edits)
        print(";".join(groups[int(sys.argv[1])]))
    else:
        print(len(edits), "edits in batches of", [len(g) for g in groups])
