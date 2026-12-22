# SPDX-License-Identifier: Apache-2.0
"""Reproduce the two-word loss after silence and verify the repaired queue."""
import argparse
from hashlib import sha256
from json import dumps
from pathlib import Path
import subprocess

from mimic import isa, regs
from bench import _response
from challenge import RECORD, stage, traffic
from repeat import image
from timed_check import IDLE, WINDOW


def prior_width(setup, overlap):
    """Return an in-memory negative control. Never upload it to a board."""
    program = image("sof", ack_retry=True, early_grant=overlap)[0]["arm_rx"]
    pending = program.public["pending_flags"]
    assert program.instructions[pending] == isa.encode_out(isa.OUT_X, 7)
    old = bytearray(setup)
    changed = []
    # Exactly two copies of the same program, initial and reloaded.
    for register in (regs.IMEM_DATA, regs.STORE_DATA):
        records = [(i, w[4]) for i, w in enumerate(RECORD.iter_unpack(setup))
                   if w[2] == 2 and w[3] == register]
        words = [v for i, v in records]
        start, = [j for j in range(len(words))
                  if words[j:j+len(program.instructions)] == program.instructions]
        index = records[start + pending][0]
        fields = list(RECORD.unpack_from(old, index * RECORD.size))
        fields[4] = isa.encode_out(isa.OUT_X, 6)
        RECORD.pack_into(old, index * RECORD.size, *fields)
        changed.append(index)
    assert sum(a != b for a, b in zip(old, setup)) == 2
    return bytes(old), changed


def run(simulator, serial=False):
    overlap = not serial
    setup = stage("DATA0", True, "sof", 2046, ack_retry=True, early_grant=overlap)
    old, positions = prior_width(setup, overlap)
    options = dict(repeat=True, duration=WINDOW, cadence="sof", ack_retry=True, early_grant=overlap)
    silence = IDLE * 47_648 + traffic([], None, frame_number=2046, **options)
    report = bytes([255] * 8)
    second = IDLE * (48_000 - WINDOW) + traffic(
        _response(report, "DATA0", None), report, frame_number=2047, **options)
    counts = {}

    def compare(label, trace):
        result = subprocess.run([simulator], input=trace, stdout=subprocess.PIPE)
        clocks = len(trace) // RECORD.size
        assert result.returncode == 0 and result.stdout == f"{clocks} clocks identical\n".encode(), result.stdout
        counts[label] = clocks

    for label, initial, words in (("before", old, 1), ("after", setup, 3)):
        read = RECORD.pack(8, 0, 12, regs.FLEVEL, words << 16, 8, 0)
        compare(label, initial + silence + read)
    trace = setup + silence + second
    compare("next_poll", trace)
    wrong = subprocess.run([simulator], input=old + silence + second, stdout=subprocess.PIPE)
    # Monitor the first K following the setup clocks, then the last
    # SYNC bit of the second SOF. Output is checked just after an edge.
    failure = len(setup) // RECORD.size + 47_662 + 48_000 + 7 * 4 - 1
    assert wrong.returncode == 1 and wrong.stdout.startswith(f"clock {failure}:".encode())
    assert b"drives 0x0008" in wrong.stdout and b"drove 0x0004" in wrong.stdout
    print(dumps(dict(serial=serial, changed_setup_records=positions, clocks=counts,
                     queue_before=1, queue_after=3, negative_control_clock=failure,
                     previous_setup=sha256(old).hexdigest(), setup=sha256(setup).hexdigest(),
                     trace=sha256(trace).hexdigest(), simulator=sha256(Path(simulator).read_bytes()).hexdigest()),
                indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("simulator")
    parser.add_argument("--serial", action="store_true")
    run(**vars(parser.parse_args()))
