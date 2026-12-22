# SPDX-License-Identifier: Apache-2.0
"""Replay the *same* complete program, inputs and expected outputs on staged RTL."""
import argparse
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tempfile
import zlib

from decode_turn import check, read, socket_capture, HERE


def replay(root, name, cases, rebuild=True):
    """Always use an empty build directory unless testing a local build explicitly."""
    spec = json.loads((HERE.parent/"identity.json").read_bytes())
    if name == "a":
        expect = dict(tree=spec["parent"], src=spec["parent_src"])
    else:
        expect = spec if name == "b1" else spec["variants"][name]
    for key, args in [("tree", []), ("src", ["--prefix=src/"])]:
        value = subprocess.check_output(["git", "write-tree", *args], cwd=root, text=True)
        check(value.strip() == expect[key], f"Wrong {key} for {name}")
    subprocess.run(["git", "diff", "--exit-code", "--quiet"], cwd=root, check=True)
    chip = root/"verif/replay"
    result = dict(variant=name, tree=expect["tree"], src=expect["src"],
                  setup=cases[0]["setup_sha256"], replays={}, clocks=0)
    with tempfile.TemporaryDirectory() as folder:
        if rebuild:
            obj = Path(folder)/"obj"
            subprocess.run(["make", f"OBJ={obj}"], cwd=chip, check=True)
        else:
            obj = chip/"obj_dir"
        for case in cases:
            raw = zlib.decompress(b64decode(case["tape"], validate=True))
            proc = subprocess.run([obj/"Vreplay_top"], input=raw, capture_output=True)
            n = case["replay_clocks"]
            check(proc.returncode == 0 and proc.stdout == f"{n} clocks identical\n".encode(),
                  f"Simulation mismatch {case['name']} on {name}: "
                  f"{proc.stdout[:250]!r} {proc.stderr[:250]!r}")
            result["clocks"] += n
            result["replays"][case["name"]] = sha256(raw).hexdigest()
    if "kernel" in result["replays"]:
        result["socket_setup"] = cases[-1]["setup_sha256"]
        check(result["clocks"] == 86869, "Unexpected socket length")
    else:
        check(result["clocks"] == 74346, "Unexpected length")
    return result


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Keep Python assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=["a", "b1", "c2", "d2"])
    parser.add_argument("staged", type=Path)
    parser.add_argument("--reuse", action="store_true",
                        help="quick local check using an existing simulator")
    parser.add_argument("--socket", action="store_true", help="also replay the local UDP socket example")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    cases = read(HERE/"roundtrip.json")
    if args.socket:
        cases.append(socket_capture())
    data = replay(args.staged.resolve(), args.variant, cases, not args.reuse)
    if args.out:
        with args.out.open("x") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
    print(data["variant"], len(data["replays"]), data["clocks"], "clocks identical")
