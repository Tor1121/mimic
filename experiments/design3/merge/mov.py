# SPDX-License-Identifier: Apache-2.0
"""Observe one masked MOV and one simultaneous direction release by four machines."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from extract import HERE, identify, require
from release import RECORD, tape
from transfer import stage

EDGE = 235


def build(mode, hidden):
    """Assemble both SM2 programs and edit one instruction in the original setup."""
    from mimic.asm import assemble
    base = assemble((HERE / "release.pio").read_text())["mask_levels"].instructions
    new = assemble((HERE / "mov.pio").read_text())["gate_levels"].instructions
    require(list(base) == [0x80a0, 0x6109, 0x6009, 3] and
            list(new) == [base[0], base[1], 0xa00f, base[3]], "Unexpected program")
    original, start, _ = tape("together")
    require(start == 232 and len(original) == 246*RECORD.size, "Different timeline")
    # The hidden bit belongs to the source. MOV inverts it. Both OSRs
    # produce the same low byte, 65. SM3 always releases on clock 235.
    release = bool(mode & 64 and hidden)
    tx = ((0x9a | hidden << 8) << 9) | 0x15a
    packet = []
    seen = []
    for t, row in enumerate(RECORD.iter_unpack(original)):
        p, mid, flags, address, word, level, oe = row
        if flags == 2:
            if address == 0x6a:
                require(word == 1, "Need the original output options")
                word |= mode
                seen.append("options")
            elif address == 0x10 and word == base[2]:
                word = new[2]
                seen.append("mov")
            elif address == 0x46:
                require(word == 0x12d5a, "Unexpected SM2 FIFO word")
                word = tx
                seen.append("tx")
        if t >= EDGE:
            level = (0x0f if t == EDGE else 0x69) if release else 0x65
            if flags == 12 and address == 7:
                word = level
                seen.append("pad")
            if flags == 12 and address == 0x4d:
                require(word == 18 << 8, "Expected two OUTs in the original program")
                word = 9 << 8
                seen.append("shift")
        packet.append(RECORD.pack(p, mid, flags, address, word, level, oe))
    require(seen == ["options", "mov", "tx", "pad", "shift"], "Unexpected register edits")
    return b"".join(packet)


def altered(packet, address, mask):
    """Change exactly one input bit, leaving every output expectation unchanged."""
    data = bytearray(packet)
    for i, row in enumerate(RECORD.iter_unpack(packet)):
        if row[2:4] == (2, address):
            data[RECORD.size*i + 6 + mask//8] ^= 1 << (mask % 8)
    require(sum((x ^ y).bit_count() for x,y in zip(packet,data,strict=True)) == 1, "Bad edit")
    return bytes(data)


def software(packet):
    from mimic.store import MimicStore
    b = MimicStore()
    for t, (p,mid,f,addr,w,level,oe) in enumerate(RECORD.iter_unpack(packet)):
        require(not mid and f in (0,2,12), "Unexpected access")
        bus = ("w", addr, w) if f == 2 else ("r", addr) if f else None
        got = b.step(p, bus)
        require(f != 12 or got == w, f"Wrong model read at {t}")
        if (level,oe) != (b.pads_out,b.pads_oe):
            return t,b.pads_out,b.pads_oe
    return None


def rtl(chip, packet, wrong=None):
    exe = chip / "verif/replay/obj_dir/Vreplay_top"
    got = subprocess.run([exe], input=packet, stdout=subprocess.PIPE)
    if wrong is None:
        need = "246 clocks identical\n"
    else:
        old = RECORD.unpack_from(packet, EDGE*RECORD.size)[5]
        need = (f"clock 235: the Verilog drives 0x{wrong:04x} (enables 0x33), "
                f"the model drove 0x{old:04x} (0x33)\n")
    require(got.returncode == int(wrong is not None) and got.stdout == need.encode(),
            f"Unexpected core result {got.stdout!r}")


def handoff(packet):
    return ["%02x/%02x" % RECORD.unpack_from(packet, i*RECORD.size)[5:7] for i in (235,236)]


def run(c2, e1, save):
    v, source = identify(c2 / "src")
    require(v == "c2", "Need a C2 comparison")
    target = stage(e1)
    sys.path.insert(0, str(e1 / "sw"))
    if save:
        save.mkdir()
    packets, rows = {}, []
    for mode in (0, 64, 128, 192):
        for bit in (0,1):
            packets[mode,bit] = packet = build(mode, bit)
            require(software(packet) is None, "E1 software disagrees")
            if not mode:
                rtl(c2, packet)
            rtl(e1, packet)
            at, idle = handoff(packet)
            rows.append(dict(flags=mode|1, osr=f"{0x9a | bit << 8:03x}", edge=at, parked=idle,
                             sha256=sha256(packet).hexdigest()))
            if save:
                (save / f"mov-{mode|1:02x}-{bit}.bus").write_bytes(packet)

    # Reveal a stale forecast in either direction. A missed gate would
    # agree with one control but fail its opposite with identical low data.
    faults = {}
    for name, mode, hidden, address, pos, actual in (
        ("hidden-high", 64,0,0x46,17,0x0f),
        ("hidden-low",  64,1,0x46,17,0x65),
        ("enable",       0,1,0x6a, 6,0x0f),
        ("disable",     64,1,0x6a, 6,0x65),
    ):
        edited = altered(packets[mode,hidden], address, pos)
        require(software(edited) == (235, actual, 0x33), f"{name} escaped model")
        rtl(e1, edited, actual)
        if name == "disable":
            rtl(c2, edited, actual)
        faults[name] = f"{actual:02x}/33"

    return dict(c2=source, e1=target, positive=dict(c2_rtl=2, e1_rtl=8, e1_model=8),
                clocks=246, handoff=EDGE, rows=rows, first_failure_on_235=faults)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("c2", type=Path)
    p.add_argument("e1", type=Path)
    p.add_argument("--save", type=Path, help="write the eight clean binary tapes in a fresh directory")
    p.add_argument("--json", action="store_true")
    args = p.parse_args()
    data = run(args.c2.resolve(), args.e1.resolve(), args.save)
    if args.json:
        print(json.dumps(data, indent=2))
    else:
        print("Checked E1 core RTL and model on all rows, C2 core RTL on flags 01")
        print("Flags   OSR   Clock 235  Parked     Level/enable in hex")
        for row in data["rows"]:
            print(f"{row['flags']:02x}      {row['osr']}   {row['edge']}      {row['parked']}")
        print("Four one-bit input edits first failed on clock 235")
