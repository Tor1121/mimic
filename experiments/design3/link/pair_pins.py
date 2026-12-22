# SPDX-License-Identifier: Apache-2.0
"""Run the two-package report link. Both program loads use ordinary SPI."""
import argparse
import gzip
from hashlib import sha256
from itertools import zip_longest
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
LAB = HERE.parent


def spi(configure):
    """Generate mode-0 levels. Verify all assumed configuration readbacks."""
    from fast_spi import Streams
    from mimic import regs as r
    from mimic.spi import SpiBus

    result = []
    values = {}
    reads = []
    writes = 0

    def exchange(tx, half=4):
        nonlocal writes
        word = tx[0] & 127
        reading = tx[0] < 128
        if reading:
            assert len(tx) == 5 and word in values, (word, tx)
            reads.append(word)
            response = bytes(1) + values[word]
        else:
            if len(tx) == 5:
                values[word] = tx[1:]
            writes += 1
            response = bytes(len(tx))
        result.extend([0] * (half + 1))
        for i, octet in enumerate(tx):
            for b in reversed(range(8)):
                line = ((octet >> b) & 1) << 2
                result.extend([line] * half)
                check = ((2 | ((response[i] >> b) & 1)) << 3) if reading and i else 0
                result.append((line | 2) | check)
                result.extend([line | 2] * (half - 1))
        result.extend([0] * (half + 1))
        result.extend([1] * (half*2 + 2))
        return response

    bus = SpiBus(exchange, lambda n: result.extend([1] * n))
    bus.write(r.SYSCFG, 1 << r.SYSCFG_HOSTFILT_OFF_LSB)
    assert bus.read(r.SYSCFG) == 1 << r.SYSCFG_HOSTFILT_OFF_LSB
    bus.xfer_write = lambda tx: exchange(tx, 2)
    configure(Streams(bus))
    result.extend([1] * 48)
    return result, {"reads": reads, "write_transactions": writes, "setup_clocks": len(result)}


def setup():
    from receive_udp import ReceiveUDP
    from relay import prepare

    tx, sender = spi(prepare)
    rx, receiver = spi(ReceiveUDP)
    script = "".join(f"{a | (b << 5):03x}\n" for a, b in zip_longest(tx, rx, fillvalue=1)).encode()
    return script, dict(sender=sender, receiver=receiver, setup_sha256=sha256(script).hexdigest())


def build(chip, work, gate, latch):
    top, = re.findall(r'^  top_module: +"?(\w+)', (chip / "info.yaml").read_text(), re.M)
    cmd = ["iverilog", "-g2012", "-s", "pair_test", "-DDUT="+top, "-o", "pair"]
    ram = "RM_IHPSG13_1P_1024x16_c2_bm_bist.v"
    kind = "rtl"
    if gate or latch:
        ref = Path(os.environ["PDK_ROOT"]) / "ihp-sg13cmos5l/libs.ref"
        lib = ref / "sg13cmos5l_stdcell/verilog"
        memory = ref / "sg13cmos5l_sram/verilog"
        cmd.extend(["-DFUNCTIONAL", "-DSIM", lib / "sg13cmos5l_udp.v", lib / "sg13cmos5l_stdcell.v",
                    memory / "RM_IHPSG13_1P_core_behavioral_bm_bist.v", memory / ram])
    if gate:
        data = gate.read_bytes()
        if gate.suffix == ".gz":
            data = gzip.decompress(data)
        (work / "gates.v").write_bytes(data)
        cmd.append("gates.v")
        kind = sha256(data).hexdigest()
    else:
        if latch:
            cmd.extend(["-DMIMIC_IHP_CELLS", "-DMIMIC_SRAM_MACRO"])
            kind = "latch+macro"
        cmd.append("-I" + str(chip / "src"))
        cmd.extend(sorted(p for p in (chip / "src").glob("*.v") if p.name != ram))
    subprocess.run(cmd + [HERE / "pair.sv"], cwd=work, check=True)
    return kind


def exchange(work, choose, damage=False, trace_path=None):
    from bench import Probe
    from mimic import peers_usb as usb
    from reverse_trial import ReverseTrial
    from traffic import _bursts

    args = ["vvp", "-i", "pair"] + (["+damage"] if damage else [])
    trace, receipt = bytearray(), {}
    with subprocess.Popen(args, cwd=work, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True, bufsize=1) as sim:
        try:
            for line in sim.stdout:
                if line.startswith("ARMED "):
                    receipt["armed"] = int(line.split()[1])
                    data = bytes(choose())
                    if len(data) != 8:
                        raise ValueError("expected eight bytes")
                    probe = Probe(data)
                    peer = ReverseTrial(data, mode="payload" if damage else "good", raw=b"")
                elif line.startswith("P "):
                    tag, i, toe, tx, roe, rx, rd = line.split()
                    assert int(i) * 7 == len(trace)
                    toe, tx, roe, rx, rd = [int(a, 16) for a in (toe, tx, roe, rx, rd)]
                    t_in = probe.sample(toe, tx)
                    r_in = 8 if int(i) < 548 else peer.pads(rx, roe)
                    assert r_in < 16 and t_in < 16
                    trace.extend([toe, tx, roe, rx, rd, t_in, r_in])
                    print(f"{(r_in<<4)|t_in:02x}", file=sim.stdin, flush=True)
                elif line.startswith("DONE "):
                    receipt["clocks"] = int(line.split()[1])
                elif "FATAL" in line:
                    raise AssertionError(line.strip())
        finally:
            if not sim.poll() and "clocks" not in receipt:
                sim.terminate()
    assert sim.returncode == 0 and receipt["clocks"] - receipt["armed"] == 6448, receipt
    assert len(trace) == 6448 * 7 and probe.check(data)
    assert peer.peer.done and not peer.peer.babble and len(peer.wire) == 5900
    timings = list(peer.peer.turnaround)
    assert all(2 <= delay <= 7.5 for delay in timings)
    replies = [kind for kind, packet in peer.responses]
    assert replies == ["nak", "nak", "nak" if damage else "data", "nak"]
    spans = list(_bursts(peer.wire))
    assert len(spans) == len(timings) == 4
    for (start, end), (kind, packet) in zip(spans, peer.responses):
        samples = [4 + lo + 2*hi for lo, hi in usb.symbols(packet) for _ in range(4)]
        assert list(peer.wire[start:end]) == [6]*(3 if kind == "data" else 2) + samples
    # The connector itself is checked on every clock including idle.
    differences = [t for t in range(6448) if trace[7*t+4] != ((trace[7*t] & trace[7*t+1]) >> 4 & 1)]
    assert (4 <= len(differences) <= 5) if damage else not differences, differences
    if trace_path:
        trace_path.write_bytes(trace)
    receipt.update(report=data.hex(), frame_hex=probe.raw[8:].hex(),
                   tx_ack_k=probe.ack_start, tx_usb_release=probe.usb_end,
                   tx_network=[probe.ether_start, probe.ether_end],
                   overlap=probe.usb_end-probe.ether_start,
                   rx_replies=replies, rx_response_clocks=[[a+548, b+548] for a, b in spans],
                   rx_turnaround_bits=timings, corrupt_clocks=differences,
                   trace_sha256=sha256(trace).hexdigest())
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chip", type=Path)
    parser.add_argument("reports", nargs="*", help="16 hex digits, - for live input, bad- for link damage")
    parser.add_argument("--traces", type=Path, help="new directory for raw pin traces")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--latch", action="store_true")
    mode.add_argument("--gates", type=Path)
    args = parser.parse_args()
    chip = args.chip.resolve()
    sys.path[:0] = [str(chip/p) for p in ("sw", "sw/tests")] + [
        str(LAB/"report"), str(LAB/"overlap"), str(LAB.parents[1])]
    image, ids = setup()
    if args.traces:
        args.traces.mkdir()
        (args.traces / "setup.hex").write_bytes(image)
    with TemporaryDirectory() as d:
        work = Path(d)
        (work / "setup.hex").write_bytes(image)
        kind = build(chip, work, args.gates, args.latch)
        for i, arg in enumerate(args.reports or ["7fc3ff018000a601"]):
            def choose():
                text = input("Armed. Enter 16 hex digits > ") if arg == "-" else arg.removeprefix("bad-")
                return bytes.fromhex(text)
            trace = (args.traces / f"{i}.bin") if args.traces else None
            row = exchange(work, choose, arg.startswith("bad-"), trace)
            assert row["armed"] == len(image)//4 + 128
            print(json.dumps(dict(circuit=kind, **ids, **row), sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
