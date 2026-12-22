# SPDX-License-Identifier: Apache-2.0
"""Change one fact at a time on a completed bridge recording. Each must fail decoding."""
from argparse import ArgumentParser
from pathlib import Path

from audit_bridge import inspect, read


def trials(host, device, *, quick=False):
    original = inspect(host, device, quick=quick)
    h = len(host)//16 - original["duration"] - 3
    d = len(device)//16 - original["duration"] - 3
    assert h == original["boot"]["host"]["setup"] and d == original["boot"]["device"]["setup"]
    first, = (row for row in original["polls"] if row.get("fresh") and row["response"]["kind"] == "DATA0")
    reply, ack, tx = first["response"]["k"], first["ack"]["k"], first["tx"][0]

    def reject(label, changes):
        for tape, position, mask in changes:
            tape[position] ^= mask
        try:
            inspect(host, device, quick=quick)
        except AssertionError:
            print("Rejected", label, flush=True)
        else:
            raise AssertionError("Missed fault " + label)
        finally:
            for tape, position, mask in reversed(changes):
                tape[position] ^= mask

    reject("extra register write", [(device, 16*(d+reply)+4, 2)])
    reject("overlapping USB drives", [(host, 16*(h+reply-1)+12, 12)])
    reject("lost bad-frame flag", [(device, len(device)-48+6, 0x80)])
    reject("visible ACK edge", [(device, 16*(d+ack)+i, 12) for i in (0, 2)])
    # Change a complete bit on both sides of the cable. The resolved wire
    # and both sample edges still agree with the sender on every clock.
    data = []
    for t in range(reply+76, reply+80):
        data.extend([(host, 16*(h+t), 12), (device, 16*(d+t), 12), (device, 16*(d+t)+2, 12),
                     (device, 16*(d+t-1)+10, 12)])
    reject("changed USB data bit on both ends", data)
    start = original["inputs"][1]["window"][0]
    # Reverse a Manchester bit holding part of the input report. EOP,
    # transfer length and the complement at both sample points survive.
    changed = []
    for j in range(2):
        half = 2*(8+52)*8+j
        index = (504700 + half*50000 + 25000 + 5208)//10417
        changed.append((device, 16*(d+start+index//2)+(0 if index%2 else 2), 64))
    reject("changed Ethernet input", changed)
    reject("changed Ethernet output", [(host, 16*(h+tx+(12*i+10)//5-1)+10, 48)
                                       for i in (960, 961)])
    assert inspect(host, device, quick=quick) == original


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("host", type=Path)
    parser.add_argument("device", type=Path)
    parser.add_argument("--quick", action="store_true")
    args = parser.parse_args()
    trials(bytearray(read(args.host)), bytearray(read(args.device)), quick=args.quick)
