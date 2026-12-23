# SPDX-License-Identifier: Apache-2.0
"""Read back a data-only repair from the two netlists and placements."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    with Path(path).open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def load(path):
    return json.loads(Path(path).read_bytes())


def components(text):
    """Include the SRAM and all old diodes."""
    count, body = re.findall(r"^COMPONENTS (\d+) ;(.*?)^END COMPONENTS", text, re.M | re.S)[0]
    data = {}
    for record in body.split(";"):
        if not record.strip():
            continue
        name, cell, status, x, y, orientation = re.fullmatch(
            r"\s*-\s+(\S+) (\S+).*?\+ (FIXED|PLACED) \( (\d+) (\d+) \) (\S+)\s*", record, re.S).groups()
        require(name not in data, "Duplicate component")
        data[name] = (cell, status, int(x), int(y), orientation)
    require(len(data) == int(count), "Placement count")
    return data


def check_fill(old, timed):
    require(old and all(timed.get(k) == v for k, v in old.items()), "Different logic at extraction")
    for name in timed.keys() - old.keys():
        cell, pins = timed[name]
        require(re.fullmatch(r"sg13cmos5l_(?:fill_[12]|decap_[48])", cell) and not pins, "Extra timed logic")
    return len(timed) - len(old)


def position(old, new, sizes, count):
    require(old.keys() <= new.keys() and sizes.keys() <= old.keys(), "Missing placement")
    moved = {}
    for name, data in old.items():
        if name not in sizes:
            require(data == new[name], "Unexpected movement at " + name)
        else:
            cell, status, x, y, _ = data
            changed, after, u, v, _ = new[name]
            require([cell, changed] == sizes[name] and status == after == "PLACED", "Size or status change")
            moved[name] = abs(x - u) + abs(y - v)
    added = Counter(new[name][0] for name in new.keys() - old.keys())
    require(added == count, "Different added components")
    return dict(original=len(old), strengthened=len(sizes), moved=sum(d > 0 for d in moved.values()),
                max_movement_dbu=max(moved.values(), default=0), added=dict(added))


def inspect(chip, plans, first, last):
    """A stronger gate may move. None of the clock pins may move with it."""
    sys.path.insert(0, str(chip / "verif/layout"))
    from repair import cells, verify_buffers, settings
    sizes = plans["sizing"]["stronger"]
    delays = plans["delays"]
    nets = list(dict.fromkeys(plans["electrical"] + list(plans["sizing"]["sources"]))) + list(delays)
    require(settings(nets, sizes, delays) == plans["options"], "Different step inputs")
    before, after = (Path(state["nl"]).read_text() for state in (first, last))
    total, inserted = verify_buffers(before, after, nets, sizes, delays)
    old, new = (components(Path(state["def"]).read_text()) for state in (first, last))
    require(len(old) == total and len(nets) == inserted, "Netlist and placement counts")
    count = Counter("sg13cmos5l_dlygate4sd3_1" if net in delays else "sg13cmos5l_buf_4" for net in nets)
    summary = position(old, new, sizes, count)
    # Verify the specific branch topology in addition to bypass equivalence.
    items = {name: (cell, pins) for name, cell, pins in cells(after)}
    signals = Counter(n for _, pins in items.values() for n in pins.values())
    locations = {}
    for net, candidate in plans["sizing"]["sources"].items():
        driver = candidate["pin"].split("/")[0]
        require(signals[net] == 2, "Driver still has other loads " + net)
        bridge, = [name for name in new.keys() - old.keys()
                   if new[name][0] == "sg13cmos5l_buf_4" and items[name][1]["A"] == net]
        require(signals[items[bridge][1]["X"]] == 1 + candidate["fanout"], "Wrong buffered fanout")
        locations[net] = sum(abs(new[driver][i] - new[bridge][i]) for i in (2, 3))
    summary["driver_to_buffer_dbu"] = locations
    summary["hold_pins"] = sum(len(pins) for pins in delays.values())
    summary["views"] = {key: sha(last[key]) for key in plans["pre_fill"]}
    require({k: sha(first[k]) for k in plans["pre_fill"]} == plans["pre_fill"], "Different routed views")
    return summary
