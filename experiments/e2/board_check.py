# SPDX-License-Identifier: Apache-2.0
"""Match all board-side SPI transfers to the silent-job RTL traces."""
import json
import os
from pathlib import Path
from struct import iter_unpack
import subprocess
import sys

from check_forward import stimulus
from every_bit import SPAN, templates
from guarded import adjust, verify_change
from later import digest, need

HERE = Path(__file__).resolve().parent


def check(work, dest):
    dest.mkdir()
    reply = verify_change(work)
    chip = work / "board"
    spec = json.loads((HERE/"board.json").read_bytes())
    name, sha, tree = spec["layer"]
    need(reply["tree"] == spec["parent"] and digest(HERE/name) == sha, "Wrong layer")
    need(subprocess.check_output(["git", "write-tree"], cwd=chip, text=True).strip() == tree, "Board tree")
    subprocess.run(["git", "diff", "--quiet", tree], cwd=chip, check=True)
    pio = "sw/examples/e2_command.pio"
    need(digest(chip/pio) == digest(work/"reply"/pio), "Firmware changed")
    with (dest/"image.py").open("xb") as f:
        subprocess.run([sys.executable, "-B", "-m", "mimic.asm", "examples/e2_command.pio", "-f", "py"],
                       env=dict(os.environ, PYTHONPATH="."), cwd=chip/"sw", check=True, stdout=f)
    sim = work/"base/verif/replay/obj_dir/Vreplay_top"
    result = dict(tree=tree, image_sha256=digest(dest/"image.py"), rtl_simulator=digest(sim), jobs={})
    for key, original in templates().items():
        trace = adjust(original)
        clocks = len(trace)//16
        need(subprocess.check_output([sim], input=trace) == f"{clocks} clocks identical\n".encode(),
             "Trace no longer matches RTL")
        raw = bytearray()
        for i, (_, _, flags, addr, value, _, _) in enumerate(iter_unpack("<HHBBIHBxxx", trace)):
            if flags == 1:
                continue
            need(i*16 not in range(SPAN.start, SPAN.stop) and flags in (3, 13), "Invalid access")
            raw.append(addr | (128 if flags == 3 else 0))
            raw.extend(value.to_bytes(4, "little"))
        path = dest / (key+".bin")
        path.write_bytes(raw)

        def run(variant):
            env = dict(os.environ, MICROPYPATH=f"{dest}:{work/variant/'sw'}")
            return subprocess.run(["micropython", HERE/"board_port.py", path, key], text=True,
                                  cwd=dest, env=env, capture_output=True)

        if key == "clean":
            old = run("reply")
            error = (old.stdout + old.stderr).strip().splitlines()[-1]
            need(old.returncode != 0 and "AttributeError" in error and "stream_left" in error,
                 "Expected plain Host to lack stream_left")
            result["control"] = error
        actual = run("board")
        need(not actual.returncode, actual.stdout + actual.stderr)
        count, size, frame = actual.stdout.split()
        expected = stimulus(333, key)[0].rx.hex() if key in ("clean", "usb") else "none"
        need(frame == expected and 5*int(count) == len(raw), "Readback mismatch")
        result["jobs"][key] = dict(transfers=int(count), wire_bytes=int(size), frame=frame,
                                    clocks=clocks, register_trace_sha256=digest(path))
    return result


if __name__ == "__main__":
    print(json.dumps(check(*(Path(p).resolve() for p in sys.argv[1:])), indent=2))
