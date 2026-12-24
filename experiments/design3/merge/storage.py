# SPDX-License-Identifier: Apache-2.0
"""Repeat the complete SPI traces on the top's LATCH=1 setting."""
import argparse
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys

from extract import HERE, identify, require
from pins import Session, decode, digest
from release import RECORD, tape


def selection(src):
    # Let the original wrapper choose LATCH=1. Leave the library macro
    # undefined in mimic_cfg, which supplies its behavioral latch here.
    top, = src.glob("tt_um_*.v")
    return f'`define MIMIC_IHP_CELLS\n`include "{top}"\n`undef MIMIC_IHP_CELLS\n'


def locations(src, folder, latch):
    """Verify the elaborated settings, file paths and actual generated bit names."""
    image = (folder / "sim").read_text()
    top, = src.glob("tt_um_*.v")
    for f in [top, HERE / "pins.sv", src / "mimic_regs.vh", *src.glob("mimic_*.v")]:
        require(f'"{f}";' in image, f"Different compiled source {f}")
    values = re.findall(r'\.param/l "LATCH" [^\n]+C4<([01]+)>;', image)
    require(len(values) == 171 and {int(v, 2) for v in values} == {int(latch)},
            "Unexpected LATCH parameters")
    active = "g_latch" if latch else "g_flop"
    path, bits, constants = {}, set(), set()
    for key, name, rest in re.findall(r'(?m)^(S_\w+) \.scope (?:generate|module), "([^"]+)" (.*);$', image):
        parent = rest.rsplit(", ", 1)[-1]
        base = path[parent] if parent.startswith("S_") else ""
        path[key] = f"{base}.{name}" if base else name
        if name in ("g_latch", "g_flop", "g_const"):
            require(base.startswith("pins.chip.u_core.") and ".g_bit[" in base,
                    "Unexpected configuration bit")
            require(name in (active, "g_const"), "Mixed storage")
            (constants if name == "g_const" else bits).add(base)
    require(len(bits) == 2963 and len(constants) == 177 and not bits & constants,
            "Wrong count of stored or fixed bits")
    return bits, constants


def legal(drive, packet, observed, changed):
    """Decode the actual serial input in the saved tape, without using the sender."""
    require(drive[:8] == [1]*8, "Missing reset")
    changes = [i for i in range(1, len(drive)) if (drive[i]^drive[i-1]) & 1]
    require(len(changes) == 198 and changes[155] == 23344, "Wrong select count or release edge")
    decoded, replies, oe_reads = [], [], []
    previous = 8
    for start, stop in zip(changes[::2], changes[1::2], strict=True):
        require(start-previous == 8 and drive[previous:start] == [9]*8, "Bad inter-command interval")
        require(drive[stop-4:stop] == [8]*4 and (stop-start-4) % 64 == 0, "Bad select margin")
        buf = bytearray()
        for offset in range(start, stop-4, 64):
            octet = 0
            for j in range(offset, offset+64, 8):
                bit = drive[j] >> 2 & 1
                low = 8 + 4*bit
                require(drive[j:j+8] == [low]*4 + [low+2]*4, f"Bad SPI bit at {j}")
                octet = (octet << 1) | bit
            buf.append(octet)
        cmd, payload = buf[0], buf[1:]
        # IMEM writes use two bytes. The one quad RXF read uses
        # eight SCK pulses for the data and every other word uses 32.
        width = 2 if cmd == 0x90 else 1 if cmd == 0x27 else 4
        require(len(payload) == width and (cmd & 128 or not any(payload)), "Wrong payload")
        decoded.append((cmd & 127, int.from_bytes(payload, "little") if cmd & 128 else None))
        if not cmd & 128:
            # Sample on the last chip clock before each data SCK edge.
            data = [observed[t] >> 16 for t in range(start+67, stop-4, 8)]
            if cmd == 0x27:
                response = bytes(((a & 15) << 4) | (b & 15) for a,b in zip(data[::2], data[1::2]))
            else:
                response = bytes(sum((data[j+k] >> 3 & 1) << (7-k) for k in range(8))
                                 for j in range(0, len(data), 8))
            replies.append((cmd, int.from_bytes(response, "little")))
            if cmd == 8:
                oe_reads.append(range(start, stop+8))
        previous = stop
    require(drive[previous:] == [9]*8, "Missing deselection")
    expected = [(a, d if f == 2 else None) for _, _, f, a, d, *_ in RECORD.iter_unpack(packet) if f]
    expected += [(0x11, 0xfb8a), (0x12, 0x9c), (7, None), (8, None), (0x11, None), (0x12, None),
                 (11, 0x10), (12, 10), (0x26, 0x5ac3960f), (0x24, 0x80a0), (0x24, 0xa0c7),
                 (0x24, 0x8020), (0x27, None), (3, None), (12, 0)]
    require(decoded == expected, "Different SPI command")
    raw = [(7, 0x69), (8, 0xc9 if changed else 0x3c)]
    counts = [(0x2d, 0x2000), (0x3d, 0x2000), (0x4d, 0x1200), (0x5d, 0x1200)]
    require(replies == raw + counts + raw + [(0x11, 0xfb8a), (0x12, 0x9c), (0x27, 0x5ac3960f), (3, 0)],
            f"Unexpected readback {replies}")
    return len(decoded), oe_reads


def changed_input(good, bad, windows):
    """Changing one write gate must affect only enables and their two readbacks."""
    for t, (a, b) in enumerate(zip(good, bad, strict=True)):
        if t < 23344:
            require(a == b, f"Difference before release at {t}")
            continue
        require(b & 255 == (0xc9 if t < 25997 else 0x55), f"Wrong enables at {t}")
        mask = 0xf7ff00 if any(t in w for w in windows) else 0xffff00
        require((a ^ b) & mask == 0, f"Unrelated output changed at {t}")


def compare(src, ff, latch):
    bits, constants = locations(src, ff, False)
    require((latch / "select.v").read_text() == selection(src), "Different switch")
    require(locations(src, latch, True) == (bits, constants), "Different elaborated bits")
    clocks = 0
    for name, sm in [("clean", None), ("wrong", 3)]:
        packet = tape("together", sm)[0]
        session = Session(packet)
        stimulus = "".join(f"{x:x}\n" for x in session.drive)
        traces = []
        for work in [ff / name, latch / name]:
            inputs = (work / "pins.hex").read_text()
            require(inputs == stimulus, "Different stimulus")
            words = decode((work / "observed.txt").read_text())
            failure = session.first(words)
            commands, windows = legal([int(x, 16) for x in inputs.splitlines()], packet, words, sm is not None)
            if sm is None:
                require(failure is None, f"Unexpected pin mismatch {failure} in {work}")
            else:
                require(failure == (23344, "enable") and words[23344] & 0xffff == 0x0fc9,
                        f"Different negative-result timing or value in {work}")
            traces.append(words)
        for i, (a, b) in enumerate(zip(*traces, strict=True)):
            if a != b:
                raise ValueError(f"Storage mismatch on {name} edge {i}: {a:06x} vs {b:06x}")
        if sm is None:
            good = words
        else:
            changed_input(good, words, windows)
        clocks += len(words)
    return dict(different_storage_bits=len(bits), constant_bits=len(constants),
                locations_sha256=sha256("\n".join(sorted(bits)).encode()).hexdigest(),
                commands_each=commands, identical_clocks=clocks, first_wrong_enable=23344)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("ff", type=Path, help="results from pins.py")
    p.add_argument("out", type=Path)
    args = p.parse_args()
    chip = args.chip.resolve()
    src, ff, out = chip / "src", args.ff.resolve(), args.out.resolve()
    sys.path.insert(0, str(chip / "sw"))
    print(*identify(src), flush=True)
    bits = locations(src, ff, False)
    out.mkdir()
    (out / "select.v").write_text(selection(src))
    count = len((ff / "clean/pins.hex").read_text().splitlines())
    top, = src.glob("tt_um_*.v")
    subprocess.run(["iverilog", "-g2012", f"-DCOUNT={count}", f"-DTOP={top.stem}", f"-I{src}",
                    "-s", "pins", "-o", "sim", HERE / "pins.sv", "select.v", *sorted(src.glob("mimic_*.v"))],
                   cwd=out, check=True)
    require(locations(src, out, True) == bits, "Wrong latch build")
    for name in ("clean", "wrong"):
        target = out / name
        target.mkdir()
        (target / "pins.hex").write_bytes((ff / name / "pins.hex").read_bytes())
        record = target / "observed.txt"
        with record.open("w") as stream:
            subprocess.run(["vvp", "../sim"], cwd=target, check=True, stdout=stream)
        pin = decode(record.read_text())
        print(name, len(pin), "clocks, output SHA-256", digest(pin), flush=True)
    print(compare(src, ff, out))


if __name__ == "__main__":
    main()
