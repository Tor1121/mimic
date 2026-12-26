"""List every edit on the lines that changed, as results.tsv has them."""
import argparse
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import mutate

BASE = "979dd1c1e25d47f4ab773df44b66ebef22424628"
TARGET = "49fe66de15e1633b7c4ee00e29d21606865d1d35"
ORDER = ("store", "crc", "core", "mrx", "sm")


def edits():
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=mutate.ROOT, text=True)

    if git("diff", TARGET, "--", "src", "verif/mutation/mutate.py"):
        raise SystemExit("Use the pinned source and mutation harness")
    total = 0
    groups = {}
    for name in mutate.CORE + mutate.SHELL:
        diff = git("diff", "--no-color", "-U0", BASE, TARGET, "--", "src/" + name)
        changed = set()
        for start, count in re.findall(r"^@@ -[0-9,]+ \+(\d+)(?:,(\d+))? @@", diff, re.M):
            changed.update(range(int(start), int(start) + int(count or 1)))
        candidates = mutate.candidates(name)
        total += len(candidates)
        selected = [edit for *_, edit in candidates if int(edit.split(":")[1]) in changed]
        if selected:
            groups[name[6:-2]] = selected
    assert set(groups) == set(ORDER)
    print(total, "edits,", sum(map(len, groups.values())), "selected,",
          {k: len(groups[k]) for k in ORDER}, file=sys.stderr)
    return groups


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--places", choices=ORDER)
    args = parser.parse_args()
    groups = edits()
    if args.places:
        print(";".join(groups[args.places]))
    else:
        for block in ORDER:
            print(*groups[block], sep="\n")
