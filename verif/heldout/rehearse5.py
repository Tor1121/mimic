"""Invented fixture only. Run with PYTHONPATH=sw and the pinned build directory."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from mimic.asm import assemble_one
from mimic.host import SMConfig
from mimic.sim import Sim

import pads5
import pool5
import round5
import score5

HZ = 10_000
TX = """.program fixture_tx
pull block
mov osr, osr
set x, 11
bits:
out y, 1
jmp !y short
set pins, 1 [7]
short:
set pins, 1 [7]
set pins, 0 [4]
jmp x-- bits
"""
RX = """.program fixture_rx
set x, 1
bits:
wait 1 pin 0 [11]
in pins, 1
wait 0 pin 0
jmp x-- bits
push block
done:
jmp done
"""


def start(sim, source, tx):
    prog = assemble_one(source)
    host = sim.host
    host.load_program(prog, 0)
    cfg = SMConfig.for_program(prog).set_set_pins(0, 1).set_in_pins(0)
    cfg.set_in_shift(False, False, 32).set_out_shift(False, False, 32)
    host.sm_init(0, cfg)
    if tx:
        host.sm_set_pindirs(0, 1, 1)
    host.set_enabled(1)


def send(value, wrong=False):
    sim = Sim()
    start(sim, TX.replace("mov osr, osr", "mov osr, ~osr") if wrong else TX, True)
    sim.host.put(0, value << 30)
    sim.run(500)
    return sim


def arm(sim, wrong=False):
    start(sim, RX.replace("in pins", "in null") if wrong else RX, False)


def receive(sim, cycles):
    sim.run(cycles + 30)  # two remaining drain clocks for status and readout
    if sim.host.rx_empty(0):
        sim.run(1)
        return []
    return [dict(model="Fixture", id=sim.host.get(0))]


def judge(path):
    # Independent reader for the invented two-bit format, outside the catalogue.
    pairs = [list(map(int, row.split())) for row in path.read_text().splitlines()[3:-1]]
    if (len(pairs) != 12 or any(mark not in (800, 1600) for mark, _ in pairs)
            or any(space != 800 for _, space in pairs[:-1]) or pairs[-1][1] < 10000
            or any(mark != 800 for mark, _ in pairs[2:])):
        return
    print(json.dumps(dict(protocol=999, model="Fixture",
                          id=2 * (pairs[0][0] == 1600) + (pairs[1][0] == 1600))))


def cli(*args):
    output = StringIO()
    with patch.object(sys, "argv", ["round5.py", *map(str, args)]), redirect_stdout(output):
        round5.main()
    return output.getvalue()


def dispatch(directory):
    names = [f"fixture{i}" for i in range(16)]
    if set(names).intersection(round5.pool()):
        raise ValueError("fixture collision")
    source = directory / "fixture.c"
    source.write_text("fixture")
    (directory / "descriptions5").mkdir()
    devices, refs, reviews = {}, [], []
    with patch.object(pool5, "HERE", directory):
        for number, name in enumerate(names, 999):
            (directory / "descriptions5" / (name + ".txt")).write_text(
                "[D] Fixture. ID high bit then low bit, ten zero bits. High 800 us for zero, "
                "1600 for one. Low 800 between marks, at least 10000 at end. Report once.\n")
            devices[number] = (name, True, "OOK_PWM", source,
                               ".short_width = 800,\n.long_width = 1600,")
            refs.append(pool5.references(devices[number])[0])
            reviews.append([str(number), name, "pass", name, "none", "id", "1-3", "fixture"])
        output = directory / "writers"
        with (patch.object(round5, "pool", lambda: sorted(names)),
              patch.object(round5, "rows", lambda p: refs if p.name == "refs5.tsv" else reviews),
              patch.object(pool5, "catalogue", lambda work: devices)):
            if cli().splitlines() != sorted(names):
                raise ValueError("incomplete fixture list")
            cli("pack", directory, output)
            if sorted(output.iterdir()) != sorted(output / f"{n}.zip" for n in names):
                raise ValueError("incomplete fixture archives")
            for name, _, _, *hashes in refs:
                prompt = cli("task", name, directory)
                values = round5.seeds(name, 1, 3)
                if not all(s in prompt for s in [name, str(values), "Fixture.", *hashes, round5.BASE]):
                    raise ValueError("incomplete fixture brief")
                with ZipFile(output / f"{name}.zip") as archive:
                    if archive.read("BRIEF5.md") != prompt.encode() or archive.testzip():
                        raise ValueError("bad fixture archive")
        print(len(names), "fixture archives checked")
        return round5.seeds(names[0], 1, 3)


def rehearse(work, directory):
    values = dispatch(directory)
    sent, received = {}, {}
    for value in values:
        answer = [dict(model="Fixture", id=value)]
        # Synthetic 250 ksample/s IQ, independent of TX, with long quiet margins.
        iq = directory / "fixture_250k.cu8"
        quiet = b"\x80\x80"
        bits = [value >> 1, value & 1] + [0]*10
        iq.write_bytes(quiet*25000 + b"".join(b"\xe0\x80"*(200*(1+b)) + quiet*200
                                              for b in bits) + quiet*30000)
        levels = bytes(pads5.receive(work / "build/src/rtl_433", iq, HZ))
        tx, rx = [], []
        for wrong in (False, True):
            sim = send(value, wrong)
            path = directory / "fixture.ook"
            score5.check_capture(sim)
            pads5.send(path, sim.out, sim.oe, HZ)
            result = subprocess.run([sys.executable, __file__, "--judge", path], capture_output=True)
            tx.append(score5.sent(result, 999, "id", value, answer))
            stream = iter(())
            sim = Sim(pads=lambda: next(stream, 0))
            arm(sim, wrong)
            setup = len(sim.inp)
            stream = iter(levels)
            readings = receive(sim, len(levels))
            score5.check_capture(sim, levels=levels, setup=setup, drain=32)
            rx.append(score5.received(readings, json.dumps(answer[0])))
        sent[value], received[value] = tuple(tx), tuple(rx)
    for direction, results in [("send", sent), ("receive", received)]:
        print(direction, results)
        if not score5.passes(values, results):
            raise ValueError("fixture comparison failed")


if __name__ == "__main__":
    if sys.argv[1] == "--judge":
        judge(Path(sys.argv[2]))
    else:
        with TemporaryDirectory() as tmp:
            rehearse(Path(sys.argv[1]).resolve(), Path(tmp))
