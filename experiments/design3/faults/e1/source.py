#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The E1-only delta. Read the two frozen Git objects and the original compiler inputs."""
from collections import Counter
from contextlib import contextmanager
import importlib.util
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(BASE))
from inventory import GENERATOR, REPO, SPEC, Edit, git, require, sha  # noqa: E402

C2, E1 = "5aa1621c16e379abdc66c1c9c7df9bf86a45f6b4", "7239f6f45000627f9e97f9d0e987a4254d120329"
TREE = "7b1f0c7a9351f63507c05f35999b32d04a915a90"
FILES = ("mimic_core.v", "mimic_regs.vh", "mimic_sm.v")
TOTALS = {"mimic_core.v": (5, 6), "mimic_regs.vh": (3, 1), "mimic_sm.v": (58, 113)}
FLAGS = ("--diff-algorithm=myers", "--indent-heuristic", "--no-color", "--no-ext-diff",
         "--no-textconv", "--no-renames", "--inter-hunk-context=0")


def additions(name):
    """Compare hunk spans with a second walk of inserted lines including context."""
    def patch(lines):
        return git("diff", *FLAGS, "-U" + str(lines), C2, E1, "--", name)
    expected = set()
    for start, size in re.findall(r"^@@ .*?\+(\d+)(?:,(\d+))? @@", patch(0), re.M):
        expected.update(range(int(start), int(start) + int(size or "1")))
    actual, number = set(), None
    for line in patch(3).splitlines():
        if line.startswith("@@"):
            number = int(re.search(r"\+(\d+)", line)[1])
        elif number is not None and line.startswith((" ", "+")):
            if line.startswith("+"):
                actual.add(number)
            number += 1
    require(expected == actual and expected, "line count mismatch in " + name)
    return expected


def inventory(gen):
    require(git("diff", *FLAGS, "--name-only", C2, E1).splitlines() == list(FILES),
            "different E1 files")
    lines = {f: sorted(additions(f)) for f in FILES}
    edits = [Edit(0, gen.NONE, sha((gen.SRC/gen.NONE[0]).read_bytes()))]
    for name in FILES:
        body = (gen.SRC/name).read_text()
        for token in gen.all_candidates([name]):
            _, pos, length, repl, label = token
            first = int(label.split(":")[1])
            last = body.count("\n", 0, pos + length) + 1
            if not any(first <= n <= last for n in lines[name]):
                continue
            require(body[pos:pos+length] != repl, "unchanged edit " + label)
            require(not gen.loop_edit(token), "review any newly changed loop header")
            changed = (body[:pos] + repl + body[pos+length:]).encode()
            edits.append(Edit(len(edits), token, sha(changed)))
    require(len({e.label for e in edits}) == len(edits), "duplicate site")
    counts = Counter(e.name for e in edits[1:])
    require({f: (len(lines[f]), counts[f]) for f in FILES} == TOTALS, "changed census")
    return edits, lines


@contextmanager
def snapshot():
    """Run stage.py for c2 and e1 once in the same clone to materialize their objects."""
    require(SPEC["variants"]["c2"]["src"] == C2 and SPEC["variants"]["e1"]["src"] == E1 and
            SPEC["variants"]["e1"]["tree"] == TREE, "changed staged identities")
    require(git("rev-parse", TREE + ":src").strip() == E1, "wrong E1 circuit tree")
    for base in (SPEC["parent"], SPEC["variants"]["c2"]["tree"]):
        require(not git("diff", "--name-only", base, TREE, "--", "verif/mutation"),
                "changed mutation generator")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        data = subprocess.check_output(["git", "archive", TREE, "src", GENERATOR, "sw/mimic"],
                                       cwd=REPO)
        subprocess.run(["tar", "-x", "-C", root], input=data, check=True)
        path = root/GENERATOR
        spec = importlib.util.spec_from_file_location("mutate", path)
        gen = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gen)
        edits, lines = inventory(gen)
        yield root, gen, edits, lines


if __name__ == "__main__":
    with snapshot() as (root, gen, edits, lines):
        print("C2", C2, "E1", E1)
        print("Lines", {name: len(numbers) for name, numbers in lines.items()})
        print("Edits", len(edits)-1, dict(Counter(e.name for e in edits[1:])))
        for edit in edits:
            with tempfile.TemporaryDirectory() as tmp:
                edit.plant(gen, tmp)
            print(edit.index, edit.label, edit.digest)
