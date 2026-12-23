"""Separate variants, same clock, input samples, reference and grading."""

import csv
from multiprocessing import Pool
from pathlib import Path
import sys
from play import read, run, archive, HERE
from score import actual, grade, loadref, fingerprint, ERROR


def unpack(k, words):
    if k == "caliper":
        out = []
        for word in words:
            value = word >> 8
            magnitude = (value & 65535) * (-1 if value & (1 << 20) else 1)
            out.append(
                str(magnitude / 2000) + "in"
                if value & (1 << 23)
                else str(magnitude / 100) + "mm"
            )
        return out
    if k == "wiegand":
        return [word & 1 for word in words]
    if k == "usb_power_delivery":
        driver, _ = archive(k)
        out = []
        bits = []
        for word in words:
            bits.extend(map(int, bin(word)[3:]))
            if word >= 1 << 31:
                continue
            # A half-cell edge at acquisition can hide the first zero.
            # Never repair a payload or bypass the driver's CRC check.
            if bits[:63] == [1, 0] * 31 + [1]:
                bits.insert(0, 0)
            try:
                out.append(driver.packet(bits)[1].hex())
            except ValueError:
                out.append(ERROR)
            bits = []
        return out
    return actual(k, words)


def retry(row):
    k = row["protocol"]
    f = Path(sys.argv[1]) / "work" / (row["id"] + ".npz")
    config, t, v = read(f)
    data = run(k, config, t, v, second=True)
    log = data.decode().splitlines()
    assert log[0] == row["clock"] + " " + row["cycles"]
    f.with_suffix(".second").write_bytes(data)
    got = unpack(k, [int(line.split()[1]) for line in log[1:]])
    want = [x for _, x in loadref(f.with_suffix(".ref"), k, config, t[-1])]
    assert fingerprint(want) == row["ref_sha256"]
    return [
        row["id"],
        k,
        row["outcome"],
        grade(got, want),
        len(got),
        len(want),
        fingerprint(got),
    ]


if __name__ == "__main__":
    with open(HERE / "results.tsv") as f:
        rows = [
            row
            for row in csv.DictReader(f, delimiter="\t")
            if row["protocol"] in sys.argv[2:] and row["expected"] != "-"
        ]
    out = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    out.writerow("id protocol original retry received expected rx_sha256".split())
    with Pool(3) as pool:
        for result in pool.imap(retry, rows):
            out.writerow(result)
            sys.stdout.flush()
