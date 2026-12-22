"""On the PC, check the assembly, make recordings, and stage only Pico files."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
SW = HERE.parents[1] / "sw"
sys.path.insert(0, str(SW))
from mimic.asm import assemble
from mimic.sim import Sim

import compare
import vectors

# In simulation keep enough clocks between ticks for both synchronizers.
# No vector uses an independent clock or the edge-tracking divider.
FAST = 6


def programs(directory, check=True):
    result = {}
    for path in sorted(Path(directory).rglob("*.pio")):
        parsed = assemble(path.read_text(encoding="utf-8"))
        if check:
            raw = subprocess.check_output([os.environ["PIOASM"], "-o", "json", str(path)])
            oracle = json.loads(raw)["programs"]
            assert list(parsed) == [r["name"] for r in oracle]
            for r in oracle:
                p = parsed[r["name"]]
                assert p.instructions == [int(i["hex"], 16) for i in r["instructions"]]
                assert (p.origin, p.wrap_target, p.wrap) == (r["origin"], r["wrapTarget"], r["wrap"])
                ss = r["sideset"] or dict(size=0, optional=False, pindirs=False)
                assert (p.sideset_size, p.sideset_opt, p.sideset_pindirs) == (
                    ss["size"], ss["optional"], ss["pindirs"])
        for name, p in parsed.items():
            if name == "probe" and p.sideset_size == 3:
                name = "probe_oen"
            assert name not in result, name
            result[name] = p
    return result


def rows(check=True):
    for folder, count, local in [(os.environ["PIO_EXAMPLES"], 34, False),
                                 (os.environ["PIO_THIRD_PARTY"], 22, False),
                                 (SW / "examples", 89, True)]:
        entries = programs(folder, check)
        assert len(entries) == count, (folder, len(entries))
        cases = vectors.library() if local else vectors.external()
        for name, p in entries.items():
            yield vectors.vector(p, ("library/" if local else "") + name, local, **cases[name])


def model(row, div=FAST):
    def wire():
        oe = sim.model.pads_oe
        return 0x100 | (sim.model.pads_out & oe) | (3 & ~oe)

    sim = Sim(pads=wire, store=False)

    def record(host, mask, case):
        sim.run(div)
        assert not wire() & 128, case["name"]
        start = len(sim.out)
        host.enable_in_sync(mask)
        sim.run((case["ticks"] + 2) * div)
        edges = [i for i in range(start, start + 2 * div) if sim.out[i] & sim.oe[i] & 128]
        assert edges, case["name"]
        first = edges[0] + div // 2
        return bytes((sim.out[i] & sim.oe[i]) | (3 & ~sim.oe[i])
                     for i in range(first, first + case["ticks"] * div, div))

    return compare.collect(sim.host, row, record, div)


def encoded(row):
    pins, rx, irq = model(row)
    assert all(b & 128 for b in pins)
    # Activity from the stimulus generator alone is never a result.
    assert len({b & ~row["stimulus"] for b in pins}) > 1 or rx or irq, row["name"]
    return json.dumps(dict(row, pins=pins.hex(), rx=rx, irq_end=irq), separators=(",", ":"))


def stage(dest):
    dest.mkdir(exist_ok=True)
    (dest / "mimic").mkdir(exist_ok=True)
    files = [HERE / "bench.py", HERE / "compare.py", SW / "board/pico_fpga.py"]
    for f in files:
        shutil.copyfile(f, dest / f.name)
    for name in ("__init__", "host", "regs", "isa", "spi"):
        f = SW / "mimic" / (name + ".py")
        shutil.copyfile(f, dest / "mimic" / f.name)
    with (dest / "cases.jsonl").open("w", newline="\n") as stream:
        for row in rows():
            print(encoded(row), file=stream)
    size = sum(f.stat().st_size for f in dest.rglob("*") if f.is_file())
    print("56 paired + 89 library, %d bytes" % size)
    assert size < 512 * 1024


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    stage(parser.parse_args().destination)
