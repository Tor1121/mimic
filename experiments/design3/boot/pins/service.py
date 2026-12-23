# SPDX-License-Identifier: Apache-2.0
"""Reconstruct the nine endpoint-zero publications using SPI and USB only."""
from argparse import ArgumentParser
import json
from pathlib import Path

from read_pair import inspect_lines, open_capture, require, spi, usb_remainder


def fifo_words(packet, next_address):
    """Rebuild SM2's FIFO words from the decoded wire reply and following IN address."""
    data = bytes.fromhex(packet["value"])
    pid = {"DATA0": 0xc3, "DATA1": 0x4b}[packet["name"]]
    header = 0x80 | pid << 8
    first = max(0, len(data)*8-2) | (header & 32767) << 17
    stream = (header >> 15) | int.from_bytes(data, "little") << 1
    # The most significant bit of the identifier is sent with the payload.
    payload = [(stream >> k) & 0xffffffff for k in range(0, 8*len(data)+1, 32)]
    crc = usb_remainder([next_address >> i & 1 for i in range(11)], 5, 0x14)
    return [first, *payload, 0x6980 | next_address << 16 | crc << 27]


def verify(packets, service, zero):
    indices = [i for i, p in enumerate(packets) if p["name"] == "IN" and p["value"] < 128]
    require(len(indices) == 9, "Control IN count")
    groups = []
    for row in service:
        start, owner, rate, tx, _ = row
        data = bytes.fromhex(tx)
        if data[0] not in (0xc1, 0xc6):
            continue
        require(owner == "d" and rate == 6 and len(data) == 5, "SM2 write width")
        value = int.from_bytes(data[1:], "little")
        if data[0] == 0xc1 and value & 31 == 15:
            require(not groups or "end" in groups[-1], "No preceding publication")
            groups.append(dict(start=start, control=value, fifo=[]))
        elif data[0] == 0xc6:
            require(groups and "end" not in groups[-1], "Unprotected FIFO write")
            groups[-1]["fifo"].append(value)
        else:
            require(groups and "end" not in groups[-1], "Unexpected status change")
            packet = groups[-1]
            require((value | 15) == packet["control"] and value & 15 == len(packet["fifo"])-1,
                    "SM2 readiness changed before completion")
            # Last SCK rise at +237, filtered write on +241, CS high from +240.
            # Report the end of the complete transaction including both idle bits.
            packet.update(end=start+252)
    result = []
    for j, (i, writes) in enumerate(zip(indices, groups, strict=True)):
        token, reply = packets[i:i+2]
        following = packets[indices[j+1]]["value"] if j < 8 else token["value"]
        expect = fifo_words(reply, following)
        require(writes["fifo"] == expect, "Different endpoint zero FIFO words")
        gap = token["k"]-writes["end"]
        require(gap >= 0, "Host already polling")
        result.append(dict(packet=i, address=token["value"], next_address=following,
                           bytes=len(reply["value"])//2, fifo_words=len(expect),
                           first_spi=writes["start"]-zero, last_spi_end=writes["end"]-zero,
                           token_k=token["k"]-zero, margin=gap))
    require(sum(row["address"] != row["next_address"] for row in result) == 1, "Address changes")
    return result


def audit(raw, commands, run):
    h, d, pin, hu, ho, he, du, do, de = [raw[k::9] for k in range(9)]
    device = spi("d", d, du)
    require(device == [r for r in commands if r[1]=="d"], "SPI capture")
    status, packets = inspect_lines(pin, ho, he, do, de, run["report"])
    rows = verify(packets, [row for row in device if row[0] >= packets[11]["k"]], status["zero"])
    return dict(control=rows, tightest=min(row["margin"] for row in rows))


if __name__ == "__main__":
    parse = ArgumentParser(description=__doc__)
    parse.add_argument("folder", type=Path)
    print(json.dumps(audit(*open_capture(parse.parse_args().folder)), indent=2))
