# SPDX-License-Identifier: Apache-2.0
"""A relay and a three-input recorder wired together, including the SPI readout."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
from struct import iter_unpack
import subprocess
import sys

from mimic import regs as R
from mimic.store import StoreHost

from capture import arm, unpack, DEPTH
from decode import decode, expect
from replay import end

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "report"), str(HERE.parents[2])]
from bench import Probe
from relay import prepare
from experiments.design2.startup.clear import clear_at_power_on

RESET, ACTIVE, WATCH = 128+9, 512, 8192
IDLE = RESET | ACTIVE
EXCHANGE = 4032


class Cable:
    """Make pin waveforms before running. Check each setup read against real MISO."""
    def __init__(self):
        self.pins, self.reads, self.last = [], [], {}

    def idle(self, cycles=1):
        self.pins.extend([1]*cycles)

    def tx(self, data, half):
        self.pins.extend([0]*8)
        first = len(self.pins) + half
        for byte in data:
            for pos in reversed(range(8)):
                pin = ((byte >> pos) & 1) << 2
                self.pins.extend([pin]*half + [pin | 2]*half)
        self.pins.extend([0]*6)
        self.idle(10)
        return first

    def write(self, addr, data):
        size = 2 if addr == R.IMEM_DATA else 4
        self.last[addr] = data
        self.tx(bytes([128 | addr])+data.to_bytes(size, "little"), 3)

    def read(self, addr, count=1, actual=False):
        start = self.tx(bytes([addr])+bytes(count*4), 4)
        value = None
        if not actual:
            if addr == R.STREAM_RX:
                # A completed power-on clear ends at 512 and then 0.
                ptr = self.last[addr] >> 16 & 1023
                value = ptr*65537
            else:
                value = self.last[addr]
        self.reads.append((start, addr, count, value))
        return value

    def results(self, miso):
        replies = {}
        for start, addr, count, expected in self.reads:
            # Skip the status byte. Sample each bit at rising SCK.
            bits = miso[start+64:start+64+count*256:8]
            expect(len(bits) == count*32, "short SPI transaction")
            response = bytes(sum((bits[i+j] >> 3 & 1) << (7-j) for j in range(8))
                             for i in range(0, len(bits), 8))
            words = [w for w, in iter_unpack("<I", response)]
            if expected is not None:
                expect(words == [expected], f"setup register {addr:02x} got {words}, expected {expected}")
            else:
                expect(addr not in replies, "duplicate read")
                replies[addr] = words
        return replies


def boot(install=arm):
    send, receive = Cable(), Cable()
    a, b = StoreHost(send), StoreHost(receive)
    clear_at_power_on(a)
    prepare(a)
    install(b)
    # Both final enable commands end together. The first instruction
    # executes 5 core cycles after the final SPI rising edge.
    total = max(len(send.pins), len(receive.pins))
    for h in (send, receive):
        n = total - len(h.pins) + 128
        h.pins = [1]*n + h.pins
        h.reads = [(i+n, *args) for i, *args in h.reads]
    return send, receive


def drive(send, receive, report, delay, corrupt, flip=4):
    expect(delay >= 5160 and len(report) == 8, "short holdoff or report")
    start = len(send.pins)
    watch = start + delay
    probe = Probe(report)
    response = 6 + len(probe.token) - 4 + probe.gap
    receive.idle(delay + EXCHANGE)
    receive.read(R.IRQ, actual=True)
    receive.write(R.CTRL, 0)
    receive.idle(16)
    receive.write(R.STREAM_RX, 0)
    receive.read(R.FDEBUG, actual=True)
    receive.read(R.sm_reg(1, R.SM_DBG_Y), actual=True)
    receive.write(R.STORE_PTR, 0)
    receive.read(R.STORE_DATA, 1024, actual=True)
    send.idle(len(receive.pins) - len(send.pins))
    seq = [(IDLE & ~63 if j >= 96 else RESET & ~63) | a | b << 3
           for j, (a, b) in enumerate(zip(send.pins, receive.pins, strict=True))]
    for i in range(EXCHANGE):
        k = i-response
        sym = probe.answer[k] if 0 <= k < len(probe.answer) else 2
        change = flip if corrupt is not None and corrupt[0] <= i < corrupt[1] else 0
        seq[watch+i] = (ACTIVE | 9 | (sym << 6) | ((i < 4) << 8) | WATCH |
                        ((change & 7) << 10) | ((change & 8) << 11))
    expect(all(w == IDLE for w in seq[start:watch]), "host active during holdoff")
    return seq, watch


def wire_trace(seq, watch, raw, report, quad=False):
    probe = Probe(report)
    n = len(seq)
    oe, out, fixed, passive, _, answer, cable = (raw[i::7] for i in range(7))
    expect(len(raw) == 7*n, "wrong trace length")
    expect(not any(o & (15 if quad else 255) for o in passive[96:]), "recorder drove a probe")
    if quad:
        expect(all(o == 240 for o in passive[watch:]), "missing feedback connection")
    expect(not any(oe[96:watch]+oe[watch+EXCHANGE:]), "transmitter drove outside challenge")
    expect(all((o & ~8) == 0 for o in fixed[watch:watch+EXCHANGE]), "unexpected output")
    for j in range(watch, watch+EXCHANGE):
        w = seq[j]
        expect((w & 63) == 9 and w & WATCH, "SPI during exchange")
        pads = probe.sample(oe[j], out[j])
        expect(w >> 8 & 1 == pads & 1, "request")
        usb = out[j] >> 2 & 3 if oe[j] & 12 else w >> 6 & 3
        expect(usb == (pads >> 2), f"USB peer phase at {j-watch}")
        net = (oe[j] & out[j] & (48 if quad else 16)) >> 2
        flip = (w >> 10 & 7) | (w >> 11 & 8)
        expect(cable[j] == ((usb | net) ^ flip), "wire mismatch")
    expect(probe.check(report), "source sent a different report")
    expect(all(v == 2 for v in cable[:watch]+cable[watch+EXCHANGE:]), "extra wire traffic")
    return fixed, answer, cable, probe.ether_start + 1


def output(send, receive, seq, watch, raw, report, delay, corrupt):
    fixed, answer, cable, frame = wire_trace(seq, watch, raw, report)
    expect(not send.results(fixed), "unexpected sender read")
    replies = receive.results(answer)
    # Use ONLY these SPI responses to reconstruct both protocols.
    expect(replies[R.IRQ] == [7], "unfinished")
    expect(replies[R.FDEBUG] == [2 << R.FDEBUG_TXSTALL_LSB], "capture stalled")
    cursor = 1023 - replies[R.sm_reg(1, R.SM_DBG_Y)][0]
    samples = bytes(unpack(cursor, replies[R.STORE_DATA]))
    try:
        result = decode(samples)
    except ValueError as err:
        if corrupt is None or str(err) != "Ethernet FCS":
            raise
        result = {"rejected": str(err)}
    else:
        expect(corrupt is None, "missed bad frame")
        expect(result["usb"]["report"] == report.hex(), "wrong report")
    # Independently compare the *entire* ring against the three wires
    # at the predicted freeze instant, including all pre-trigger idle.
    origin = watch-delay-14
    high = [i for i in range(watch, watch+EXCHANGE) if cable[i] & 4]
    last = max(i for i in high if (i-high[0])%2 == 0)
    edge, pos = end(last-origin+37)
    offset = origin+edge-DEPTH
    expect(cursor == pos, f"SPI cursor {cursor}, expected {pos}")
    expect(cable[offset:offset+DEPTH] == samples, "history mismatch")
    if corrupt is None:
        expect(result["ethernet"]["frame"][0] == frame+watch-offset, "frame alignment")
    facts = dict(clocks=len(seq), boot=watch-delay, holdoff=delay, cursor=cursor,
                 history_start=offset-watch, recording=sha256(samples).hexdigest(),
                 result=result)
    return facts, samples, frame


def trace(data, n):
    body, marker, tail = data.rpartition(b"DONE ")
    expect(marker and tail == (str(n)+"\n").encode(), "simulation did not finish")
    expect(len(body) == 15*n and body[14::15] == b"\n"*n, "malformed pin trace")
    return bytes.fromhex(body.decode("ascii"))


def run(sim, folder, report, delay, corrupt=None, replay=None):
    send, receive = boot()
    seq, watch = drive(send, receive, report, delay, corrupt)
    inputs = "".join(f"{w:04x}\n" for w in seq).encode()
    folder.mkdir()
    (folder/"stim.hex").write_bytes(inputs)
    if replay is None:
        proc = subprocess.run([sim], input=inputs, stdout=subprocess.PIPE, check=True)
        data = proc.stdout
    else:
        data = Path(replay).read_bytes()
    (folder/"trace").write_bytes(data)
    raw = trace(data, len(seq))
    facts, samples, frame = output(send, receive, seq, watch, raw, report, delay, corrupt)
    facts.update(input_sha256=sha256(inputs).hexdigest(), trace_sha256=sha256(data).hexdigest())
    (folder/"capture.raw").write_bytes(samples)
    (folder/"receipt.json").write_text(json.dumps(facts, indent=2)+"\n")
    return facts, frame


def main():
    if not __debug__:
        raise SystemExit("Peer assertions must be enabled")
    p = ArgumentParser(description=__doc__)
    p.add_argument("sim", type=Path, help="two-package Verilator executable")
    p.add_argument("out", type=Path, help="fresh output directory")
    p.add_argument("--report", default="7fc3ff018000a601", help="eight hexadecimal bytes")
    p.add_argument("--delay", type=int, default=17123)
    p.add_argument("--replay", type=Path, help="recheck a clean text trace instead of running")
    args = p.parse_args()
    data = bytes.fromhex(args.report)
    args.out.mkdir()
    clean, frame = run(args.sim.resolve(), args.out/"clean", data, args.delay, replay=args.replay)
    result = {"clean": clean}
    if args.replay is None:
        # Invert both Manchester halves for the first bit of the report.
        # Leave lengths, clock phase and the transmitted checksum unchanged.
        where = tuple(frame+(24*i+2)//5 for i in (52*8, 52*8+1))
        bad, _ = run(args.sim.resolve(), args.out/"flipped", data, args.delay, where)
        result["flipped"] = {**bad, "changed": where}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
