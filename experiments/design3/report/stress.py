"""Prove uninterrupted service by driving a single RTL instance for many polls."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from random import Random
import subprocess
import sys

from mimic import peers_usb as usb
from bench import _response, _usb, FAULTS
from challenge import RECORD, stage, traffic

INTERVAL = 4608
PIDS = ("DATA0", "DATA1")


def cases(count):
    # New reports are generated only after the common setup. Follow each
    # fault with a fresh valid response on the same toggle.
    rng = Random(12348)
    toggle = 0
    for i in range(count):
        pid = PIDS[toggle]
        if i < len(FAULTS):
            fault = FAULTS[i]
            report = b"\xff" * 4 + rng.randbytes(4)
            yield fault, _response(report, pid, fault), None, {}
        report = rng.randbytes(8)
        yield pid, _usb(usb.data(pid, report)), report, dict(gap=8 + i % 23)
        toggle ^= 1


def run(simulator, count=100, spacing=INTERVAL):
    assert spacing >= INTERVAL
    digest, totals = sha256(), Counter()
    stream = stage("DATA0", repeat=True)
    setup = len(stream) // RECORD.size
    board = subprocess.Popen([simulator], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    n = setup
    try:
        board.stdin.write(stream)
        digest.update(stream)
        for i, (label, answer, data, options) in enumerate(cases(count)):
            stream = traffic(answer, data, repeat=True, duration=spacing, **options)
            board.stdin.write(stream)
            n += spacing
            totals[label] += 1
            digest.update(stream)
    except BrokenPipeError:
        print(f"Failure around poll {i} ({label}), setup {setup} clocks", file=sys.stderr)
    finally:
        try:
            board.stdin.close()
        except BrokenPipeError:
            pass
    output = board.stdout.read().decode().strip()
    assert board.wait() == 0 and output == f"{n} clocks identical", output
    # Negative control. Expect an ACK and frame even though the peer
    # changed its report after calculating the CRC. The RTL must refuse.
    data = bytes([255] * 8)
    wrong = stage("DATA0", repeat=True) + traffic(_response(data, "DATA0", "bit"), data, repeat=True)
    test = subprocess.run([simulator], input=wrong, stdout=subprocess.PIPE, check=False)
    assert test.returncode == 1 and b"enables" in test.stdout
    print(json.dumps(dict(matched=totals, setup=setup, spacing=spacing, clocks=n,
                          trace=digest.hexdigest(), damage_detected=test.stdout.decode().strip(),
                          simulator=sha256(Path(simulator).read_bytes()).hexdigest()), indent=2))


if __name__ == "__main__":
    run(sys.argv[1], *(int(arg) for arg in sys.argv[2:]))
