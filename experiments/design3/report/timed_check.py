"""Independent RTL traces. Fixed inputs throughout the idle gaps, no requests."""
from collections import Counter
import argparse
from hashlib import sha256
from json import dumps
from pathlib import Path
import subprocess
import sys

from mimic import regs
from mimic import peers_usb as usb
from automatic import REQUESTS
from bench import _response
from challenge import RECORD, stage, traffic
from stress import PIDS, cases

IDLE = RECORD.pack(8, 0, 0, 0, 0, 8, 0)
WINDOW = 4608


def timeout_cases():
    """Work out the next trigger from the two program paths."""
    toggle = 0
    for data, fault, gap in REQUESTS:
        pid = PIDS[toggle]
        response = _response(data, pid, fault)
        j = 144 + gap + 4 * (len(response) - 1)
        if fault is None:
            # 17 clocks to ACK, 207 to Ethernet, 3,088 driving, then
            # cleanup, three page loads and the 48,000-clock timeout.
            period = j + 17 + 207 + 3088 + 48_309
            toggle ^= 1
        else:
            assert fault in ("crc", "silence")
            # On damage wait 2,731 clocks before clearing the flags.
            verdict = 181 if fault == "silence" else j + 26
            period = verdict + 51_240
        yield fault or pid, response, data if fault is None else None, dict(gap=gap), period


def arrivals():
    """Vary propagation delay, never the device's own turnaround logic."""
    toggle = 0
    # First the two boundaries and recovery. Then every intermediate tick.
    for gap in (8, 66, 67, 72, *range(8, 73), 14):
        pid = PIDS[toggle]
        data = bytes((gap, 255, 255, 255, 255, 255, 255, 255))
        response = _response(data, pid, None)
        # WAIT begins eight clocks after J. At the last tick (61st
        # stall) it can still see a K through the two synchronizers.
        if gap <= 8 + 60 - 2:
            yield pid, response, data, dict(gap=gap), 48_000
            toggle ^= 1
        else:
            yield "late", response, None, dict(gap=gap), 48_000


def packet_sizes():
    """Every full-speed interrupt size, with a valid CRC even on bad lengths."""
    toggle = 0
    for size in range(65):
        pid = PIDS[toggle]
        data = bytes([255] * size)
        if 10 <= size < 64:
            suffix = usb.data(pid, data[:8])[-16:]
            apparent = sum(bit << i for i, bit in enumerate(suffix)).to_bytes(2, "little")
            data = data[:8] + apparent + data[10:]
        packet = _response(data, pid, None)
        assert 4 * len(packet) <= 2548
        if size == 8:
            yield pid, packet, data, dict(gap=66), 48_000
            toggle ^= 1
        else:
            label = "short" if size < 8 else "long"
            yield label, packet, None, dict(gap=66), 48_000
        if size % 8 == 7 or size == 64:
            pid = PIDS[toggle]
            fresh = bytes(range(size, size + 8))
            yield pid, _response(fresh, pid, None), fresh, dict(gap=8), 48_000
            toggle ^= 1


def run(simulator, cadence="timeout", count=16, clean=False, arrival=False, lengths=False):
    assert cadence in ("timeout", "periodic", "sof")
    assert count >= 2
    # The setup trace already includes the first 350 clocks of service.
    # Timeout additionally waits for two page loads before starting.
    first = (48_223 if cadence == "timeout" else 47_998) - 350
    startup = stage("DATA0", repeat=True, cadence=cadence, first_frame=2046 if cadence == "sof" else 0)
    setup = len(startup) // RECORD.size
    stimulus = (timeout_cases() if cadence == "timeout" else
                ((*row, 48_000) for row in cases(count)))
    if clean:
        assert cadence in ("periodic", "sof")
        stimulus = ((pid, _response(data, pid, None), data, dict(gap=gap), 48_000)
                    for pid, data, gap in (("DATA0", bytes(8), 8),
                                           ("DATA1", bytes([255] * 8), 30),
                                           ("DATA0", bytes.fromhex("7fc3ff018000a601"), 14)))
    if arrival or lengths:
        assert cadence == "sof" and not clean
        stimulus = packet_sizes() if lengths else arrivals()
    totals = Counter()
    starts, periods = [], []
    trace = bytearray(startup)
    trace.extend(IDLE * first)
    for label, reply, data, options, period in stimulus:
        if cadence == "sof":
            options = dict(options, frame_number=(2046 + len(starts)) % 2048)
        starts.append(len(trace) // RECORD.size - setup + (12 if cadence == "sof" else 6))
        periods.append(period)
        trace.extend(traffic(reply, data, repeat=True, duration=WINDOW, cadence=cadence, **options))
        assert period >= 48_000
        trace.extend(IDLE * (period - WINDOW))
        totals[label] += 1
    # A final idle gap must remain idle right up to the next scheduled poll.
    if clean:
        # Post-run read. No watchdog bits or IRQ0..3 flags. All four
        # transmit queues have room and all receive queues are empty.
        trace.extend(RECORD.pack(8, 0, 12, regs.INTR, 0xF0, 8, 0))
    clocks = len(trace) // RECORD.size
    result = subprocess.run([simulator], input=trace, stdout=subprocess.PIPE, check=False)
    if result.returncode:
        print("setup", setup, "predicted enables", starts[:12], file=sys.stderr)
    assert result.stdout == f"{clocks} clocks identical\n".encode() and result.returncode == 0, result.stdout
    # Continue beyond two polls. An extra idle cycle in the
    # expectation must be detected at the next token.
    split = RECORD.size * (setup + starts[2] - 8)
    wrong = trace[:split] + IDLE + trace[split:split + 40 * RECORD.size]
    control = subprocess.run([simulator], input=wrong, stdout=subprocess.PIPE, check=False)
    assert control.returncode == 1 and b"enables" in control.stdout
    result = dict(cadence=cadence, clean=clean, arrival=arrival, lengths=lengths,
                  matched=totals, setup=setup, first_enable=starts[0],
                  intervals=sorted(set(periods[:-1])), clocks=clocks,
                  trace=sha256(trace).hexdigest(), shifted=control.stdout.decode().strip(),
                  simulator=sha256(Path(simulator).read_bytes()).hexdigest())
    print(dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("simulator")
    parser.add_argument("cadence", choices=["timeout", "periodic", "sof"])
    parser.add_argument("count", type=int, nargs="?", default=16)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--clean", action="store_true", help="check three good polls and watchdog status")
    mode.add_argument("--arrival", action="store_true", help="sweep propagation delays in SOF mode")
    mode.add_argument("--lengths", action="store_true", help="sweep response sizes 0 to 64 in SOF mode")
    run(**vars(parser.parse_args()))
