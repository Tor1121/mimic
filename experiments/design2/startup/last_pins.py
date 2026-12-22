"""Read the saved CRC bit after the unit has already been used again."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import readback
from check import monitor

HERE = Path(__file__).resolve().parent


def stimulus(work, clock):
    from eth_10base_t import edges
    from last_read import SavedEthernet
    from mimic import isa, regs as R
    from mimic.spi import SpiBus
    from mimic.store import StoreHost
    from test_ethernet_store_rx import RD, TD, RX, TX, packet

    pc = R.sm_reg(0, R.SM_ADDR)
    bit = R.sm_reg(0, R.SM_DBG_OSR)
    values = {pc: 0, R.IRQ: 0, R.CRC_REG: 0xffffffff}
    masks = {pc: 0xfffffffe, bit: 1}
    words, trace, addresses = [], [], []

    def exchange(tx):
        addr = tx[0]
        addresses.append(addr)
        if addr & 128:
            data, mask = 0, 0
        else:
            data = words.pop(0) if addr == R.STORE_DATA else values[addr]
            mask = masks.get(addr, 0xffffffff)
        rx = data.to_bytes(4, "little")
        trace.append(f"spi({len(tx)*8}, 40'h{tx.hex()}, 32'h{rx.hex()}, "
                     f"32'h{mask.to_bytes(4, 'little').hex()});")
        return b"\0" + rx

    host = StoreHost(SpiBus(exchange))
    if clock == 48:
        values[R.MRX_CLOCK] = 2
        host.manchester_rx_clock(48, follow=True)
    port = SavedEthernet(host, TX, RX, TD, RD, pulse_log2=None)
    old_ptr = 0
    for i, (count, good) in enumerate([(65, True), (64, True), (65, False)]):
        trace.append(f"start_packet({old_ptr});")
        port.listen()
        raw = packet(count)
        if not good:
            raw = raw[:-1] + bytes([raw[-1] ^ 1])
        last = 0
        for ns, level in edges(raw, start=2000.3, ppm=100, jitter=5, seed=1):
            now = round(ns * 1000)
            trace.append(f"#{now-last} line = {level};")
            last = now
        trace.append("#5000000;")
        if i != 1:
            for active in (1, 0):
                host.sm_exec(0, isa.encode_set(isa.SET_PINS, active))
            host.crc_value()  # require a different result in the CRC unit itself

        values[bit] = int(good)
        values[R.sm_reg(0, R.SM_DBG_X)] = port.ROOM - 8 * count
        values[R.STREAM_RX] = (1 << 31) | (761 << 16) | 34
        words[:] = [int.from_bytes(raw[j:j+2], "little") for j in range(0, 64, 2)]
        if count == 65:
            words.append(raw[-1] << 8)
        trace.append("poll_start = transfers;")
        before = len(addresses)
        if port.poll_raw() != (raw, good) or words:
            raise ValueError("wrong packet or missing reads")
        poll = addresses[before:]
        old_ptr = (count + 1) // 2
        if len(poll) != 7 + old_ptr or poll.count(bit) != 1 or poll.count(R.STORE_DATA) != old_ptr:
            raise ValueError("unnecessary SPI traffic")
        trace.append(f"end_packet({count}, {int(good)});")
    (work / "requests.vh").write_text("\n".join(trace) + "\n")


def run(chip, netlist, clock, work):
    sys.path[:0] = [str(chip / "sw"), str(chip / "sw/tests")]
    pdk = Path(os.environ["PDK_ROOT"]) / "ihp-sg13cmos5l/libs.ref"
    mem = pdk / "sg13cmos5l_sram/verilog"
    cells = pdk / "sg13cmos5l_stdcell/verilog"
    if netlist:
        if len(monitor(netlist.read_text(), work)) != 5534:
            raise ValueError("missing gate state")
        files = [cells / "sg13cmos5l_udp.v", cells / "sg13cmos5l_stdcell.v", netlist]
    else:
        files = readback.rtl(chip, work)
    stimulus(work, clock)
    for name, path in (("Netlist", netlist), ("Commands", work / "requests.vh")):
        print(name, hashlib.sha256(path.read_bytes()).hexdigest() if path else "RTL", flush=True)
    subprocess.run(["iverilog", "-g2012", "-DFUNCTIONAL", "-DSIM", "-s", "saved_crc",
                    "-Psaved_crc.HALF=" + str(round(500000 / clock)), "-o", "image", *files,
                    mem / "RM_IHPSG13_1P_core_behavioral_bm_bist.v",
                    mem / "RM_IHPSG13_1P_1024x16_c2_bm_bist.v", HERE / "last_pins.sv"],
                   cwd=work, check=True)
    for mode in ("pin", "state", "normal"):
        p = subprocess.run(["vvp", "image", "+" + mode], cwd=work, text=True,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        print(p.stdout.rstrip(), flush=True)
        if mode == "normal":
            if p.returncode or "PASS saved bit" not in p.stdout:
                raise RuntimeError("packet read failed")
        elif p.returncode == 0 or f"unknown {mode} after rise 150" not in p.stdout:
            raise RuntimeError("missed an unknown between clock edges")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chip", type=Path)
    parser.add_argument("netlist", type=Path, nargs="?")
    parser.add_argument("--clock", type=int, choices=(40, 48), default=48)
    args = parser.parse_args()
    with TemporaryDirectory() as d:
        run(args.chip.resolve(), args.netlist.resolve() if args.netlist else None, args.clock, Path(d))
