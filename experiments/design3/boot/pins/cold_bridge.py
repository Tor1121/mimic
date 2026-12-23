# SPDX-License-Identifier: Apache-2.0
"""Two cold chips, real SPI programming, then an Ethernet to USB to Ethernet round trip."""
from argparse import ArgumentParser
from gzip import compress
from hashlib import sha256
from pathlib import Path

from bridge import inputs
from checked_udp import pages
from driver import configure, require, run
from mimic import regs
from program import ADDRESS
from switch import Resident
from turnaround import TimedUDP

# Image independently recorded in bridge/c2.json, including all JMP 0 padding.
IMAGE = "3e14f0f5e72270f1d2bea9be3002116c7abd8c468c2b925c0c6728195808fb32"


def preload(peripheral):
    image = pages()
    require(set(image) == set(range(32)), "Receiver pages")
    for page, program in sorted(image.items()):
        peripheral.store_page(page, program)


def change(pair, bus, zero):
    # Preserve the phase of the six-clock empty-queue test from bridge/e1-spi.json.
    start = pair.now
    pair.idle((1238681 - 31680 - (start-zero)) % 6)
    first = pair.now
    host = Resident(bus)
    require(bus.read(regs.FSTAT) == 0x0f000f00, "EP0 FIFOs")
    require(bus.read(regs.sm_reg(2, regs.SM_ADDR)) == 22, "EP0 not waiting for a token")
    host.set_enabled(15, False)
    require(bus.read(regs.CTRL) == 0, "Engines did not stop")
    bus.write(regs.IRQ, 255)
    TimedUDP(host, address=ADDRESS)
    require(host.page_hash() == IMAGE, "Different receiver program")
    pair.idle(24)
    require(pair.now-first == 31680, f"Change took {pair.now-first} clocks")
    return start


def relay(pair, tape, choose, *, lose, gap):
    peripheral, _, script, result = configure(pair, gap, preload)
    zero = result["host_idle"]-10
    switch = change(pair, peripheral.bus, zero)
    arm = pair.now
    first = (12+script.frame)*48000 + 12
    require(arm-zero < first-200, f"Missed the first input by {arm-zero-first+200} clocks")
    print(f"Both controllers disconnected at {arm-zero}, {first-200-arm+zero} clocks spare", flush=True)

    # No report enters the controller instructions, SRAM image or SPI transactions.
    reports = choose()
    require(len(reports) == 2 and all(len(r) == 8 for r in reports) and reports[0] != reports[1],
            "Need two different eight-byte reports")
    frames, stop = inputs(first, 48000, reports)
    count = stop+zero-arm
    rx = bytearray(2*count)
    for k, samples in frames.items():
        where = 2*(k+zero-arm)
        levels = bytes(samples)
        require(len(levels) == 6000 and 0 <= where <= len(rx)-len(levels), "Input window")
        rx[where:where+len(levels)] = levels
    Path(str(tape)+".rx").write_bytes(rx)
    require(pair.ask(("f " if lose else "n ")+str(count), count) == "-", "Relay phase")
    observed = Path(str(tape)+".inputs").read_bytes()
    require(len(observed) == 2*count, "Incomplete pin observations")
    require(observed.translate(bytes(i & 64 for i in range(256))) == rx, "Different GPIO6 input")
    tape.with_name("inputs.gz").write_bytes(compress(observed, compresslevel=6, mtime=0))
    return dict(result, switch=switch, armed=arm, clocks=pair.now, lost_ack=lose,
                reports=[r.hex() for r in reports], gpio6=sha256(rx).hexdigest(),
                inputs=sha256(observed).hexdigest())


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("binary", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--reports", nargs=2, type=bytes.fromhex)
    p.add_argument("--no-loss", action="store_true")
    p.add_argument("--poll-gap", type=int, default=0)
    a = p.parse_args()
    require(0 <= a.poll_gap <= 48000, "Poll interval")

    def choose():
        return a.reports or [bytes.fromhex(input(f"Report {n} in hex: ")) for n in (1, 2)]

    run(a.binary.resolve(), a.out.resolve(),
        lambda pair, tape: relay(pair, tape, choose, lose=not a.no_loss, gap=a.poll_gap))
