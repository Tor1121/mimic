# SPDX-License-Identifier: Apache-2.0
"""Feed the same lessons to the package, using SPI for every setup word."""
from argparse import ArgumentParser
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from read import HERE, inspect, stations, unpack

MACRO = "RM_IHPSG13_1P_1024x16_c2_bm_bist.v"


def digest(data):
    return sha256(data).hexdigest()


def stimulus(rows, damage=False):
    """Serialize ordinary mode-0 bytes first. 8 MHz writes, no SPI reads."""
    port = []
    damaged = False
    for _, _, flags, address, value, *_ in rows:
        if not flags:
            continue
        assert flags == 2
        width = 2 if address == 0x10 else 4
        if damage and not damaged and address == 0x1c and value == 0xa0a0:
            # First dispatch, MOV PC,PINS -> MOV PC,X.
            value ^= 1
            damaged = True
        data = bytes([address | 128]) + value.to_bytes(width, "little")
        port.extend([0]*8)
        for byte in data:
            for shift in reversed(range(8)):
                line = ((byte >> shift) & 1) << 10
                port.extend([line]*3 + [line | 512]*3)
        port.extend([0]*6 + [256]*10)
    assert damaged == damage
    return port


def spi_words(port):
    """Decode actual chip-select boundaries and rising SCK samples."""
    spans, bits = [], []
    prev = 256
    for value in port:
        assert not value & ~0x700
        if value & 256:
            assert value == 256
            if not (prev & 256):
                assert len(bits) in (24, 40)
                raw = int("".join(bits), 2).to_bytes(len(bits)//8, "big")
                assert raw[0] & 128
                spans.append((raw[0] & 127, int.from_bytes(raw[1:], "little")))
                bits = []
        elif value & 512 and not prev & 512:
            assert not prev & 256 and (prev ^ value) == 512
            bits.append(str(value >> 10))
        prev = value
    assert not bits and prev == 256
    return spans


def build(chip, work, gates, fast=False):
    top, = re.findall(r'^  top_module: +"?(\w+)', (chip / "info.yaml").read_text(), re.M)
    if fast:
        assert not gates
        cmd = ["verilator", "--binary", "--timing", "-j", "1", "-Wno-fatal",
               "--top", "teach_test", "-o", "simulate"]
    else:
        cmd = ["iverilog", "-g2012", "-s", "teach_test", "-o", "simulate"]
    cmd.append("-DDUT="+top)
    if gates:
        data = gates.read_bytes()
        if gates.suffix == ".gz":
            data = gzip.decompress(data)
        (work/"gates.v").write_bytes(data)
        base = Path(os.environ["PDK_ROOT"])/"ihp-sg13cmos5l/libs.ref"
        cells = base/"sg13cmos5l_stdcell/verilog"
        ram = base/"sg13cmos5l_sram/verilog"
        cmd.extend(["-DFUNCTIONAL", "-DSIM", cells/"sg13cmos5l_udp.v", cells/"sg13cmos5l_stdcell.v",
                    ram/"RM_IHPSG13_1P_core_behavioral_bm_bist.v", ram/MACRO, "gates.v"])
        identity = digest(data)
    else:
        src = chip/"src"
        sources = sorted(p for p in src.glob("*.v") if p.name != MACRO)
        cmd.extend(["-I"+str(src), *sources])
        identity = digest(b"".join(p.name.encode()+b"\0"+p.read_bytes()
                                   for p in sorted(sources+list(src.glob("*.vh")))))
    subprocess.run([*cmd, HERE/"package.sv"], cwd=work, check=True, stdout=sys.stderr)
    return identity, (["./obj_dir/simulate"] if fast else ["vvp","simulate"])


def trial(work, command, source, circuits, damage):
    mode = source.stem
    fair = mode == "fair"
    assert mode in ("fair", "priority")
    record = json.loads(source.read_bytes())
    u, stop = record["setup"], record["stop"]
    rows = unpack(record)
    expected = inspect(record, mode)
    ordinary = stimulus(rows[:u])
    words = [(r[3], r[4]) for r in rows[:u] if r[2]]
    assert spi_words(ordinary) == words
    spi = stimulus(rows[:u], damage)
    changes = [i for i,(a,b) in enumerate(zip(ordinary, spi, strict=True)) if a != b]
    assert len(changes) == (6 if damage else 0)
    service = [r[0] for r in rows[u:stop]]
    assert all(v == 256 for v in service[:48])
    levels = "".join(f"{v:04x}\n" for v in spi+service)
    (work/"levels.hex").write_text(levels)
    test = subprocess.run([*command, f"+setup={len(spi)}",f"+count={len(service)}"],
                          cwd=work, capture_output=True, text=True)
    assert test.returncode == 0, test.stdout[-500:] + test.stderr[-500:]
    (end, launch), = re.findall(r"^DONE (\d+) (\d+)$", test.stdout, re.M)
    signals = [(int(x,16),int(y,16)) for x,y in re.findall(r"^PIN (\w+) (\w+)$", test.stdout, re.M)]
    start = int(launch)-128
    ins = [p for p,_ in signals]
    assert len(signals)+128 == int(end) == int(launch)+len(service)
    assert ins[:len(spi)] == spi and spi_words(ins[:len(spi)]) == spi_words(spi)
    assert ins[start+48:] == service[48:]
    assert all(v & 0x700 == 0x100 for v in ins[len(spi):])
    values = [out & 0xf7 for _,out in signals[start:]]
    errors = [i for i,(a,b) in enumerate(zip(values, [r[5] >> 8 for r in rows[u:stop]], strict=True)) if a != b]
    if damage:
        assert errors and errors[0] >= expected[0]["ready"][0]
    else:
        assert not errors, errors[:10]
        assert stations([v ^ 256 for v in service], values, fair, True) == expected
    return dict(mode=mode, circuit=circuits, damage=damage, input_sha256=digest(levels.encode()),
                signal_sha256=digest(bytes(values)), spi=len(words), setup=len(spi),
                clocks=int(end), launch=int(launch), service=len(values), mismatches=len(errors),
                first=errors[0] if errors else None)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    p = ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("--gates", type=Path)
    p.add_argument("--fast", action="store_true", help="Two-state RTL only")
    p.add_argument("--all", action="store_true", help="Add fixed priority and deliberately damaged setup")
    p.add_argument("--evidence", type=Path, default=HERE/"evidence")
    args = p.parse_args()
    with TemporaryDirectory() as folder:
        work = Path(folder)
        identity, command = build(args.chip.resolve(), work, args.gates, args.fast)
        for mode in (["fair","priority","damaged"] if args.all else ["fair"]):
            source = args.evidence / ("priority.json" if mode == "priority" else "fair.json")
            print(json.dumps(trial(work, command, source, identity, mode=="damaged")), flush=True)
