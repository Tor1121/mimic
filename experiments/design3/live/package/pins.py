# SPDX-License-Identifier: Apache-2.0
"""Run the three original wire programs on two packages with only SPI and GPIO."""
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

HERE = Path(__file__).resolve().parent
WIRES = HERE.parent / "wires"
NAMES = ("send", "answer", "force")
RESET, WARM, EXCHANGE = 96, 32, 256


def digest(data):
    return sha256(data).hexdigest()


def bundle(paths):
    return digest(b"".join(p.name.encode() + b"\0" + sha256(p.read_bytes()).digest()
                           for p in sorted(paths, key=lambda p: p.name)))


def compile_pair(chip, folder, gates):
    top, = re.findall(r'^  top_module: +"?(\w+)', (chip / "info.yaml").read_text(), re.M)
    command = ["iverilog", "-g2012", "-s", "exchange", "-DDUT="+top, "-o", "image"]
    macro = "RM_IHPSG13_1P_1024x16_c2_bm_bist.v"
    if gates:
        ref = Path(os.environ["PDK_ROOT"]) / "ihp-sg13cmos5l/libs.ref"
        cells = ref / "sg13cmos5l_stdcell/verilog"
        ram = ref / "sg13cmos5l_sram/verilog"
        models = [cells / "sg13cmos5l_udp.v", cells / "sg13cmos5l_stdcell.v",
                  ram / "RM_IHPSG13_1P_core_behavioral_bm_bist.v", ram / macro]
        data = gates.read_bytes()
        if gates.suffix == ".gz":
            data = gzip.decompress(data)
        (folder / "gates.v").write_bytes(data)
        command += ["-DFUNCTIONAL", "-DSIM", *models, "gates.v"]
        circuit = dict(netlist_sha256=digest(data), models_sha256=bundle(models))
    else:
        src = chip / "src"
        sources = sorted(p for p in src.glob("*.v") if p.name != macro)
        command += ["-I" + str(src), *sources]
        circuit = dict(rtl_sha256=bundle([*sources, *src.glob("*.vh")]))
    subprocess.run(command + [HERE / "pins.sv"], cwd=folder, check=True)
    return circuit


def programs(tool):
    from mimic.asm import assemble

    sources = [(WIRES / (n + ".pio")).read_text() for n in NAMES]
    assembled = []
    for name, src, count, side in zip(NAMES, sources, (16, 14, 5), (0, 2, 1)):
        p, = assemble(src).values()
        assert (p.wrap_target, p.wrap, len(p.instructions)) == (0, count-1, count)
        assert (p.sideset_size, p.sideset_opt, p.sideset_pindirs) == (side, side == 2, False)
        if tool:
            out = subprocess.check_output([tool, "-o", "hex", WIRES / (name + ".pio")], text=True)
            assert [int(x, 16) for x in out.split()] == list(p.instructions), name
        assembled.append(b"".join(w.to_bytes(2, "little") for w in p.instructions))
    return sources, assembled


def spi(levels, data, half=2):
    """Append one mode-0 frame through the final low half. Caller releases CS."""
    samples = []
    levels.extend([0] * half)
    for octet in data:
        for i in reversed(range(8)):
            pin = ((octet >> i) & 1) << 2
            levels.extend([pin] * half)
            samples.append(len(levels)-1)  # MISO immediately before rising SCK
            levels.extend([pin | 2] * half)
    levels.extend([0] * half)
    return samples


def upload(code, mode, right):
    """Independent cold-start sequence. Reset already set PC, divider and shifts."""
    from mimic import regs as R

    levels = bytearray([1] * (RESET + WARM))

    def write(addr, value, half=2):
        spi(levels, bytes([128 | addr]) + value.to_bytes(4, "little"), half)
        levels.extend([1] * 8)

    write(R.SYSCFG, 1 << R.SYSCFG_HOSTFILT_OFF_LSB, 3)
    write(R.PIO_COMPAT, int(not right and mode == "sticky"))
    for sm, instructions in enumerate((code[int(right)], code[2])):
        write(R.IMEM_PTR, (1 << sm) << 8)
        spi(levels, bytes([128 | R.IMEM_DATA]) + instructions)
        levels.extend([1] * 8)
        # Both machines use GPIO8 for SET/OUT, SM0 has optional
        # side-set on the listener. SM1 marks its override on GPIO10.
        side = 1 if sm else 2 * int(right)
        pin = 8 | (8 << 5) | ((9 + sm) << 10) | (1 << 20) | (1 << 26) | (side << 29)
        ex = ((len(instructions)//2 - 1) << 12) | (int(side == 2) << 30)
        if sm:
            ex |= (1 << 17) | (1 << 18) | (1 << 19)  # sticky, inline, select bit 1
        write(R.sm_reg(sm, R.SM_PINCTRL), pin)
        write(R.sm_reg(sm, R.SM_EXECCTRL), ex)
    if not right:
        write(R.sm_reg(0, R.SM_TXF), 0xA6)
    write(R.sm_reg(1, R.SM_TXF), 3)
    return levels


def stimulus(code, case):
    from mimic import regs as R

    mode = "sticky" if case in ("short", "return") else case
    left, right = (upload(code, mode, b) for b in (False, True))
    right.extend([1] * (len(left) - len(right)))
    for bus, enable in [(left, 1 if mode == "off" else 3), (right, 1)]:
        # Final SCK rising edge + 4 core samples commits CTRL. At a
        # two-clock half period CS rises just before the first PIO step.
        spi(bus, bytes([128 | R.CTRL, enable, enable, 0, 0]))
    assert len(left) == len(right)
    start = len(left)
    reads = []
    tail = bytearray([1] * EXCHANGE)
    for addr in (R.FLEVEL, R.sm_reg(0, R.SM_RXF), R.FLEVEL):
        reads.append([start + i for i in spi(tail, bytes([addr, 0, 0, 0, 0]), 4)])
        tail.extend([1] * 8)
    left.extend(tail)
    right.extend(tail)
    image = [a | (b << 3) | (int(i >= RESET) << 6) for i, (a, b) in enumerate(zip(left, right))]
    if case == "short":
        for i in range(6, 12):
            image[start + i] |= 1 << 7
    if case == "return":
        image[start + 123] |= 1 << 10
    return image, start, reads


def reference(sources, mode):
    import pair

    boards, result = pair.run(*sources[:2], 0xA6, mode, 0, EXCHANGE, False)
    rx = 0xA7 if mode == "sticky" else 0xA6
    assert [s["rx"] for s in result] == [[(rx ^ 255) << 24], [rx << 24]]
    assert [s["level"] for s in result] == [0x110 if mode == "off" else 0x10, 0x110]
    return [bytes(v for v, _ in board.scan) for board in boards]


def readback(trace, reads, side):
    frames = []
    for times in reads:
        bits = "".join(str((trace[t] >> (12+side)) & 1) for t in times)
        raw = int(bits, 2).to_bytes(5, "big")
        frames.append((raw[0], int.from_bytes(raw[1:], "little")))
    return frames


def decode(received):
    """Recover both words without PIO state, readbacks or reference traces."""
    def pulses(pin):
        high = [bool(row & (1 << pin)) for row in received] + [False]
        starts = [i for i, v in enumerate(high) if v and not high[i-1]]
        stops = [i for i, v in enumerate(high) if not v and high[i-1]]
        return list(zip(starts, stops))

    request, clock = pulses(0), pulses(4)
    assert [a for a, b in request] == list(range(3, 115, 14)), request
    assert all(b-a in (3, 9) for a, b in request), request
    assert clock == [(i, i+2) for i in range(122, 170, 6)], clock
    word = sum((b-a == 9) << i for i, (a, b) in enumerate(request))
    reply = sum((received[a+1] >> 3 & 1) << i for i, (a, b) in enumerate(clock))
    return word, reply


def verify(case, image, start, reads, trace, refs):
    assert len(trace) == len(image)
    assert all(v < 1 << 14 for v in trace)
    assert image[start:start+EXCHANGE] and all(x & 127 == 0x49 for x in image[start:start+EXCHANGE])
    # Expected *transmitters*. Shortening one pulse changes only
    # the response. A damaged return bit changes neither transmitter.
    mode = "sticky" if case in ("short", "return") else case
    left = refs[mode][0]
    right = refs["legacy" if case == "short" else mode][1]
    expected = bytes(x | (y << 3) for x, y in zip(left, right))
    driven = bytes(v & 63 for v in trace)
    received = bytes(v >> 6 & 63 for v in trace)
    changes = []
    for t, (source, sink) in enumerate(zip(driven, received)):
        i = t - start
        want = expected[i] if 0 <= i < EXCHANGE else 0
        assert source == want, (case, "output", i, source, want)
        if sink != source:
            changes.append((i, source ^ sink))
    faults = {"short": [(i, 1) for i in range(6, 12)], "return": [(123, 8)]}
    assert changes == faults.get(case, []), (case, "jumper", changes)
    window = slice(start, start+EXCHANGE)
    word, reply = decode(received[window])
    assert word == (0xA7 if case in ("sticky", "return") else 0xA6)
    assert reply == (0x58 if case == "sticky" else 0x59)
    assert (reply == word ^ 255) == (case != "return")

    frames = [readback(trace, reads, side) for side in (0, 1)]
    for side, (got, data) in enumerate(zip(frames, (reply, word))):
        queued = 0x100 if side or case == "off" else 0
        want = [(0xF1, queued + 0x10), (0xF1, data << 24), (0xF0, queued)]
        assert got == want, (case, "MISO", side, got, want)
    return dict(case=case, clocks=len(image), first=start, exchange=EXCHANGE,
                listener=word, reply=reply, spi=frames, faults=changes,
                drive_sha256=digest(driven[window]), receive_sha256=digest(received[window]))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("chip", type=Path)
    parser.add_argument("--gates", type=Path, help="use the routed .v or .v.gz instead of RTL")
    parser.add_argument("--tool", help="also require pioasm to agree on every instruction")
    parser.add_argument("--controls", action="store_true", help="add disabled SM1 and two damaged wires")
    parser.add_argument("--traces", type=Path, help="new directory for input and output samples")
    parser.add_argument("--save", type=Path, help="new JSON receipt")
    args = parser.parse_args()
    if not __debug__:
        parser.error("validation requires Python assertions")
    chip = args.chip.resolve()
    sys.path[:0] = [str(chip / "sw"), str(WIRES)]
    sources, code = programs(args.tool)
    modes = ["legacy", "sticky"] + (["off"] if args.controls else [])
    refs = {mode: reference(sources, mode) for mode in modes}
    cases = modes + (["short", "return"] if args.controls else [])
    scripts = {case: stimulus(code, case) for case in cases}
    a, b = (scripts[name][0] for name in ("legacy", "sticky"))
    diff = [i for i, (x, y) in enumerate(zip(a, b)) if x != y]
    assert len(a) == len(b) and len(diff) == 4 and diff[-1] - diff[0] == 3
    assert all(a[i] ^ b[i] == 4 for i in diff), "only left MOSI may differ"
    if args.traces:
        args.traces.mkdir()
    rows = []
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        circuit = compile_pair(chip, folder, args.gates)
        for case, (image, start, reads) in scripts.items():
            stim = "".join(f"{x:04x}\n" for x in image).encode()
            (folder / "stim.hex").write_bytes(stim)
            result = subprocess.run(["vvp", "image"], cwd=folder, text=True, stdout=subprocess.PIPE)
            if result.returncode or result.stdout.splitlines().count(f"DONE {len(image)}") != 1:
                raise RuntimeError(f"{case} incomplete\n" + result.stdout[-1500:])
            raw = (folder / "trace.hex").read_bytes()
            if args.traces:
                for name, data in [("stim", stim), ("trace", raw)]:
                    (args.traces / f"{case}-{name}.hex").write_bytes(data)
            assert re.fullmatch(rb"(?:[0-3][0-9a-f]{3}\n)+", raw), "unknown or malformed samples"
            trace = [int(x, 16) for x in raw.splitlines()]
            row = verify(case, image, start, reads, trace, refs)
            rows.append(dict(**row, spi_sha256=digest(stim), trace_sha256=digest(raw)))
            print(f"{case:6}  a6 -> {row['listener']:02x} -> {row['reply']:02x}  "
                  f"{len(image)} clocks  {digest(raw)}", flush=True)
    evidence = dict(circuit=circuit, bench_sha256=bundle([HERE / "pins.py", HERE / "pins.sv"]),
                    model_sha256=bundle([WIRES / "pair.py", *(chip / "sw/mimic").glob("*.py")]),
                    programs={n: dict(source_sha256=digest(s.encode()), imem_le=b.hex())
                              for n, s, b in zip(NAMES, sources, code)},
                    pioasm=bool(args.tool), changed_mosi=diff, results=rows)
    if args.save:
        with args.save.open("x") as f:
            print(json.dumps(evidence, indent=2), file=f)
    else:
        print(json.dumps(evidence, sort_keys=True))


if __name__ == "__main__":
    main()
