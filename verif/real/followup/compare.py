"""Replay one split. Never choose a reader based on its decoded data."""

from multiprocessing import Pool
from pathlib import Path
import csv
import sys
from bench import receive, pd_decode, play, spi_in_range, i2c_in_range
from score import actual, grade, loadref, fingerprint
from evidence import synchronous

BASE = play.HERE
HERE = BASE / "followup"
FAMILIES = ("am230x", "spi", "uart", "i2c", "usb_power_delivery", "caliper", "dmx512")


def table(file):
    with open(file) as source:
        return {r["id"]: r for r in csv.DictReader(source, delimiter="\t")}


def compare(args):
    root, r = args
    n = r["id"]
    k = r["protocol"]
    old = r["outcome"]
    if k not in FAMILIES or r["expected"] == "-":
        return [n, k, r["origin"], old, old, "unchanged", r["received"], r["rx_sha256"]]
    f = root / "work" / (n + ".npz")
    config, t, v = play.read(f)
    lines = f.with_suffix(".rtl").read_text().splitlines()
    words = [int(l.split()[1]) for l in lines[1:]]
    original = actual(k, words)
    assert fingerprint(original) == r["rx_sha256"]
    ref = [x for _, x in loadref(f.with_suffix(".ref"), k, config, t[-1])]
    assert fingerprint(ref) == r["ref_sha256"]
    timing = {"spi": spi_in_range, "i2c": i2c_in_range}.get(k)
    if timing and not timing(t, v, config, int(r["clock"])):
        return [
            n,
            k,
            r["origin"],
            old,
            old,
            "outside timing",
            r["received"],
            r["rx_sha256"],
        ]
    if k == "usb_power_delivery":
        got = pd_decode(words)
    else:
        got = receive(k, config, t, v)
    if k == "i2c" and r["detail"].startswith("wire full"):
        ref = list(synchronous(k, t, v))
        assert ref == original
    new = grade(got, ref)
    status = (
        "same"
        if original == got
        else "gain" if new == "full" and old != "full" else "changed"
    )
    if old == "full" and new != "full":
        status = "loss"
    if old == "part" and (
        new not in ("part", "full") or grade(original, got) not in ("part", "full")
    ):
        status = "loss"
    return [n, k, r["origin"], old, new, status, len(got), fingerprint(got)]


if __name__ == "__main__":
    root = Path(sys.argv[1])
    half = sys.argv[2]
    assert half in ("choose", "evaluate")
    split = table(HERE / "split.tsv")
    rows = table(BASE / "results.tsv")
    jobs = [
        (root, r)
        for n, r in rows.items()
        if split[n]["half"] == half
        and (not sys.argv[3:] or r["protocol"] in sys.argv[3:])
    ]
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(
        "id protocol origin first candidate change received rx_sha256".split()
    )
    with Pool(3) as pool:
        for row in pool.imap(compare, jobs):
            writer.writerow(row)
            sys.stdout.flush()
