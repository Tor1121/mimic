# SPDX-License-Identifier: Apache-2.0
"""Check both pin recordings. Keep their raw bytes and the independent observations together."""
from argparse import ArgumentParser
from gzip import decompress
import json
from pathlib import Path
from shutil import copyfile

from timing import BASE, inspect, require
from margin import margins
from pair_check import check

FILES = ("host.gz", "device.gz", "access.json.gz", "run.json")


def uploads(rows):
    """Commands, starting clocks and read data up to each controller's original upload."""
    split = next(i for i, r in enumerate(rows) if r[1]=="h")
    dev = rows[:split]
    host = [r for r in rows if r[1]=="h"]
    require(len(dev)>0 and all(r[1]=="d" for r in dev) and len(host)==148, "Setup requests")
    return [[[a-group[0][0], t, tx, rx[2:] if t==8 else None] for a, _, t, tx, rx in group]
            for group in (host, dev)]


def summary(data, bounds):
    return dict(host_clocks=data["host"], device_clocks=data["device"],
                packets=data["packets"], forwarded=len(data["send"]),
                switch_slack=data["first_input_margin"], control_slack=min(data["service"]["control_slack"]),
                turnaround=data["turnaround_ticks"],
                rising_ticks={s:b["rising"]["delay_ticks"] for s,b in bounds.items()},
                both_edges_ticks={s:b["both"]["delay_ticks"] for s,b in bounds.items()})


def original_inputs(observed):
    base = json.loads((BASE/"run.json").read_bytes())
    return (not observed["phase"] and not observed["period_ppm"] and not observed.get("flight_ticks")
            and bool(observed["missing"]) == base["lost_ack"]
            and [p["report"] for p in observed["send"]] == base["reports"])


def review(folder, out=None):
    require(__debug__, "Assertions required")
    observed = inspect(folder)
    limits = margins(folder, observed)
    control, actual = [uploads(json.loads(decompress((p/"access.json.gz").read_bytes())))
                       for p in (BASE, folder)]
    require(control==actual, "Different upload")
    receipts = {"timing.json": observed, "margin.json": limits}
    if original_inputs(observed):
        receipts["control.json"] = check(folder)
    else:
        require(not (folder/"control.json").exists(), "Control on a different trial")
    if out:
        out.mkdir()
        for name in FILES:
            copyfile(folder/name, out/name)
            require((folder/name).read_bytes()==(out/name).read_bytes(), "Archive copy")
        for name, data in receipts.items():
            (out/name).write_text(json.dumps(data, indent=2, allow_nan=False)+"\n")
        folder = out
    for name, data in receipts.items():
        require(json.loads((folder/name).read_bytes())==data, "Different "+name)
    return summary(observed, limits)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    print(json.dumps(review(args.folder, args.save), indent=2))
