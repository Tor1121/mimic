# SPDX-License-Identifier: Apache-2.0
"""Check recorder totals, every tracking command result and the fallback."""
import argparse
from fractions import Fraction
from itertools import product
import json
from math import ceil
from pathlib import Path
import re

from later import digest, need
from skew import PHASES, RATES
from sweep import read
from turnaround import gap, rows

HERE = Path(__file__).resolve().parent


def complete(work, name, count):
    _, totals = read(work, name, count)
    entries = (work/(name+".tsv")).read_text().splitlines()
    text = (work/(name+".log")).read_text()
    need(re.search(rf"^{count} passed(?:, \d+ deselected)? in ", text, re.M), "Missing pass " + name)
    return totals, entries, text


def clocks(work):
    totals, entries, _ = complete(work, "track-skew1", 480)
    samples = []
    before = rows(work/"guarded.log")
    after = rows(work/"track-skew1.log")
    pattern = list(product(PHASES, (0, 1), RATES))
    need([t[:3] for t in before] == [t[:3] for t in after] == pattern, "Wrong schedule")
    ack = {rate: [] for rate in RATES}
    recovered = 0
    for old, new, entry in zip(before, after, entries, strict=True):
        phase, damaged, rate, first, sent = new
        name = f"experiments/e2/check_skew.py::test_skew[{phase}-{bool(damaged)}-{rate}]"
        need(entry == f"{name}\t1\t{9405 if damaged else 9407}\tidentical", "Replay mismatch")
        if damaged:
            need(new == old and first == sent == -1, "Released a damaged packet")
            continue
        se0 = 333 + Fraction(phase, 32) + Fraction(2344*1000000, 1000000+rate)
        need(first == ceil(se0-Fraction(1, 2))+20 and sent == 2966, "Missing or mistimed output")
        pause = gap(phase, rate, first)
        need(8 <= pause <= 26, "Invalid turnaround")
        samples.append((pause, phase, rate))
        ack[rate].append(first)
        recovered += old[3] == -1
    need(len(samples) == 240 and recovered == 120, "Wrong comparison")

    def describe(row):
        pause, phase, rate = row
        return dict(chip_clocks=float(pause), phase_in_32nds=phase, ppm=rate)

    return dict(**totals, ppm=RATES, phases_in_32nds=PHASES, clean_released=len(samples),
                recovered_from_guarded=recovered, damaged_released=0, first_uart=2966,
                minimum=describe(min(samples)), maximum=describe(max(samples)), first_oe_by_phase=ack)


def jobs(work, name, count):
    totals, entries, text = complete(work, name, count)
    fields = [t.split() for t in re.findall(r"^\.*TRACK (.*)$", text, re.M)]
    need(len(fields) == count, "Missing job result")
    records = []
    for values, line in zip(fields, entries, strict=True):
        off, fault, size, seed, rate, phase, n, eth, first, sent = values
        offset, size, rate, phase, n, eth, first, sent = map(int, (off, size, rate, phase, n, eth, first, sent))
        need(n > 0 and eth in (0, 1), "Invalid job summary")
        # The driver exits after the PC on no frame, X on a length error,
        # or OSR on a checksum failure. Success drains all 34 store words.
        readback = 2 if fault == "no_eth" else 3 if size != 68 else 76 if eth else 4
        need(line.endswith(f"\t1\t{n+541+readback+2*(sent>=0)}\tidentical"), "Unexpected clocks")
        records.append((offset, fault, size, seed, rate, phase, n, eth, first, sent))
    return totals, records


def payloads(work):
    basic, control = jobs(work, "track-test1", 20)
    expect = [25, 113, 114, 333, 506]
    for off, fault, length, seed, rate, phase, n, eth, first, sent in control:
        clean = length == 68 and fault == "clean"
        need((seed,rate,phase) == ("None",0,1), "Different stimulus")
        need(eth == (length == 68 and fault in ("clean","usb")), "Wrong frame")
        need(first == (off+2364 if fault in ("clean","eth") else -1), "Wrong ACK")
        need(sent == (2966 if clean else -1), "Wrong serial release")
    need([r[0] for r in control[:5]] == expect, "Wrong clean offsets")
    need([(r[0], r[2]) for r in control[5:17]] ==
         [(o, size) for size in (64,67,69,1518) for o in (25,333,506)], "Missing lengths")
    need([r[1] for r in control[17:]] == ["eth","usb","both"], "Missing controls")
    p, cases = jobs(work, "track-patterns1", 180)
    rates = (-2500,0,2500)
    faults = ("wrong_address", "wrong_endpoint", "token_crc", "data1", "usb_crc", "usb_payload",
              "short", "long", "eth_fcs", "eth_payload", "no_usb", "no_eth")
    need([(r[4],int(r[3]),r[0]) for r in cases[:144]] ==
         list(product(rates,range(16),(25,333,506))), "Missing data cases")
    need([(r[4],r[1]) for r in cases[144:]] == list(product(rates,faults)), "Missing fault cases")
    launches = []
    for off, fault, size, seed, rate, phase, n, eth, first, sent in cases:
        bad_frame = fault in ("eth_fcs","eth_payload","no_eth")
        need(eth == (not bad_frame) and (first != -1) == (bad_frame or fault=="clean"),
             "Unexpected independent result")
        if fault == "clean":
            need(sent == max(2966,first+80), "Serial release time")
            launches.append(sent)
        else:
            need(sent == -1, "Fault released")
    need(len(launches) == 144, "Wrong release count")
    return dict(controls=basic, patterns=p, clean_patterns=len(launches), faults_blocked=36,
                sent_after_2966=sum(t>2966 for t in launches), latest=max(launches))


def offsets(work):
    result = {}
    for kind in ("single","dual"):
        stats, cases = jobs(work, "track-"+kind+"1", 482)
        need([c[0] for c in cases] == list(range(25,507)), "Missing starts")
        for off, fault, size, seed, rate, phase, n, eth, first, sent in cases:
            need((fault,size,seed,rate,phase,n) == ("clean",68,"None",0,1,8788), "Wrong offset job")
            if kind == "single":
                need(first == (-1 if eth else off+2364) and sent == -1, "Single verdict")
            else:
                need(eth == 1 and first == off+2364 and sent == 2966, "Lost command")
        result[kind] = dict(**stats, first_ethernet=min(r[0] for r in cases if r[7]),
                            ethernet=sum(r[7] for r in cases), usb=sum(r[8]>=0 for r in cases),
                            released=sum(r[9]>=0 for r in cases))
    for name in ("e1", "base"):
        result[name+"_simulator"] = digest(work/name/"verif/replay/obj_dir/Vreplay_top")
    need(result["e1_simulator"] != result["base_simulator"], "Duplicate control simulator")
    result["paired_reader"] = digest(HERE/"pair_replay.py")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work", type=Path)
    p.add_argument("group", choices=("clocks", "payloads", "offsets"))
    a = p.parse_args()
    print(json.dumps(dict(clocks=clocks, payloads=payloads, offsets=offsets)[a.group](a.work), indent=2))
