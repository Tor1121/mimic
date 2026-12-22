"""Bind the SPI setup and every reply sample to the particular routed chip tested."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

if __package__:
    from .bus_oracle import expected, stimuli, SLOT
else:
    from bus_oracle import expected, stimuli, SLOT


HERE = Path(__file__).resolve().parent
WORDS = {"poll": [4, 7], "three": [4, 7, 7, 7], "two": [4, 4]}


def reference(program, first):
    if program not in WORDS or first not in ((0, 1, 2) if program == "poll" else (None,)):
        raise ValueError("Unknown decoder or phase")
    phase, index = 0, 1
    counts, signature = Counter(), sha256()
    for r in stimuli():
        if r is None:
            phase += 1
            index += 1
            continue
        wave = expected(program, phase, *r, first)
        counts["requests"] += 1
        for edge, code in enumerate(wave, 1):
            if code:
                counts[f"endpoint_{code >> 2}_edge_{edge}"] += 1
                break
        else:
            counts["no_reply"] += 1
        pattern = "".join("0123456789abcdef"[n] for n in wave)
        signature.update(f"BUS {index} {r.address} {4*r.a + r.b} {pattern}\n".encode())
        index += SLOT
    return signature.hexdigest(), dict(counts)


def replays(rows, candidate):
    programs = ["two", "poll", "three"] if candidate else ["poll", "three"]
    cases = [("test_addresses", 0, 0)]
    for kind in ("probe", "same_start_times"):
        requests = 7*SLOT if kind == "probe" else 24*128*6*SLOT + 23
        for pg in programs:
            setup = {"two": 109, "poll": 115, "three": 211}[pg]
            cases.append((f"test_{kind}[{pg}]", 1, setup + requests))
    want = "".join(f"check_endpoints.py::{k}\t{n}\t{total}\tidentical\n" for k, n, total in cases)
    got = "".join(row.rsplit("/", 1)[-1]+"\n" for row in rows.splitlines())
    if got != want:
        raise ValueError("Different cases, result or clock count")
    return dict(tests=len(cases), chips=len(cases) - 1, clocks=sum(row[2] for row in cases),
                sha256=sha256(got.encode()).hexdigest())


def match(rtl, gates, digest):
    if not re.fullmatch("[0-9a-f]{64}", digest) or dict(rtl, nl=digest) != gates:
        raise ValueError("Routed result differs from the reference or is for a different layout")


def load(path, programs):
    rows = []
    for line in path.read_text().splitlines():
        if line.startswith(("ERROR", "FATAL")):
            raise ValueError(line)
        if line.startswith("{"):
            rows.append(json.loads(line))
    if [row["program"] for row in rows] != list(programs):
        raise ValueError(f"Missing or repeated decoder in {path}")
    return rows


def collect(control, trial, a, b, routes):
    records = {"main": replays(control.read_text(), False),
               "candidate": replays(trial.read_text(), True)}
    rtl = load(a, ("poll", "three")) + load(b, ("two",))
    for run in rtl:
        pg = run["program"]
        waveform, counts = reference(pg, run["first_sample_phase"])
        if (run["clocks"] != 475159 or run["instructions"] != WORDS[pg] or run.pop("nl") != "rtl"
                or run["counts"] != counts or run["waveform_sha256"] != waveform or run["spi"] < 1
                or not re.fullmatch("[a-f0-9]{64}", run["setup_sha256"])):
            raise ValueError("Pin evidence differs from the expected waveform")
    records["pins"] = rtl
    records["layouts"] = {}
    for q, frozen, candidate in routes:
        if q not in ("40", "47", "48") or q in records["layouts"]:
            raise ValueError("Unexpected or duplicate placement")
        data = load(Path(frozen), ("poll", "three")) + load(Path(candidate), ("two",))
        names = [f"results/base-{q}.json", f"reserve/combined/joined-{q}.json"]
        hashes = [json.loads((HERE.parent / f).read_bytes())["nl_sha256"] for f in names]
        for src, route, nl in zip(rtl, data, [hashes[0], hashes[0], hashes[1]]):
            match(src, route, nl)
        records["layouts"][q] = dict(main=hashes[0], candidate=hashes[1])
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("control", "trial", "a", "b"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--route", dest="routes", nargs=3, action="append", required=True,
                        metavar=("DENSITY", "CONTROL", "CANDIDATE"))
    print(json.dumps(collect(**vars(parser.parse_args())), sort_keys=True, indent=2))
