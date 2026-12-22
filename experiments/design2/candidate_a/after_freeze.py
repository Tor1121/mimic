"""Run the new host checks from the later control on both measured circuits."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

if __package__:
    from . import proof_view, stage
else:
    import proof_view
    import stage

sys.path.insert(0, str(stage.HERE.parent))
from compare_replay import load, summary


TESTS = {"new": ["tests/test_additions.py", "tests/test_fits.py"],
         "docs": ["tests/test_docs.py"], "paired": ["verif/side_by_side"]}


def trees(root):
    source = proof_view.REVISION
    spec = stage.spec()
    stage.check(stage.git("rev-parse", source + ":src"), spec["control_src"])
    stage.check(stage.git("diff", "--name-only", spec["base"], source, "--",
                          "sw/mimic", "sw/examples", "sw/board", "verif/replay"), "")
    for label in ("control", "candidate"):
        dst = root / label
        stage.git("clone", "--shared", "--no-checkout", "--quiet", str(stage.ROOT), str(dst))
        stage.git("checkout", "--detach", "--quiet", source, cwd=dst)
        if label == "candidate":
            stage.git("apply", "--index", "--whitespace=error", "-", cwd=dst, data=stage.patch())
        stage.check(stage.git("write-tree", "--prefix=src/", cwd=dst),
                    spec["control_src" if label == "control" else "src"])
        stage.check(stage.git("diff", "--name-only", "--cached", "--diff-filter=MD", "--",
                              "sw/tests", "test", "verif/formal", cwd=dst), "")
        yield label, dst


def software(root, key, folder):
    log = folder / (key + ".tsv")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", REPLAY_LOG=str(log),
               PYTHONPATH=os.pathsep.join(str(root / k) for k in ["sw", "verif/replay"]))
    run = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-rs", "--tb=short",
                          "-p", "no:cacheprovider", "-p", "recorder", *TESTS[key]],
                         cwd=root if key == "paired" else root / "sw", env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if run.returncode:
        raise RuntimeError(run.stdout[-2000:])
    replay = summary(load(log))
    n = replay["cases"]
    result = f"replayed on the Verilog: {n} tests, {replay['chips']} chips, {replay['clocks']} clocks"
    if (run.stdout.splitlines().count(result) != 1 or
            not re.search(rf"^{n} passed in [^\n]+\s*\Z", run.stdout, re.M)):
        raise ValueError("Incomplete run or an exclusion in " + key)
    return replay


def main(work, exact=False):
    controls = json.loads((stage.HERE / "software.json").read_bytes())["simulators"]
    for name, env in (("runner", "REPLAY_SIM"), ("frozen", "FROZEN_SIM"), ("candidate", "CANDIDATE_SIM")):
        path = Path(os.environ[env]).resolve()
        os.environ[env] = str(path)
        if sha256(path.read_bytes()).hexdigest() != controls[name + "_sha256"]:
            if exact:
                raise ValueError("Different executable for " + name)
            print("Different executable for", name, file=sys.stderr)
    # With a different compiler the binaries can differ. Always challenge
    # the two circuits at the new address before counting any clock.
    subprocess.run([sys.executable, "-B", stage.HERE.parent / "combined/identify.py"],
                   check=True, stdout=sys.stderr)
    result = dict(revision=proof_view.REVISION, trees={})
    earlier = None
    for label, root in trees(work):
        result["trees"][label] = stage.git("write-tree", cwd=root).decode().strip()
        folder = work / ("logs-" + label)
        folder.mkdir()
        runs = {key: software(root, key, folder) for key in TESTS}
        if earlier is not None and runs != earlier:
            raise ValueError("Different cases or clock counts")
        earlier = runs
    return dict(result, tests=earlier)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exact", action="store_true", help="also require identical local binaries")
    args = parser.parse_args()
    with TemporaryDirectory() as place:
        print(json.dumps(main(Path(place), args.exact), indent=2, sort_keys=True))
