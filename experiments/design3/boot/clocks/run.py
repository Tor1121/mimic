# SPDX-License-Identifier: Apache-2.0
"""Cold start two independently clocked packages with SPI local to each chip."""
from argparse import ArgumentParser
from gzip import compress
from hashlib import sha256
import json
from pathlib import Path
from subprocess import PIPE, Popen

from cold_bridge import change, inputs, preload
from driver import Pair, configure, require

HALF = 1_000_000


class Clocks(Pair):
    def __init__(self, process):
        self.proc = process
        self.commands = []
        self.locked = False
        self.local = "h"
        require(self.response() == "ready" and self.now == 12, "Reset")

    def response(self):
        reply = self.proc.stdout.readline().split()
        require(len(reply) == 3, "No clock counts")
        self.now, self.device = map(int, reply[1:])
        return reply[0]

    def ask(self, command, ticks):
        h, d = self.now, self.device
        self.proc.stdin.write(command+"\n")
        self.proc.stdin.flush()
        reply = self.response()
        require(self.now >= h and self.device >= d, "Time reversed")
        step = self.now-h if command[0] in "hi" else self.device-d
        # Changing targets can leave an active half-cycle before the next select.
        require(step == ticks or (command[0] in "hd" and step == ticks+1), "Serial clocks")
        return reply

    def idle(self, n):
        op = "i" if self.local == "h" else "j"
        require(n >= 0 and self.ask(f"{op} {n}", n) == "-", "Quiet clocks")

    def transfer(self, which, ticks, data):
        require(which == "d" or (which == "h" and not self.locked), "Host still connected")
        require(ticks == (6 if data[0] & 128 else 8), "SPI rate")
        self.local = which
        duration = (8*len(data)+2)*ticks
        rx = self.ask(f"{which} {ticks} {data.hex()}", duration)
        require(len(rx) == 2*len(data), "SPI width")
        stop = self.now if which == "h" else self.device
        self.commands.append([stop-duration, which, ticks, data.hex(), rx])
        return bytes.fromhex(rx)


class Device:
    def __init__(self, pair):
        self.pair = pair

    @property
    def now(self):
        return self.pair.device

    def idle(self, n):
        require(self.pair.local == "d", "Peripheral clock required")
        self.pair.idle(n)


def relay(pair, folder, choose, offset, phase, lose):
    peripheral, _, program, result = configure(pair, preload=preload)
    host_zero = result["host_idle"]-10
    period = HALF+offset
    first = (12+program.frame)*48000+12
    # The first K transition is driven after the preceding host rising
    # edge. A coincident peripheral sample still sees the old line state.
    k_edge = (2*(host_zero+first)-1)*HALF
    first_sample = (k_edge-phase-period)//(2*period)+1
    switch = change(Device(pair), peripheral.bus, first_sample-first)
    armed = pair.device
    print(f"Both ports idle after {pair.now} host and {armed} peripheral clocks", flush=True)

    reports = choose()
    require(len(reports) == 2 and all(len(x)==8 for x in reports) and reports[0]!=reports[1],
            "Two different eight-byte reports required")
    frames, stop = inputs(first, 48000, reports)

    def falling(t):
        # First local falling edge at or after the host-referenced stimulus time.
        return ((host_zero+t)*2*HALF - phase + 2*period-1)//(2*period)

    count = falling(stop)-armed
    rx = bytearray(2*count)
    slots = []
    for t, data in frames.items():
        start = falling(t)
        pos = 2*(start-armed)
        samples = bytes(data)
        require(0 <= pos <= len(rx)-6000 and len(samples)==6000, "Input does not fit")
        rx[pos:pos+6000] = samples
        slots.append(start)
    (folder/"rx.bin").write_bytes(rx)
    require(pair.ask(("f " if lose else "n ")+str(count), count) == "-", "Network input")
    return dict(result, offset=offset, phase=phase, switch=switch, armed=armed, slots=slots,
                lost_ack=lose, host_cycles=pair.now, device_cycles=pair.device,
                gpio6=sha256(rx).hexdigest(), reports=[x.hex() for x in reports])


def run(binary, folder, choose, offset, phase, lose, delay_ps=0):
    require(__debug__ and -5000 <= offset <= 5000 and 0 <= phase < 2*(HALF+offset),
            "Require assertions and valid clocks")
    require(0 <= delay_ps <= 30000, "Invalid one-way delay")
    folder.mkdir()
    cmd = [binary, folder, str(offset), str(phase), str(delay_ps)]
    with Popen(cmd, stdin=PIPE, stdout=PIPE, text=True) as proc:
        pair = Clocks(proc)
        try:
            record = relay(pair, folder, choose, offset, phase, lose)
        finally:
            proc.stdin.close()
            code = proc.wait()
            content = (json.dumps(pair.commands, indent=1)+"\n").encode()
            (folder/"access.json").write_bytes(content)
            (folder/"access.json.gz").write_bytes(compress(content, compresslevel=6, mtime=0))
        require(code == 0, "Simulation failed")
    for side in ("host", "device"):
        raw = (folder/(side+".bin")).read_bytes()
        require(len(raw) == 6*record[side+"_cycles"], "Truncated capture")
        record[side] = sha256(raw).hexdigest()
        (folder/(side+".gz")).write_bytes(compress(raw, compresslevel=6, mtime=0))
    record.update(binary=sha256(binary.read_bytes()).hexdigest(),
                  source=sha256(Path(__file__).with_name("clocks.cpp").read_bytes()).hexdigest(),
                  delay_ps=delay_ps, accesses=len(pair.commands))
    (folder/"run.json").write_text(json.dumps(record, indent=2)+"\n")
    print(f"{len(pair.commands)} SPI commands, {pair.now} and {pair.device} clocks")


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--offset", type=int, required=True, help="device period deviation, ppm")
    p.add_argument("--phase", type=int, required=True, help="initial delay in millionths of a half-clock")
    p.add_argument("--delay-ps", type=int, default=0, help="one-way time of flight in picoseconds")
    p.add_argument("--reports", nargs=2, type=bytes.fromhex)
    p.add_argument("--no-loss", action="store_true")
    a = p.parse_args()

    def choose():
        return a.reports or [bytes.fromhex(input(f"Report {i} in hex: ")) for i in (1, 2)]

    run(a.binary.resolve(), a.out.resolve(), choose, a.offset, a.phase, not a.no_loss, a.delay_ps)
