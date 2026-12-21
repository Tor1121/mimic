"""Run the fully driven 48 MHz gate test on a candidate netlist."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent


def monitor(text, work):
    top, = re.findall(r"^module (\w+)\s*\(", text, re.M)
    # Use the ports of every sequential library cell, independent of
    # which of its internal nets the synthesizer chose to name.
    cells = re.findall(r"^\s*(sg13\w+)\s+(\S+)\s+\(([^;]+)\);", text, re.M)
    stored = [(kind, name) for kind, name, ports in cells if ".Q(" in ports]
    if not stored or len(stored) != text.count(".Q("):
        raise ValueError("unrecognized storage cells")
    if {kind.split("_")[1] for kind, _ in stored} != {"dfrbpq", "dlhrq"}:
        raise ValueError("unexpected sequential library")
    with (work / "connections.vh").open("w") as out:
        print(f"{top} chip(.clk(clk), .rst_n(rst_n), .ena(ena), .ui_in(ui), .uio_in(pads),",
              ".uo_out(outputs), .uio_out(drive), .uio_oe(enable));", file=out)
        print(f"wire [{len(stored)-1}:0] saved;", file=out)
        for k, (_, name) in enumerate(stored):
            print(f"assign saved[{k}] = chip.{name} .Q;", file=out)
    return stored


def traffic(root, work):
    sys.path[:0] = [str(root / sub) for sub in ("sw", "sw/tests")]
    from mimic import regs as R
    from mimic.drivers.ethernet import StoreEthernet
    from mimic.spi import SpiBus
    from mimic.store import StoreHost
    from test_ethernet_store_rx import RX, TX, packet
    from eth_10base_t import edges

    commands = []
    expected = {R.MRX_CLOCK: 2, R.STREAM_RX: 0x82f90000}

    def transaction(tx):
        data = bytes(4) if tx[0] & 128 else expected[tx[0]].to_bytes(4, "little")
        commands.append(f"exchange({8*len(tx)}, 40'h{tx.hex()}, 32'h{data.hex()});")
        return bytes(1) + data

    h = StoreHost(SpiBus(transaction))
    h.manchester_rx_clock(48, follow=True)
    port = StoreEthernet(h, TX, RX, 4, 6, pulse_log2=None)
    port.listen()
    h.bus.read(R.MRX_CLOCK)
    h.bus.read(R.STREAM_RX)
    raw = packet(64)
    last = 0
    for ns, level in edges(raw, start=2000.3, ppm=100, jitter=5, seed=1):
        stamp = round(ns * 1000)
        commands.append(f"#{stamp - last} line = {level};")
        last = stamp
    commands.append("#5000000;")
    expected[R.STREAM_RX] += 34  # 32 data words, the tail and the CRC flag
    h.bus.read(R.STREAM_RX)
    h.bus.write(R.STREAM_RX, 0)
    h.bus.write(R.STORE_PTR, 0)
    for i in range(0, len(raw), 2):
        expected[R.STORE_DATA] = int.from_bytes(raw[i:i+2], "little")
        h.bus.read(R.STORE_DATA)
    (work / "traffic.vh").write_text("\n".join(commands) + "\n")


def run(root, netlist, work):
    pdk = Path(os.environ["PDK_ROOT"]) / "ihp-sg13cmos5l/libs.ref"
    cells = pdk / "sg13cmos5l_stdcell/verilog"
    memory = pdk / "sg13cmos5l_sram/verilog"
    sources = [cells / "sg13cmos5l_udp.v", cells / "sg13cmos5l_stdcell.v",
               memory / "RM_IHPSG13_1P_core_behavioral_bm_bist.v",
               memory / "RM_IHPSG13_1P_1024x16_c2_bm_bist.v", netlist, HERE / "receive.sv"]
    text = netlist.read_text()
    print("Netlist", hashlib.sha256(netlist.read_bytes()).hexdigest(), flush=True)
    state = monitor(text, work)
    traffic(root, work)
    subprocess.run(["iverilog", "-g2012", "-DFUNCTIONAL", "-DSIM", "-s", "receive_check",
                    "-o", "image", *sources], cwd=work, check=True)
    for arg in ("+history", "+broken", "+low", "+high"):
        result = subprocess.run(["vvp", "image", arg], cwd=work, text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        print(result.stdout, flush=True)
        for index in re.findall("unknown state bit (\\d+)", result.stdout)[:8]:
            print("cell", index, state[int(index)])
        if arg == "+broken":
            if result.returncode == 0 or "state at rise 150" not in result.stdout:
                raise RuntimeError("missed the injected X")
        elif result.returncode or ("CONTROL floating" if arg == "+history" else "PASS 48") not in result.stdout:
            raise RuntimeError("gate test failed " + arg)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("netlist", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        run(args.candidate.resolve(), args.netlist.resolve(), Path(tmp))
