# SPDX-License-Identifier: Apache-2.0
"""The Pico's folder in MicroPython itself (`apt install micropython`).

The session first runs in Python over SPI on the model, and every exchange
is written down. MicroPython then runs the same folder, with a heap of a
Pico's size, against that record: it must send the same bytes in the same
order. This finds what MicroPython does not have and a heap that runs out.
It says nothing about speed."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest

import two_networks
from mimic.host import Host
from mimic.sim import Sim
from mimic.spi import SpiBus, SpiModel
from test_bench_session import ADDRESS, Session

PICO = Path(__file__).resolve().parents[1] / "pico"
PLAY = '''
import gc, sys
sys.path.insert(0, %r)
f = open(%r)
count = 0
def xfer(tx):
    global count
    line = f.readline().split()
    count += 1
    if bytes(tx) != bytes.fromhex(line[0]):
        raise ValueError("exchange %%d: %%s instead of %%s" %% (count, bytes(tx), line[0]))
    return bytes.fromhex(line[1])
import two_networks
from mimic.host import Host
from mimic.spi import SpiBus
got = two_networks.run(Host(SpiBus(xfer)), running=lambda: True)
gc.collect()
print("played", count, got[1], f.readline() == "")
'''


@pytest.mark.skipif(shutil.which("micropython") is None, reason="no micropython here")
def test_the_same_session_in_micropython(tmp_path):
    s = Session([])
    sim = Sim(pads=s.laptop.pads, mid=s.laptop.mid)
    s.laptop.attach(sim)
    spi, record = SpiModel(sim.bus), []

    def xfer(tx):
        rx = spi.xfer(tx)
        record.append("%s %s\n" % (bytes(tx).hex(), bytes(rx).hex()))
        return rx
    assert two_networks.run(Host(SpiBus(xfer)), s.log, running=lambda: True)[1] == ADDRESS
    tape, script = tmp_path / "tape.txt", tmp_path / "play.py"
    tape.write_text("".join(record))
    script.write_text(PLAY % (str(PICO), str(tape)))
    # Objects are twice as large on a 64-bit computer: 190,000 words here
    # stand for the 190,000 bytes a Pico W has.
    run = subprocess.run(["micropython", "-X", "heapsize=190000w", str(script)], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout[-500:] + run.stderr[-1500:]
    lines = run.stdout.splitlines()
    assert lines[-1] == "played %d %d True" % (len(record), ADDRESS), lines[-3:]
    assert [x for x in lines[:-1] if not x.startswith("3 of 3")] == [x for x in s.lines if not x.startswith("3 of 3")]
    print(json.dumps({"exchanges": len(record), "clocks": sim.model.cycles if hasattr(sim.model, "cycles") else None}))
