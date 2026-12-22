"""Replay the whole 65-byte poll against the SRAM macro and the chip's pins."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from check import monitor

HERE = Path(__file__).resolve().parent


def traffic(work, legacy, clock):
    from eth_10base_t import edges
    from guarded import GuardedEthernet
    from mimic import regs as R
    from mimic.drivers.ethernet import StoreEthernet
    from mimic.spi import SpiBus
    from mimic.store import StoreHost
    from test_ethernet_store_rx import RD, RX, TD, TX, packet

    driver = StoreEthernet if legacy else GuardedEthernet
    # Independently predict all SPI reads from the bytes sent on the line.
    raw = packet(65)
    words = [int.from_bytes(raw[i:i+2], "little") for i in range(0, 64, 2)]
    words += [raw[-1] << 8, 1 << 14]
    end = 34 if legacy else 35
    pc = R.sm_reg(0, R.SM_ADDR)
    expected = {R.STREAM_RX: (1 << 31) | (driver.WORDS << 16) | end,
                R.IRQ: 0, pc: 0, R.sm_reg(0, R.SM_DBG_X): driver.ROOM - 520}
    commands = []

    def exchange(tx):
        addr = tx[0]
        if addr & 128:
            data = mask = bytes(4)
        else:
            value = words.pop(0) if addr == R.STORE_DATA else expected[addr]
            data = value.to_bytes(4, "little")
            # The idle loop alternates between PC 0 and 1.
            mask = (0xfffffffe if addr == pc else 0xffffffff).to_bytes(4, "little")
        commands.append(f"transfer({len(tx)*8}, 40'h{tx.hex()}, 32'h{data.hex()}, 32'h{mask.hex()});")
        return bytes(1) + data

    host = StoreHost(SpiBus(exchange))
    if clock == 48:
        expected[R.MRX_CLOCK] = 2
        host.manchester_rx_clock(48, follow=True)
    port = driver(host, TX, RX, TD, RD, pulse_log2=None)
    port.listen()
    last = 0
    for ns, level in edges(raw, start=2000.3, ppm=100, jitter=5, seed=1):
        now = round(ns * 1000)
        commands.append(f"#{now - last} line = {level};")
        last = now
    commands.append("#5000000;")
    if port.poll_raw() != (raw, True) or words:
        raise RuntimeError("poll did not read the entire packet and CRC verdict")
    (work / ("legacy.vh" if legacy else "guard.vh")).write_text("\n".join(commands) + "\n")


def rtl(root, work):
    files, = re.findall(r"^PROJECT_SOURCES = (.+)$", (root / "test/Makefile").read_text(), re.M)
    sources = [root / "src" / f for f in files.split()]
    top = sources[0].stem
    (work / "connections.vh").write_text(
        f"{top} chip(.clk(clk), .rst_n(rst_n), .ena(ena), .ui_in(ui), .uio_in(pads),\n"
        " .uo_out(outputs), .uio_out(drive), .uio_oe(enable));\n"
        "wire [59:0] saved = {chip.u_core.u_store.ahead_q, chip.u_spi.rword,\n"
        "                     chip.u_spi.tx_shift, chip.u_spi.rd_q};\n")
    return ["-DRTL", "-DMIMIC_SRAM_MACRO", "-I" + str(root / "src"), *sources]


def run(root, netlist, work, clock, prepare):
    sys.path[:0] = [str(root / d) for d in ("sw", "sw/tests")]
    print("MHz", clock, flush=True)
    pdk = Path(os.environ["PDK_ROOT"]) / "ihp-sg13cmos5l/libs.ref"
    memory = pdk / "sg13cmos5l_sram/verilog"
    if netlist is not None:
        print("Netlist", hashlib.sha256(netlist.read_bytes()).hexdigest(), flush=True)
        monitor(netlist.read_text(), work)
        cells = pdk / "sg13cmos5l_stdcell/verilog"
        sources = [cells / "sg13cmos5l_udp.v", cells / "sg13cmos5l_stdcell.v", netlist]
    else:
        sources = rtl(root, work)
    sources.extend([memory / "RM_IHPSG13_1P_core_behavioral_bm_bist.v",
                    memory / "RM_IHPSG13_1P_1024x16_c2_bm_bist.v", HERE / "readback.sv"])
    for legacy in (True, False):
        traffic(work, legacy, clock)
    modes = [("+legacy", "CONTROL word=34"), ("+guard", "PASS poll")]
    if prepare:
        prepare(work, clock)
        sources.append("-DINITIALIZE")
        modes = [("+init", "PASS initialized")]
    subprocess.run(["iverilog", "-g2012", "-DFUNCTIONAL", "-DSIM", "-s", "readback",
                    "-Preadback.HALF=" + str(round(500000 / clock)), "-o", "image", *sources],
                   cwd=work, check=True)
    for mode, key in modes:
        result = subprocess.run(["vvp", "image", mode], cwd=work, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        print(result.stdout, flush=True)
        if result.returncode or result.stdout.count(key) != 1:
            raise RuntimeError("read-ahead check failed " + mode)


def main(prepare=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("netlist", type=Path, nargs="?", help="Omit for RTL.")
    ap.add_argument("--clock", type=int, choices=(40, 48), default=48)
    args = ap.parse_args()
    with TemporaryDirectory() as tmp:
        run(args.root.resolve(), args.netlist.resolve() if args.netlist else None,
            Path(tmp), args.clock, prepare)


if __name__ == "__main__":
    main()
