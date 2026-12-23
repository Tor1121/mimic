# SPDX-License-Identifier: Apache-2.0
"""Compare the service times with the real pins, then challenge the queue checks."""
from argparse import ArgumentParser
from copy import deepcopy
import json
from pathlib import Path

from read_pair import inspect_lines, open_capture, require, spi
from service import verify


def check_capture(folder):
    raw, commands, run = open_capture(folder)
    h, d, pin, hu, ho, he, du, do, de = [raw[k::9] for k in range(9)]
    status, packets = inspect_lines(pin, ho, he, do, de, run["report"])
    device = [r for r in spi("d", d, du) if r[0] >= packets[11]["k"]]
    zero = status["zero"]
    observed = verify(packets, device, zero)
    result = json.loads((folder/"service.json").read_bytes())
    require(result == dict(control=observed, tightest=min(r["margin"] for r in observed)),
            "Different publication margins")
    require(device == [r for r in commands if r[1]=="d" and r[0] >= packets[11]["k"]],
            "Changed controller record")
    count = 0

    def reject(bad, reason):
        nonlocal count
        try:
            verify(packets, bad, zero)
        except ValueError as exc:
            if reason not in str(exc):
                raise
            count += 1
        else:
            raise ValueError("Accepted " + reason)

    # Change each FIFO word (including token CRC and address) exactly once.
    for i, row in enumerate(device):
        if row[3].startswith("c6"):
            damaged = deepcopy(device)
            data = bytearray.fromhex(row[3])
            data[2] ^= 0x40
            damaged[i][3] = data.hex()
            reject(damaged, "Different endpoint zero FIFO")
    require(count == sum(r["fifo_words"] for r in observed), "FIFO coverage")
    for part in observed:
        i, = (i for i, r in enumerate(device) if r[0] == part["last_spi_end"]+zero-252)
        early, late = deepcopy(device), deepcopy(device)
        data = bytearray.fromhex(early[i][3])
        data[1] ^= 1
        early[i][3] = data.hex()
        reject(early, "readiness")
        late[i][0] += part["margin"]+1
        reject(late, "already polling")
    print(f"Verified nine control replies, rejected {count} altered commands or times")


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    check_capture(p.parse_args().folder)
