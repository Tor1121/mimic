# SPDX-License-Identifier: Apache-2.0
"""Compare independent 0 and 5 ns captures after fully checking each pair."""
from argparse import ArgumentParser
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path

from review import review
from timing import HERE, U, require


def settings(old, new, repeat):
    # The repeated zero-delay simulation used the new event queue.
    # The underlying pin and SPI recordings are shared byte for byte.
    require(new.keys()==repeat.keys()==old.keys()|{"delay_ps"} and new["delay_ps"]==5000,
            "Wrong cable trial")
    require(repeat["delay_ps"]==0 and
            all(old[k]==repeat[k] for k in old.keys()-{"binary","source"}), "Different zero-delay control")
    different = {key for key in new if new[key]!=repeat[key]}
    require(different=={"delay_ps","host","device"}, "Changed inputs or sequence")


def commands(old, new):
    rows = []
    for i, (a, b) in enumerate(zip(old, new, strict=True)):
        require(a[:4]==b[:4], "Different SPI commands or timing")
        if a==b:
            continue
        start, side, ticks, tx, data = a
        require(side=="d" and ticks==8 and tx in ("0d00000000","4300000000")
                and data[:2]==b[-1][:2], "Unexpected MISO change")
        x, y = (int.from_bytes(bytes.fromhex(d[2:]), "little") for d in (data, b[-1]))
        name = "PINS" if tx=="0d00000000" else "SM2_ADDR"
        require(name=="PINS" or max(x,y)<32, "Bad PC")
        rows.append(dict(index=i, start=start, register=name, before=x, after=y))
    return rows


def samples(old, new, name):
    require(len(old)==len(new) and len(old)%6==0, "Clock mismatch")
    # Compare all Ethernet output levels and enables, including outside
    # the frame. The peer's sliced input must be the same on both edges.
    change = (int.from_bytes(old, "little") ^ int.from_bytes(new, "little")).to_bytes(len(old), "little")
    ui, uo, out, oe, falling, rising = (change[i::6] for i in range(6))
    require(set(ui)=={0} and set(uo)<={0,8}, "Changed SPI stimulus or dedicated outputs")
    for bits in (out, oe, falling, rising):
        require(set(bits)<={0,4,8,12}, "Changed bits outside USB on "+name)
    def count(data):
        return len(data)-data.count(0)
    return dict(falling=count(falling), rising=count(rising), drive=count(out), enable=count(oe))


def pair(base, cable):
    for folder in (base, cable):
        review(folder)
    original, delayed = [json.loads((p/"run.json").read_bytes()) for p in (base, cable)]
    settings(original, delayed, json.loads((base/"repeat.json").read_bytes()))
    def raw(key):
        return (decompress((p/(key+".gz")).read_bytes()) for p in (base, cable))

    spi = commands(*(json.loads(x) for x in raw("access.json")))
    before, after = [json.loads((p/"timing.json").read_bytes()) for p in (base, cable)]
    sends = []
    for a,b in zip(before["send"], after["send"], strict=True):
        require(all(a[k]==b[k] for k in ("report","fcs","tx")), "Ethernet delivery changed")
        sends.append(dict(report=a["report"], interval=a["tx"], fcs=a["fcs"],
                          concurrent=[a["overlap"],b["overlap"]]))
    require(before["receive"]==after["receive"] and before["packets"]==after["packets"],
            "Packet sequence changed")
    delta = {name:samples(*raw(name), name) for name in ("host","device")}
    projected = {name:row["shifted"] for name,row in after["peer"].items()}
    return dict(period_ppm=original["offset"], phase=original["phase"], ack_lost=original["lost_ack"],
                delay_ps=delayed["delay_ps"], packets=before["packets"], spi_changes=spi,
                between_runs=delta, fixed_drives=projected, frames=sends,
                gap_host_clocks=[x/(2*U) for x in after["local_gaps"]],
                control_remaining=[min(p["service"]["control_slack"]) for p in (before,after)],
                input_remaining=after["first_input_margin"],
                receipts=[sha256((p/"timing.json").read_bytes()).hexdigest() for p in (base, cable)])


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("clock", choices=("slower","faster"))
    args = parser.parse_args()
    saved = HERE/"evidence"
    print(json.dumps(pair(saved/args.clock, saved/(args.clock+"-5ns")), indent=2, allow_nan=False))
