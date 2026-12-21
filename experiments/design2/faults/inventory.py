"""The ordinary hardware mutation operator set, restricted to this diff."""
from collections import Counter
from contextlib import contextmanager
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
LAB = HERE.parent
REPO = LAB.parents[1]
CONTROL = "c4a2562677d45c77a56ef3bfb092e0e15b9f7ae0"
SPEC = json.loads((LAB / "combined/reader3.json").read_bytes())
TESTED = SPEC["tested_tree"]


def git(*args):
    return subprocess.check_output(["git", *args], cwd=REPO).decode()


def files():
    paths = git("diff", "--name-only", "--no-renames", CONTROL, TESTED, "--", "src").splitlines()
    return [Path(p).name for p in paths if p.endswith((".v", ".vh"))]


def diff(name, context=0):
    return git("diff", "--diff-algorithm=myers", "--no-color", "--no-ext-diff",
               "--no-textconv", "--no-renames", "-U" + str(context), CONTROL, TESTED,
               "--", "src/" + name)


def new_lines(name):
    added = set()
    for n, length in re.findall(r"^@@ .*?\+(\d+)(?:,(\d+))? @@", diff(name), re.M):
        added.update(range(int(n), int(n) + int(length or "1")))
    return added


@contextmanager
def candidate():
    # In a fresh clone the synthetic tree need not exist yet.
    if subprocess.call(["git", "cat-file", "-e", TESTED], cwd=REPO):
        sys.path.insert(0, str(LAB))
        try:
            import review
            review.build(SPEC)
        finally:
            sys.path.pop(0)
    if (git("cat-file", "-t", TESTED).strip() != "tree" or
            git("rev-parse", TESTED + ":src").strip() != SPEC["source"]):
        raise RuntimeError("Wrong candidate")
    if git("diff", "--name-only", CONTROL, TESTED, "--", "verif/mutation"):
        raise RuntimeError("Use exactly the original mutation suite")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        with subprocess.Popen(["git", "archive", TESTED], cwd=REPO, stdout=subprocess.PIPE) as proc:
            subprocess.run(["tar", "-x", "-C", root], stdin=proc.stdout, check=True)
            if proc.wait():
                raise RuntimeError("Could not export candidate")
        path = root / "verif/mutation/mutate.py"
        spec = importlib.util.spec_from_file_location("mutate", path)
        mutate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mutate)
        yield root, mutate


def changed(mutate):
    for name in files():
        source = (mutate.SRC / name).read_text()
        lines = new_lines(name)
        for m in mutate.all_candidates([name]):
            _, start, length, _, label = m
            first = int(label.split(":")[1])
            last = source.count("\n", 0, start + length) + 1
            if not lines.isdisjoint(range(first, last + 1)):
                yield m


def digest(mutate, fault):
    name = fault[0]
    with tempfile.TemporaryDirectory() as tmp:
        edited = mutate.planted(fault, tmp) / name
        return hashlib.sha256(edited.read_bytes()).hexdigest()


def old(root, mutate):
    listed = (root / "verif/mutation/unnoticed/results.md").read_text()
    lookup = {m[4]: m for m in mutate.all_candidates(mutate.CORE + mutate.SHELL)}
    cases = []
    originals = {}
    for line in listed.splitlines():
        if not line.startswith("| mimic") or " | a |" not in line:
            continue
        location, edit = re.match(r"\| (\S+) \| `([^`]+)`", line).groups()
        edit = edit.replace("→", "->").replace(r"\|", "|")
        tag = re.search(r"\| a \| \*\*([^*]+)\*\*", line)[1]
        name, number, _ = location.split(":")
        if name not in originals:
            originals[name] = git("show", f"{CONTROL}:src/{name}").splitlines()
        before = originals[name]
        now = (mutate.SRC / name).read_text().splitlines()
        value = before[int(number)-1]
        if value != now[int(number)-1]:
            # The global setup assignment moved by a line. Require its
            # complete original text to occur exactly once at the new site.
            if now.count(value) != 1:
                raise ValueError(f"Changed or ambiguous site: {location}")
            location = f"{name}:{now.index(value)+1}:{location.split(':')[2]}"
        m = lookup[location + " " + edit]
        cases.append((m, tag))
    if len(cases) != 72 or len(set(m[4] for m, _ in cases)) != 72:
        raise ValueError("Incomplete historical census")
    return cases


if __name__ == "__main__":
    with candidate() as (root, mutate):
        todo = list(changed(mutate))
        print("Control", CONTROL, "candidate src", SPEC["source"])
        print("New", len(todo), dict(Counter(m[0] for m in todo)))
        print("Earlier", dict(Counter(tag for _, tag in old(root, mutate))))
        for i, m in enumerate(todo):
            print(i + 1, m[4])
