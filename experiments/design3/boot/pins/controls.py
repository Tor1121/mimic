# SPDX-License-Identifier: Apache-2.0
"""Challenge the pin decoders directly. None of the controls use a file hash check."""
from argparse import ArgumentParser
from copy import deepcopy
from gzip import decompress
import json
from pathlib import Path

from read_pair import (control_reads, decode_packet, intervals, network, open_capture,
                       require, resolve, spi)
from read_bridge import check_change, polls, preload, receive


def rejects(name, check, *args, reason=None):
    try:
        check(*args)
    except (AssertionError, ValueError) as error:
        if reason is not None and reason not in str(error):
            raise
        print("rejected", name)
    else:
        raise AssertionError("Accepted " + name)


def toggle(data, position, bit):
    damaged = bytearray(data)
    damaged[position] ^= bit
    return bytes(damaged)


def report(folder):
    raw, commands, run = open_capture(folder)
    h, d, pin, hu, ho, he, du, do, de = [raw[k::9] for k in range(9)]
    first = next(r[0] for r in commands if r[1] == "h")
    cut = first+336
    # Compare the initial read before changing it. A changed MISO bit on a
    # write would be a poor test because the driver deliberately ignores it.
    require(spi("h", h[:cut], hu[:cut])[0][3] == "0c00000000", "Initial read")
    rejects("wrong SPI phase", spi, "h", toggle(h[:cut], first+5, 2), hu[:cut], reason="SPI edge")
    rejects("MOSI on a read", spi, "h", h[:first+64]+bytes([4])*4+bytes([6])*4+h[first+72:cut],
            hu[:cut], reason="SPI command")
    rejects("MISO alteration", spi, "h", h[:cut], toggle(hu[:cut], first+68, 8), reason="filter read")
    rejects("short deselect", spi, "h", h[:cut-1], hu[:cut-1], reason="final deselect")
    start, end = intervals(de, 12)[0]
    brief = [x[start-4:end+4] for x in (pin, ho, he, do, de)]
    require(len(resolve(*brief)) == 1, "First device response")
    brief[2] = toggle(brief[2], 5, 12)
    rejects("two drivers", resolve, *brief, reason="contention")
    line = pin.translate(bytes(i >> 2 for i in range(256)))
    spans = sorted((a, b, owner) for owner, active in (("host", he), ("device", de))
                   for a, b in intervals(active, 12))[1:]
    packets = [decode_packet(line, who, a, b) for a, b, who in spans]
    last = packets[-2]
    rejects("USB data level", decode_packet, toggle(line, last["k"]+70, 3),
            "device", last["start"], last["end"])
    service = [r for r in commands if r[0] >= run["host_idle"]]
    control_reads(service, packets)
    corrupt = deepcopy(service)
    row = next(r for r in corrupt if r[3].startswith("37"))
    row[4] = toggle(bytes.fromhex(row[4]), 1, 1).hex()
    rejects("different SETUP on MISO", control_reads, corrupt, packets, reason="SETUP bytes")
    (a, b), = intervals(he, 48)
    levels = ho.translate(bytes(i >> 4 & 3 for i in range(256)))
    data = bytes.fromhex(run["report"])
    network(levels, a, b, data)
    i = a+(12*930+10)//5
    rejects("Ethernet level", network, toggle(levels, i, 3), a, b, data)
    rejects("truncated frame", network, levels, a, b-1, data)
    rejects("different report", network, levels, a, b, toggle(data, 6, 32))


def bridge(folder):
    raw, commands, run = open_capture(folder)
    receipt = json.loads((folder/"receipt.json").read_bytes())
    phase, arm = run["switch"], run["armed"]
    offset = arm - receipt["armed"]
    device = [r for r in commands if r[1] == "d"]
    start = next(r[0] for r in commands if r[1] == "h")
    preload(device, start)
    changed = deepcopy(device)
    writes = [r for r in changed if r[3].startswith("9c")]
    writes[-1][3] = toggle(bytes.fromhex(writes[-1][3]), 125, 1).hex()
    rejects("last page alteration", preload, changed, start, reason="Page bytes")
    rejects("page upload after host setup", preload, device, writes[-1][0], reason="timing")
    check_change(raw, device, phase, arm)
    altered = deepcopy(device)
    first = next(r for r in altered if r[0] >= phase)
    first[4] = toggle(bytes.fromhex(first[4]), 3, 8).hex()
    rejects("wrong FIFO status", check_change, raw, altered, phase, arm, reason="MISO")
    rejects("missing guard clock", check_change, raw, device, phase, arm-1, reason="length")
    pin, ho, he, do, de = [raw[arm*9+k::9] for k in (2, 4, 5, 7, 8)]
    seen = decompress((folder/"inputs.gz").read_bytes())
    lines = (pin, ho, he, do, de)
    relative = arm-offset
    good = polls(lines, seen, relative, run["lost_ack"])
    require(good["reports"] == run["reports"], "Report control")
    missing = good["masked"] or good["polls"][3]["ack"]
    for edge in range(2):
        altered = toggle(seen, 2*(missing[0]-relative+5)+edge, 12)
        rejects(f"wrong ACK mask on edge {edge}", polls, lines, altered, relative, run["lost_ack"],
                reason="Receiver USB")
    starts = [r["window"][0] for r in good["inputs"]]
    mid, rd = seen[::2], seen[1::2]
    rejects("receiver activity before frame", receive, toggle(rd, 0, 64), mid, relative, starts)
    for i, t in enumerate(starts):
        half = 2*(t-relative) + (504700 + 50000*375 + 25000 + 5208)//10417
        altered = toggle(seen, half, 64)
        rejects(f"damaged Manchester half on input {i}", receive, altered[1::2], altered[::2],
                relative, starts)
    extra = toggle(he, good["polls"][4]["token"]-relative, 48)
    rejects("third frame enable", polls, (pin, ho, extra, do, de), seen, relative, run["lost_ack"])
    rejects("late switch", polls, lines, seen, relative+1, run["lost_ack"], reason="duration")


if __name__ == "__main__":
    require(__debug__, "Require assertions")
    p = ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    folder = p.parse_args().folder
    (bridge if (folder/"inputs.gz").is_file() else report)(folder)
