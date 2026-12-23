# SPDX-License-Identifier: Apache-2.0
"""Slide one USB command through all 482 overlap positions on compiled RTL."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from check_forward import ACK, DM, DP, PAIR, stimulus
from every_bit import SPAN, templates
from later import check_input, digest, need


def insert(data, position, default, old, new, values):
    # Move only D+ and D-. Preserve every other pin, including the complete
    # UART waveform, and keep the bus read checks fixed.
    section = slice(SPAN.start+position, SPAN.stop, 16)
    lane = data[section]
    expected = bytearray([default])*len(lane)
    expected[old:old+len(values)] = values
    need(bytes(v & PAIR for v in lane) == expected, "Unexpected reference waveform")
    for i in range(old, old+len(values)):
        lane[i] = lane[i] & ~PAIR | default
    for i, v in enumerate(values, new):
        lane[i] = lane[i] & ~PAIR | v
    data[section] = lane


def move(saved, wave, reply, offset):
    data = bytearray(saved)
    insert(data, 0, 1 << DP, 333, offset, wave)
    if reply:
        length = len(wave) + 3
        for pos, idle, values in ((10, 1 << DP, reply), (12, 0, [PAIR]*len(reply))):
            insert(data, pos, idle, 333+length, offset+length, values)
    need(len(data) == len(saved) and data[:SPAN.start] == saved[:SPAN.start] and
         data[SPAN.stop:] == saved[SPAN.stop:], "Setup or readback changed")
    return data


def sweep(chip, *, reply_guard=None):
    check_input(chip, "base")
    sim = chip / "verif/replay/obj_dir/Vreplay_top"
    result = dict(simulator_sha256=digest(sim), first=25, last=506, cases={})
    for name, saved in templates().items():
        _, _, wave = stimulus(333, name)
        reply = [1 << DP] + [v << DM for v in ACK for _ in range(4)] if name in ("clean", "eth") else []
        need(move(saved, wave, reply, 333) == saved, "Bad reference")
        clocks = len(saved)//16
        history = sha256()
        for offset in range(25, 507):
            trace = move(saved, wave, reply, offset)
            if reply_guard:
                trace = reply_guard(trace)
            run = subprocess.run([sim], input=trace, stdout=subprocess.PIPE)
            need(run.returncode == 0 and run.stdout == f"{clocks} clocks identical\n".encode(),
                 f"{name} USB offset {offset} failed with {run.stdout!r}")
            history.update(trace)
        result["cases"][name] = dict(jobs=482, clocks=clocks*482, ack=bool(reply),
                                     uart_bytes=64 if name == "clean" else 0, sha256=history.hexdigest())
        print(name, "482 complete jobs matched", file=sys.stderr, flush=True)
    return result


if __name__ == "__main__":
    print(json.dumps(sweep(Path(sys.argv[1]).resolve()), indent=2))
