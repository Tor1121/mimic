# SPDX-License-Identifier: Apache-2.0
"""Run the unchanged 48 MHz reply-window tests against one staged simulator."""
from argparse import ArgumentParser
from hashlib import sha1
import json
import os
from pathlib import Path
import subprocess

from receipt import HERE, counts, digest, git, spec

REFERENCE = "2a3971311c746654b84a7ee40ae9feb8de5b9982"
FILES = {"sw/tests/test_deadlines.py": "30b986e8962bfa73efb0ad34c15e018d601f4433",
         "docs/what-each-addition-buys.md": "ced251e21de2ce21ca161b9f93d002f16e536f6e"}
SIM = "verif/replay/obj_dir/Vreplay_top"


def verify(folder, variant, staged):
    chip = folder / "chip"
    ids = json.loads((HERE.parent/"identity.json").read_bytes())["variants"][variant]
    tree = ids["tree"]
    simulator = staged / SIM
    if git("rev-parse", tree+":src").decode().strip() != ids["src"]:
        raise ValueError("Wrong source")
    if spec(REFERENCE, *FILES) != FILES or spec(tree, *FILES):
        raise ValueError("Expect original extra test and document in an otherwise clean tree")
    if spec(REFERENCE, "verif/replay") != spec(tree, "verif/replay"):
        raise ValueError("Changed upstream recorder")
    if simulator.is_symlink() or not simulator.is_file():
        raise ValueError("Missing staged simulator")
    for path, sha in {**spec(tree, "src", "sw", "verif/replay"), **FILES}.items():
        src = chip/path
        data = src.read_bytes()
        if src.is_symlink() or sha1(f"blob {len(data)}\0".encode()+data).hexdigest() != sha:
            raise ValueError(f"Different file {path}")
        if path.startswith(("src/", "verif/replay/")):
            ref = staged/path
            if ref.is_symlink() or ref.read_bytes() != data:
                raise ValueError(f"Different simulator input {path}")
            if path.endswith((".v", ".vh", ".cpp", "Makefile")) and ref.stat().st_mtime_ns > simulator.stat().st_mtime_ns:
                raise ValueError(f"Stale simulator for {path}")
    return dict(source=ids["src"], tree=tree, variant=variant, simulator=digest(simulator),
                upstream=REFERENCE, files=FILES)


def check_cases(rows):
    modes = ("both", "no CRC", "no coder")
    usb = ("driver",) + modes
    frames = ("normal", "stuffed", "bad")
    phases = {
        "can_ack": (48, [f"[{c}-{m}]" for c in frames for m in modes]),
        "usb_ack": (32, [f"[{c}-{m}]" for c in frames for m in usb]),
        "usb_other_address": (1, [f"[{m}]" for m in usb]),
        "deadline_numbers": (0, [""]),
    }
    expected = set()
    summary = {}
    for name, (count, cases) in phases.items():
        total = 0
        for suffix in cases:
            key = f"tests/test_deadlines.py::test_{name}{suffix}"
            expected.add(key)
            models, clocks = rows.get(key, (-1, -1))
            if models != count or (clocks < count if count else clocks != 0):
                raise ValueError(f"Wrong phase coverage {key}")
            total += clocks
        summary[name] = dict(tests=len(cases), models=count*len(cases), clocks=total)
    if rows.keys() != expected:
        raise ValueError("Unexpected test case")
    return summary


def report(folder, variant, staged):
    start = json.loads((folder/"inputs.json").read_bytes())
    if verify(folder, variant, staged) != start:
        raise ValueError("Staged input changed during replay")
    summary = check_cases(counts(folder/"recorder.tsv", folder/"test.log"))
    return dict(**start, summary=summary, recorder=digest(folder/"recorder.tsv"))


def run(folder, variant, staged):
    folder.mkdir()
    chip = folder / "chip"
    chip.mkdir()
    tree = json.loads((HERE.parent/"identity.json").read_bytes())["variants"][variant]["tree"]
    for rev, paths in ((tree, ["sw", "src", "verif/replay"]), (REFERENCE, list(FILES))):
        archive = git("archive", rev, "--", *paths)
        subprocess.run(["tar", "-x", "-C", chip], input=archive, check=True)
    start = verify(folder, variant, staged)
    (folder/"inputs.json").write_text(json.dumps(start, indent=2)+"\n")
    env = dict(os.environ, REPLAY_SIM=str(staged/SIM), REPLAY_LOG=str(folder/"recorder.tsv"),
               PYTHONPATH=os.pathsep.join(str(chip/v) for v in ("verif/replay", "sw")) +
               (os.pathsep+os.environ["TEST_PATH"] if os.environ.get("TEST_PATH") else ""),
               PYTEST_ADDOPTS="-p no:cacheprovider", PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONOPTIMIZE", None)
    args = [env.get("TEST_PY", "python3"), "-B", "-m", "pytest", "-q", "--color=no",
            "-rs", "-p", "recorder", "tests/test_deadlines.py"]
    with (folder / "test.log").open("xb") as f:
        rc = subprocess.run(args, cwd=chip/"sw", env=env, stdout=f, stderr=subprocess.STDOUT)
    print((folder/"test.log").read_text()[-1400:])
    rc.check_returncode()


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("variant", choices=("e1", "c2"))
    p.add_argument("staged", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--check", action="store_true", help="reread a completed run")
    args = p.parse_args()
    files = args.out.resolve(), args.variant, args.staged.resolve()
    if not args.check:
        run(*files)
    result = json.dumps(report(*files), indent=2, sort_keys=True)+"\n"
    saved = args.out/"deadline.json"
    if args.check:
        if saved.read_text() != result:
            raise ValueError("Receipt changed")
    else:
        saved.write_text(result)
    print(result, end="")
