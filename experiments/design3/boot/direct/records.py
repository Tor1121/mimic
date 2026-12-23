# SPDX-License-Identifier: Apache-2.0
"""Save and audit all 130 paired continuations without external software."""
from argparse import ArgumentParser
from gzip import compress, decompress
from hashlib import sha256
import json
import lzma
from pathlib import Path
from tempfile import TemporaryDirectory

import cause
from commands import END, HERE, LATE, START, prepare, require
from edges import compare, controls, lines, naks, response, samples
from window import trials

SIZE = (END - START)*16
CHIPS = ("host", "device")


def pack(sweep, internal, out):
    out.mkdir()
    (out/"run.json").write_bytes((sweep/"run.json").read_bytes())
    trace = (internal/"trace.txt").read_bytes()
    require(sha256(trace).hexdigest() == cause.OBSERVATION, "Unexpected SM3 trace")
    (out/"sm3.txt.gz").write_bytes(compress(trace, mtime=0))
    # One host followed by its device, in publication order. A 4 MiB
    # dictionary holds more than two complete pairs.
    archive = out/"tails.xz"
    filters = [dict(id=lzma.FILTER_LZMA2, preset=1, dict_size=4 << 20)]
    with lzma.open(archive, "xb", filters=filters) as stream:
        for key in trials():
            for data in samples(sweep, key):
                require(len(data) == SIZE, "Wrong length")
                stream.write(data)
    print(f"Saved {2*len(trials())*SIZE} bytes in {archive.stat().st_size} bytes")


def reopen(root):
    with TemporaryDirectory() as temp:
        work = Path(temp)
        prepare(work)
        for chip, clocks in zip(CHIPS, (3097, 652), strict=True):
            full = decompress((LATE/f"{chip}.bin.gz").read_bytes())
            (work/f"start.{chip}").write_bytes(full[:16*(START+clocks)])
        for item in (HERE/"evidence").iterdir():
            if item.suffix == ".gz" or item.name == "run.json":
                (work/item.name).write_bytes(item.read_bytes())
        control, signatures = controls(work)
        (work/"run.json").write_bytes((root/"run.json").read_bytes())
        with lzma.open(root/"tails.xz", "rb") as stream:
            for name in trials():
                for who in CHIPS:
                    data = stream.read(SIZE)
                    require(len(data) == SIZE, "Short tape")
                    (work/f"{name}.{who}.gz").write_bytes(compress(data, 1, mtime=0))
            require(not stream.read(1), "Extra data")
        report = compare(work, control, signatures)
        require(report == json.loads((root/"edges.json").read_bytes()), "Different windows")
        trace = decompress((root/"sm3.txt.gz").read_bytes())
        causes = cause.review(trace, report)
        require(causes == json.loads((root/"cause.json").read_bytes()), "Different cause")
        print(f"Checked {report['cases']} wire pairs and {causes['cases']} internal observations")
        challenge(work, trace)


def challenge(work, trace):
    count = 0

    def rejected(fn, *args):
        nonlocal count
        try:
            fn(*args)
        except ValueError:
            count += 1
        else:
            raise ValueError("Accepted damaged data")

    # Call the actual rules, before the digest checks.
    for n, field in ((41900, "pc"), (41900, "irq5"), (41901, "x"), (41908, "mem_write"),
                     (41909, "ahead"), (41910, "lookup"), (41910, "address"),
                     (41911, "engine"), (41912, "stall"), (41913, "write")):
        rows = trace.splitlines()
        k = 1 + (41910-cause.FIRST)*115 + n-41835
        words = rows[k].split()
        i = cause.Signal._fields.index(field)
        words[i] = str(int(words[i]) ^ 1).encode()
        rows[k] = b" ".join(words)
        rejected(cause.verify, b"\n".join(rows)+b"\n")

    good = lines(samples(work, "valid"))
    choices = naks(samples(work, "empty"))
    for edge in (41900, 41907, 41910):
        name = f"valid-{edge}"
        request = ("valid", edge, trials()[name][2])
        normal = samples(work, name)
        for idx, offset, t in ((0, 0, 41920), (1, 10, 41951), (1, 12, 41947),
                               (0, 12, 42500), (1, 4, edge)):
            bad = list(normal)
            m = bytearray(bad[idx])
            m[16*t+offset] ^= 1
            bad[idx] = bytes(m)
            rejected(response, bad, good, choices, request)
    require(count == 25, "Control count")
    print(f"Rejected {count} altered observations")


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--pack", nargs=3, type=Path, metavar=("SWEEP", "OBSERVATIONS", "OUT"))
    p.add_argument("--read", type=Path, default=HERE/"edges")
    a = p.parse_args()
    if a.pack:
        pack(*a.pack)
    else:
        reopen(a.read)
