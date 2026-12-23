# SPDX-License-Identifier: Apache-2.0
"""Verify the generated board image and all host accesses in the tracking jobs."""
import json
import os
from pathlib import Path
from struct import iter_unpack
import subprocess
import sys

from check_forward import stimulus
from later import digest, need
from mimic.store import MimicStore
from tracking_probes import HERE, START, ACTIVE, RATES, verify


def interrupt_window(trace):
    """Locate the chosen reset in a matched, uninterrupted reference job."""
    model = MimicStore()
    held = []
    at_reset = None
    for i, (pins, mid, flags, a, d, out, oe) in enumerate(iter_unpack("<HHBBIHBxxx", trace)):
        bus = ("w", a, d) if flags & 2 else ("r", a) if flags & 4 else None
        got = model.step(pins, bus, mid if flags & 1 else None)
        need((not flags & 8 or got == d) and (model.pads_out, model.pads_oe) == (out, oe),
             f"Interrupted reference mismatch on cycle {i}")
        if model.hold:
            need(model.hold == 8, "Held a different machine")
            held.append(i-START)
        if i == START+528:
            at_reset = [model.pg_busy, model.pg_word, model.hold, model.core.crc_en, model.core.aux.crc_en]
    need(at_reset == [True,15,8,1,0] and held == list(range(484,583)), "Missed the swap")
    return dict(first_held=held[0], last_held=held[-1], interrupt_after=529, page_word=at_reset[1])


def check(chip, root, out):
    data = verify(chip, root)
    need(data == json.loads((root/"probes.json").read_text()), "Wrong probes")
    out.mkdir()
    env = dict(os.environ, PYTHONPATH=".", MICROPYPATH=f"{out}:{chip/'sw'}")
    with (out/"image.py").open("xb") as f:
        subprocess.run([sys.executable, "-B", "-m", "mimic.asm", "examples/e2_command.pio", "-f", "py"],
                       env=env, cwd=chip/"sw", check=True, stdout=f)
    result = dict(tree=data["tree"], image=digest(out/"image.py"), transfers_before_job=216, jobs={})
    result["uninterrupted_reference"] = interrupt_window((root/"-2500-clean/job.bin").read_bytes())
    for rate, _ in RATES:
        for key in ("clean", "eth", "usb", "both"):
            label = f"{rate}-{key}"
            raw = bytearray()
            trace = (root/label/"job.bin").read_bytes()
            for i, (_, _, flags, addr, value, _, _) in enumerate(iter_unpack("<HHBBIHBxxx", trace)):
                if flags == 1:
                    continue
                need(flags in (3, 13) and i not in range(START, START+ACTIVE), "Unexpected access")
                raw.append(addr | (128 if flags == 3 else 0))
                raw.extend(value.to_bytes(4, "little"))
            path = out/(label+".bin")
            path.write_bytes(raw)
            output = subprocess.check_output(["micropython", HERE/"board_port.py", path, key, "tracking"],
                                             text=True, env=env, cwd=out)
            count, size, frame = output.split()
            expect = stimulus(333, key)[0].rx.hex() if key in ("clean", "usb") else "none"
            need(frame == expect and 5*int(count) == len(raw), "Wrong readback")
            result["jobs"][label] = dict(transfers=int(count), wire_bytes=int(size),
                                         frame_bytes=0 if frame == "none" else len(frame)//2,
                                         register_trace_sha256=digest(path))
    return result


if __name__ == "__main__":
    print(json.dumps(check(*(Path(p).resolve() for p in sys.argv[1:])), indent=2))
