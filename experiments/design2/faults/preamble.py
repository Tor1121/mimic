"""Can a gap in a short preamble raise the real frame pin?"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import inventory


def levels(edges, samples=144):
    bit = 0
    for i in range(samples):
        bit ^= i in edges
        yield bit


def vectors(root):
    sys.path.insert(0, str(root / "sw"))
    from mimic import isa
    from mimic.host import Host, SMConfig, ModelBus
    from mimic.model import Mimic
    from mimic.peers_eth import Cable
    from mimic.spi import SpiBus

    commands = []

    class Bus(ModelBus):
        def write(self, addr, data):
            def exchange(tx):
                if len(tx) not in (2, 3, 5) or not (tx[0] & 128):
                    raise ValueError(tx)
                commands.append(tx.hex())
                return bytes(len(tx))

            SpiBus(exchange).write(addr, data)
            return super().write(addr, data)

    model = Mimic()
    host = Host(Bus(model))
    # Copy virtual input 27 to output pad 12 on every clock.
    host.load_program([isa.encode_mov(isa.MOVD_PINS, isa.MOV_OP_NONE, isa.SRC_PINS)], sm=0)
    host.sm_init(0, SMConfig().set_in_pins(27).set_out_pins(12, 1).set_wrap(0, 0))
    host.manchester_rx_clock(48, follow=True)
    host.coder_config(manchester=True, pair=6)
    host.set_enabled(1)
    for _ in range(32):
        model.step()
    # One midpoint is absent. The 20-sample gap separates two prefixes.
    damaged = list(levels([0, 9, 19, 28, 48, 57, 67, 72, 76, 81]))
    good = list(levels([0, 9, 19, 28, 38, 48, 57, 62, 67, 76, 86, 96]))
    cable = Cable(sample_ns=500 / 48)
    cable.send(bytes(range(60)), gap=1000)
    whole = [cable.sample() for _ in range(5800)]
    stream = []
    pulses = []
    waves = [w for item in (damaged, whole, good) for w in (item, [0] + item[:-1])]
    for case, wave in enumerate(waves):
        high = []
        for j in range(0, len(wave), 2):
            mid, level = wave[j:j+2]
            model.step(level << 6, mid=mid << 6)
            value = (model.pads_out >> 12) & 1
            stream.append((case, j // 2, mid, level, value))
            if value:
                high.append(j // 2)
        pulses.append(high)
    # Pin times are fixed here independently of the hardware under test.
    expected = [[], [], list(range(355, 2819)), list(range(356, 2820)),
                list(range(36, 57)), list(range(36, 57))]
    if pulses != expected or len(stream) != 6088 or len(commands) != 17:
        raise ValueError("Frame windows or setup differ from the expected ones")
    return commands, stream


def check(src, mutate, latch):
    top = Path(mutate.SHELL[-1]).stem
    args = ["iverilog", "-g2012", "-I", src, "-s", "preamble_check", "-DTOP=" + top, "-o", "image"]
    if latch:
        cells = Path(os.environ["PDK_CELLS"])
        args += ["-DMIMIC_IHP_CELLS", "-DFUNCTIONAL",
                 cells / "sg13cmos5l_udp.v", cells / "sg13cmos5l_stdcell.v"]
    test = inventory.HERE / "preamble.sv"
    modules = [src / f for f in mutate.CORE + mutate.SHELL]
    subprocess.run([*args, test, *modules], cwd=src.parent, check=True)
    result = subprocess.run(["vvp", "image"], cwd=src.parent, text=True, capture_output=True)
    if result.returncode == 0 and "PASS six waves, 6088 clocks at output 4" in result.stdout:
        return None
    fail = re.search(r"FATAL: (.*?):(\d+): (wave \d+ clock \d+ output 4 gave [01] expected [01])",
                     result.stdout)
    if result.returncode != 1 or not fail or Path(fail[1]) != test:
        raise RuntimeError(result.stdout + result.stderr)
    return f"{test.name}:{fail[2]} {fail[3]}"


def run(output, ids):
    output.mkdir(parents=True, exist_ok=True)
    with inventory.candidate() as (root, mutate):
        commands, samples = vectors(root)
        edits = [mutate.NONE, *inventory.changed(mutate)]
        for i in [0, *ids]:
            m = edits[i]
            with tempfile.TemporaryDirectory() as tmp:
                src = mutate.planted(m, tmp)
                (src.parent / "commands.vh").write_text(
                    "".join(f"send({len(w)*4}, 40'h{w});\n" for w in commands))
                (src.parent / "samples.txt").write_text(
                    "".join(" ".join(map(str, row)) + "\n" for row in samples))
                results = {s: check(src, mutate, j) for j, s in enumerate(("flop", "latch"))}
                print(i, results, flush=True)
                if results["flop"] != results["latch"] or (not i and any(results.values())):
                    raise ValueError("Different storage results or failed clean control")
                row = dict(index=i, edit=m[4], bench="preamble", results=results,
                           mutant_sha256=hashlib.sha256((src / m[0]).read_bytes()).hexdigest())
                (output / f"preamble-{i:03d}.json").write_text(json.dumps(row, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("ids", type=int, nargs="*", default=[91, 92])
    args = parser.parse_args()
    run(args.output.resolve(), args.ids)
