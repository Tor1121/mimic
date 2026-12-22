"""An SPI-only check of mode selection, damaged data and recovery on live receive windows."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from lengths import bad_frame, frame

HERE = Path(__file__).resolve().parent
STARTUP = HERE.parent / "startup"
sys.path.insert(0, str(STARTUP))
# Expected values on the wire, independent of which writes actually happen.
READBACK = (0, 2, 2, 2, 2, 0, 1, 1, 1, 1, 0, 2, 2, 2, 2, 0)


def run_frames(host, send, start=lambda: None, finish=lambda n, good: None, *, overlap=False):
    from last_read import SavedEthernet
    from mimic import regs as R
    from test_ethernet_store_rx import RD, RX, TD, TX

    def mode(want):
        if host.bus.read(R.MRX_CLOCK) != want:
            raise ValueError("Wrong receive setting")

    def disable():
        host.coder_config(nrzi=False, stuff=0)
        host.manchester_rx_clock(40)  # Read back zero. No frame at this setting.

    mode(0)
    host.manchester_rx_clock(48, follow=True)
    port = SavedEthernet(host, TX, RX, TD, RD, pulse_log2=None)
    result = []
    for index, (code, raw, good) in enumerate(((2, bad_frame(frame(65)), False),
                                               (1, frame(65), True), (2, frame(64), True))):
        if index:
            disable()
            host.manchester_rx_clock(48, follow=code == 2)
            host.coder_config(nrzi=False, stuff=0, pair=RD, manchester=True)
        start()
        port.listen()

        def reject_changes():
            for other in sorted({0, 1, 2} - {code}):
                host.bus.write(R.MRX_CLOCK, other)
                mode(code)

        if overlap:
            send(raw, reject_changes)
        else:
            reject_changes()
            send(raw)
        if port.poll_raw() != (raw, good):
            raise ValueError("Wrong bytes or verdict")
        finish(len(raw), good)
        mode(code)
        result.append((len(raw), good))
    disable()
    return result


def stimulus(work):
    from eth_10base_t import edges
    from mimic import regs as R
    from mimic.spi import SpiBus
    from mimic.store import StoreHost

    bit, pc = R.sm_reg(0, R.SM_DBG_OSR), R.sm_reg(0, R.SM_ADDR)
    lines, words, settings = [], [], list(READBACK)
    values = {pc: 0, R.IRQ: 0, R.STREAM_RX: (1 << 31) | (761 << 16) | 34}
    pointer = 0
    packets = iter(((65, False), (65, True), (64, True)))

    def transact(tx):
        reg = tx[0]
        if reg & 128:
            data, mask = 0, 0
        else:
            if reg == R.STORE_DATA:
                data = words.pop(0)
            elif reg == R.MRX_CLOCK:
                data = settings.pop(0)
            else:
                data = values[reg]
            mask = {pc: 0xfffffffe, bit: 1}.get(reg, 0xffffffff)
        reply = data.to_bytes(4, "little")
        lines.append(f"spi({8*len(tx)}, 40'h{tx.hex()}, 32'h{reply.hex()}, "
                     f"32'h{mask.to_bytes(4, 'little').hex()});")
        return b"\0" + reply

    def start():
        lines.append(f"start_packet({pointer});")

    def send(raw, reject):
        length, good = next(packets)
        if len(raw) != length or words:
            raise ValueError("Lost packet boundary")
        values[bit] = int(good)
        values[R.sm_reg(0, R.SM_DBG_X)] = 1518*8 - 8*length
        # Full words are little endian. A last odd byte is at the top.
        words.extend(int.from_bytes(raw[k:k+2], "little") for k in range(0, 64, 2))
        if length == 65:
            words.append(raw[-1] << 8)
        # Drive the Ethernet line and the four SPI transfers independently.
        # A 65-byte frame takes over 58 microseconds including its preamble.
        lines.append("fork begin #10000000;")
        before = len(lines)
        reject()
        if len(lines) != before + 4:
            raise ValueError("Expected two write/read pairs during the frame")
        lines.append("end begin")
        last = 0
        for t, v in edges(raw, start=503.7 + (length % 32)*.75, ppm=(-100, 0, 100)[length % 3],
                          jitter=3.5, seed=length):
            now = round(t*1000)
            lines.append(f"#{now-last} line = {v};")
            last = now
        lines.append("end join #5000000; poll_start = transfers;")

    def finish(length, good):
        nonlocal pointer
        if words:
            raise ValueError("Missing read")
        pointer = (length + 1) // 2
        lines.append(f"end_packet({length}, {int(good)});")

    frames = run_frames(StoreHost(SpiBus(transact)), send, start, finish, overlap=True)
    if next(packets, None) or settings:
        raise ValueError("Missing packet or readback")
    commands = ("\n".join(lines) + "\n").encode()
    (work / "requests.vh").write_bytes(commands)
    return dict(commands_sha256=sha256(commands).hexdigest(), packets=frames, readback=READBACK,
                transfers=sum(s.startswith("spi(") for s in lines))


def check(chip, netlist, work):
    import gzip
    import os
    import re
    import subprocess
    from check import monitor
    from readback import rtl

    sys.path[:0] = [str(chip / d) for d in ("sw", "sw/tests")]
    result = stimulus(work)
    ref = Path(os.environ["PDK_ROOT"]) / "ihp-sg13cmos5l/libs.ref"
    mem, std = (ref / ("sg13cmos5l_" + k) / "verilog" for k in ("sram", "stdcell"))
    if netlist:
        data = netlist.read_bytes()
        if netlist.suffix == ".gz":
            data = gzip.decompress(data)
        (work / "netlist.v").write_bytes(data)
        count = len(monitor(data.decode(), work))
        if count != 5534:
            raise ValueError("Missing gate state")
        result["nl"] = sha256(data).hexdigest()
        inputs = [std / "sg13cmos5l_udp.v", std / "sg13cmos5l_stdcell.v", "netlist.v"]
    else:
        result["nl"], count = "rtl", 60
        inputs = rtl(chip, work)
    subprocess.run(["iverilog", "-g2012", "-DFUNCTIONAL", "-DSIM", "-s", "saved_crc",
                    "-o", "image", *inputs, mem / "RM_IHPSG13_1P_core_behavioral_bm_bist.v",
                    mem / "RM_IHPSG13_1P_1024x16_c2_bm_bist.v", STARTUP / "last_pins.sv"],
                   cwd=work, check=True)
    for mode in ("pin", "state", "normal"):
        run = subprocess.run(["vvp", "image", "+" + mode], cwd=work, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if mode != "normal":
            if not run.returncode or f"unknown {mode} after rise 150" not in run.stdout:
                raise RuntimeError("Missed the injected X\n" + run.stdout[-512:])
            continue
        replies = re.findall(r"^PACKET bytes=(\d+) ok=(\d+) poll=(\d+) writes=34 reads=(\d+)$", run.stdout, re.M)
        want = [("65", "0", "40", "35"), ("65", "1", "40", "35"), ("64", "1", "39", "34")]
        passed = re.findall(r"^PASS saved bit rises=(\d+) transfers=(\d+) state=(\d+)$", run.stdout, re.M)
        if run.returncode or replies != want or len(passed) != 1 or "ERROR" in run.stdout:
            raise RuntimeError("Incorrect pin run\n" + run.stdout[-512:])
        clocks, transfers, state = map(int, passed[0])
        if transfers != result["transfers"] or state != count:
            raise ValueError("Missing transfers or state")
        result.update(clocks=clocks, state=state, injected_x=["pin", "state"])
    return result


if __name__ == "__main__":
    import argparse
    from tempfile import TemporaryDirectory

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("--gates", type=Path)
    args = p.parse_args()
    with TemporaryDirectory() as d:
        print(json.dumps(check(args.chip.resolve(), args.gates, Path(d)), sort_keys=True))
