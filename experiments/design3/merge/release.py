# SPDX-License-Identifier: Apache-2.0
"""Four ordinary PIO programs. Check each output edge on the uncut core."""
import argparse
from hashlib import sha256
from pathlib import Path
import struct
import subprocess
import sys

from extract import HERE, identify, require

RECORD = struct.Struct("<HHBBIHBxxx")
PROGRAMS = ["draw_levels", "draw_directions", "mask_levels", "mask_directions"]
FRONT, NEXT, END = (0x5a, 0xac), (0x0f, 0x33), (0x69, 0x3c)
STALE = (0x96, 0xc9)
# Expected post-edge levels and enables, written independently of the model.
CASES = {
    "together": [FRONT, NEXT] + [END]*4,
    "level_late": [FRONT, (0x5a, 0x33)] + [END]*4,
    "oe_late": [FRONT, (0x0f, 0xac)] + [END]*4,
    "gap": [FRONT, FRONT] + [NEXT]*4,
    "different": [FRONT, (0x87, 0xf6)] + [END]*4,
    "opaque": [FRONT] + [STALE]*5,
    "off": [(0xf0, 0xff), STALE] + [END]*4,
}


class Commands:
    def __init__(self):
        self.writes = []

    def write(self, addr, data):
        self.writes.append((addr, data))


def tape(name, change=None):
    from mimic import regs
    from mimic.asm import assemble
    from mimic.host import Host, SMConfig
    programs = assemble((HERE / "release.pio").read_text())
    bus = Commands()
    h = Host(bus)
    h.pio_compat(outputs=name != "off")
    fresh = (0x87, 0xf6) if name == "different" else NEXT
    opaque = int(name == "opaque") << 8
    fifo = [0x6900f0a5 | fresh[0] << 16, 0x3c00ff53 | fresh[1] << 16,
            0x100 | FRONT[0] | (opaque | STALE[0]) << 9,
            0x100 | FRONT[1] | (opaque | STALE[1]) << 9]
    if change is not None:
        # One changed bit in one TX word with all expected observations frozen.
        fifo[change] ^= 1 << (16 if change < 2 else 17)
    for sm, p in enumerate(PROGRAMS):
        program = programs[p]
        config = SMConfig.for_program(program).set_out_pins(0, 8).set_out_shift(True, False, 32)
        words = list(program.instructions)
        if sm >= 2:
            config.set_out_special(True, True, 8)
            if name == ("level_late" if sm == 2 else "oe_late"):
                words[1] += 0x100  # one extra delay clock
        elif name == "gap":
            words[3] = 0xa042  # NOP instead of the third OUT
        h.load_program(words, sm)
        h.sm_init(sm, config)
        h.put(sm, fifo[sm])
    h.enable_in_sync(15)
    require(bus.writes[-1][0] == regs.CTRL and bus.writes[-1][1] & 15 == 15, "Missing arming edge")
    records = []
    empty = bytes(RECORD.size)
    for addr, data in bus.writes:
        records.append(RECORD.pack(0, 0, 2, addr, data & 0xffffffff, 0, 0))
        records.extend([empty, empty])  # three clocks between ordinary writes
    records = records[:-2]  # count each clock after the last host write
    start = len(records)
    visible = [(0, 0), FRONT] + CASES[name]
    for level, oe in visible:
        records.append(RECORD.pack(0, 0, 0, 0, 0, level, oe))
    reads = [(regs.DBG_PADOUT, level), (regs.DBG_PADOE, oe)]
    for sm in range(4):
        count = 18 if sm >= 2 else 24 if name == "gap" else 32
        reads.append((regs.sm_reg(sm, regs.SM_DBG_STATE), count << 8))
    records += [RECORD.pack(0, 0, 12, addr, expected, level, oe) for addr, expected in reads]
    return b"".join(records), start, visible


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("out", type=Path, help="fresh directory for binary replay tapes")
    args = p.parse_args()
    chip = args.chip.resolve()
    variant, source = identify(chip / "src")
    sim = chip / "verif/replay/obj_dir/Vreplay_top"
    sys.path.insert(0, str(chip / "sw"))
    print(variant, "source", source, "simulator SHA-256", sha256(sim.read_bytes()).hexdigest())
    out = args.out.resolve()
    out.mkdir()
    for name in CASES:
        packet, start, visible = tape(name)
        n = len(packet)//RECORD.size
        (out / f"{name}.bus").write_bytes(packet)
        answer = subprocess.check_output([sim], cwd=out, input=packet)
        require(answer == f"{n} clocks identical\n".encode(), f"Unexpected reply {answer}")
        print(name, n, "clocks, first autonomous clock", start,
              " ".join(f"{x:02x}/{oe:02x}" for x, oe in visible), flush=True)
    clean, start, visible = tape("together")
    for sm in range(4):
        wrong, _, _ = tape("together", sm)
        require(sum((a ^ b).bit_count() for a, b in zip(clean, wrong, strict=True)) == 1,
                "Change must affect exactly one bit")
        filename = out / f"fail-sm{sm}.bus"
        filename.write_bytes(wrong)
        result = subprocess.run([sim], cwd=out, input=wrong, stdout=subprocess.PIPE)
        want_level, want_oe = visible[3]
        level, oe = [(want_level ^ 1, want_oe), (want_level, want_oe ^ 1),
                     (STALE[0], want_oe), (want_level, STALE[1])][sm]
        text = (f"clock {start+3}: the Verilog drives 0x{level:04x} (enables 0x{oe:02x}), "
                f"the model drove 0x{want_level:04x} (0x{want_oe:02x})\n")
        require(result.returncode == 1 and result.stdout == text.encode(), f"Missed SM{sm} {result.stdout}")
        print(f"one-bit SM{sm} edit caught on clock {start+3}, {level:02x}/{oe:02x}")


if __name__ == "__main__":
    main()
