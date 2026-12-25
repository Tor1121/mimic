# SPDX-License-Identifier: Apache-2.0
"""The Pico's files in MicroPython itself (`apt install micropython`).

The session first runs in Python over SPI on the model, and every exchange
is written down. MicroPython then runs the same files, with a heap of a
Pico's size, against that record: it must send the same bytes in the same
order. This finds what MicroPython does not have and a heap that runs out.
It says nothing about speed."""
import shutil
import subprocess

import pytest

import net_keyboard
from conftest import HERE, ROOT
from mimic.host import Host
from mimic.sim import Sim
from mimic.spi import SpiBus, SpiModel
from test_bench_session import ADDRESS, Session

PLAY = '''
import gc, sys
sys.path[:0] = [%r, %r]
f = open(%r)
ticks = open(%r)
count = 0
def clock():
    return int(ticks.readline())
def xfer(tx):
    global count
    line = f.readline().split()
    count += 1
    if bytes(tx) != bytes.fromhex(line[0]):
        raise ValueError("exchange %%d: %%s instead of %%s" %% (count, bytes(tx), line[0]))
    return bytes.fromhex(line[1])
import net_keyboard
from mimic.host import Host
from mimic.spi import SpiBus
got = net_keyboard.run(Host(SpiBus(xfer)), running=lambda: True, clock=clock)
gc.collect()
print("played", count, got[1], f.readline() == "")
'''


@pytest.mark.skipif(shutil.which("micropython") is None, reason="no micropython here")
def test_the_same_session_in_micropython(tmp_path):
    s = Session([])
    sim = Sim(pads=s.laptop.pads, mid=s.laptop.mid)
    s.laptop.attach(sim)
    spi, record, ticks = SpiModel(sim.bus), [], []

    def xfer(tx):
        rx = spi.xfer(tx)
        record.append("%s %s\n" % (bytes(tx).hex(), bytes(rx).hex()))
        return rx

    def clock():
        ticks.append(s.laptop.n // 96)
        return ticks[-1]
    assert net_keyboard.run(Host(SpiBus(xfer)), s.log, running=lambda: True, clock=clock)[1] == ADDRESS
    tape, times, script = tmp_path / "tape.txt", tmp_path / "ticks.txt", tmp_path / "play.py"
    tape.write_text("".join(record))
    times.write_text("".join("%d\n" % t for t in ticks))
    script.write_text(PLAY % (str(ROOT / "sw"), str(HERE.parent / "pico"), str(tape), str(times)))
    # Objects are twice as large on a 64-bit computer: 190,000 words here
    # stand for the 190,000 bytes a Pico W has.
    run = subprocess.run(["micropython", "-X", "heapsize=190000w", str(script)], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout[-500:] + run.stderr[-1500:]
    lines = run.stdout.splitlines()
    assert lines[-1] == "played %d %d True" % (len(record), ADDRESS), lines[-3:]
    assert lines[:-1] == s.lines
