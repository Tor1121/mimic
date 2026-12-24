# SPDX-License-Identifier: Apache-2.0
"""Rebuild the census from the two named src/ trees and unchanged generator."""
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SPEC = json.loads((HERE.parent / "identity.json").read_bytes())
A, D2 = SPEC["parent_src"], SPEC["variants"]["d2"]["src"]
TREE = SPEC["variants"]["d2"]["tree"]
GENERATOR = "verif/mutation/mutate.py"
TOTALS = {"mimic_core.v": (50, 46), "mimic_regs.vh": (10, 4),
          "mimic_sm.v": (79, 147), "mimic_store.v": (18, 29)}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=REPO).decode()


def patch(name=None, context=0):
    opts = ["--diff-algorithm=myers", "--indent-heuristic", "--no-color",
            "--no-ext-diff", "--no-textconv", "--no-renames", "--inter-hunk-context=0"]
    if name is None:
        return git("diff", *opts, "--name-only", A, D2)
    return git("diff", *opts, f"-U{context}", A, D2, "--", name)


def changed_lines(name):
    # Count line intervals from zero-context headers. Independently walk
    # the actual insertions of a contextual patch, retaining whitespace.
    added = set()
    for first, size in re.findall(r"^@@ .*?\+(\d+)(?:,(\d+))? @@", patch(name), re.M):
        added.update(range(int(first), int(first) + int(size or "1")))
    check, n = set(), None
    for line in patch(name, 3).splitlines():
        if line.startswith("@@"):
            n = int(re.search(r"\+(\d+)", line)[1])
        elif n is not None and line.startswith((" ", "+")):
            if line.startswith("+"):
                check.add(n)
            n += 1
    require(added == check and len(added) == TOTALS[name][0], f"line census changed in {name}")
    return added


@dataclass(frozen=True)
class Edit:
    index: int
    token: tuple
    digest: str

    @property
    def label(self):
        return self.token[4]

    @property
    def name(self):
        return self.token[0]

    @property
    def line(self):
        return int(self.label.split(":")[1])

    def plant(self, generator, folder):
        src = generator.planted(self.token, folder)
        require(sha((src / self.name).read_bytes()) == self.digest, f"wrong edit {self.index}")
        return src


def census(generator):
    files = patch().splitlines()
    require(files == list(TOTALS), "unexpected RTL diff")
    clean = generator.NONE
    edits = [Edit(0, clean, sha((generator.SRC / clean[0]).read_bytes()))]
    for name in files:
        lines = changed_lines(name)
        text = (generator.SRC / name).read_text()
        for token in generator.all_candidates([name]):
            _, at, length, to, label = token
            first = int(label.split(":")[1])
            last = text.count("\n", 0, at + length) + 1
            if lines.isdisjoint(range(first, last + 1)):
                continue
            require(text[at:at + length] != to, f"inert replacement {label}")
            planted = (text[:at] + to + text[at + length:]).encode()
            edits.append(Edit(len(edits), token, sha(planted)))
    require(Counter(e.name for e in edits[1:]) == {k: v[1] for k, v in TOTALS.items()},
            "unexpected edit counts")
    require(len({e.label for e in edits}) == len(edits), "duplicate edit")
    return edits


@contextmanager
def snapshot():
    # Stage once with experiments/design3/stage.py --variant d2 in a fresh clone.
    require((A, D2) == ("9ee3be291a15e3c1265f8ba729b41dde86263eca",
                        "3e76f18373550e7f4598937064d26abf276e0f7a"), "wrong identities")
    require(git("rev-parse", TREE + ":src").strip() == D2, "wrong target source")
    require(not git("diff", "--name-only", SPEC["parent"], TREE, "--", "verif/mutation"),
            "the mutation generator changed")
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        data = subprocess.check_output(["git", "archive", TREE, "src", GENERATOR, "sw/mimic"],
                                       cwd=REPO)
        subprocess.run(["tar", "-x", "-C", root], input=data, check=True)
        spec = importlib.util.spec_from_file_location("mutate", root / GENERATOR)
        generator = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(generator)
        edits = census(generator)
        yield root, generator, edits


if __name__ == "__main__":
    with snapshot() as (root, generator, edits):
        print(A, "->", D2)
        print(len(edits) - 1, "edits", dict(Counter(e.name for e in edits[1:])))
        for edit in edits[1:]:
            with tempfile.TemporaryDirectory() as folder:
                edit.plant(generator, folder)
            print(edit.index, edit.label, edit.digest)
