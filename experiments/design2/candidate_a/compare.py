"""Check every byte, verdict and simulator receipt before publishing a comparison."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import zlib

if __package__:
    from . import lengths
else:
    import lengths


def audit(main, trial, first=64, last=1518):
    if main != trial:
        raise ValueError("The receivers gave different results")
    index, total, body, fcs = 0, 0, 0, 0
    for size in range(first, last + 1):
        sent = lengths.frame(size)
        broken = lengths.bad_frame(sent)
        changed = [i for i, (x, y) in enumerate(zip(broken, sent)) if x != y]
        if len(changed) != 1 or (sent[changed[0]] ^ broken[changed[0]]).bit_count() != 1:
            raise ValueError(f"Expected a single-bit error at length {size}")
        if changed[0] < size - 4:
            body += 1
        else:
            fcs += 1
        for verdict, expected in enumerate((broken, sent)):
            # Decode the wire recording independently of the test's serializer.
            length = int.from_bytes(main[index:index+2], "little")
            flag = main[index+2:index+3]
            data = main[index+3:index+3+size]
            if length != size or data != expected or flag != bytes([verdict]):
                raise ValueError(f"Wrong packet or verdict at length {size}, record {verdict}")
            # The residue tests the FCS as part of the received frame.
            if (zlib.crc32(data) == 0x2144DF1C) != bool(verdict):
                raise ValueError(f"CRC disagreement at length {size}")
            index += size + 3
            total += size
    if index != len(main) or first > last:
        raise ValueError("Wrong size or empty range")
    n = last - first + 1
    return dict(first=first, last=last, lengths=n, received_bytes=total,
                accepted=n, rejected=n, flipped_data=body, flipped_fcs=fcs,
                sha256=sha256(main).hexdigest())


def replay(rows, log, tests):
    items = rows.splitlines()
    if not tests or len(items) != len(tests):
        raise ValueError("Incomplete list of replays")
    total, digest = 0, sha256()
    for item, test in zip(items, tests):
        path, chips, clocks, result = item.split("\t")
        if path.rsplit("/", 1)[-1] != test or result != "identical" or chips != "1" or int(clocks) <= 0:
            raise ValueError(f"Invalid replay for {test}")
        total += int(clocks)
        digest.update(f"{test}\t{chips}\t{clocks}\t{result}\n".encode())
    n = len(tests)
    summary = f"replayed on the Verilog: {n} tests, {n} chips, {total} clocks"
    if log.splitlines().count(summary) != 1 or not re.search(rf"^{n} passed in [^\n]+\s*\Z", log, re.M):
        raise ValueError(f"Missing successful replay of all {n} cases")
    return dict(tests=n, clocks=total, replay_sha256=digest.hexdigest())


def report(paths):
    def read(key, suffix):
        return Path(str(paths[key]) + suffix)

    def result(key, cases):
        return replay(read(key, ".tsv").read_text(), read(key, ".log").read_text(), cases)

    def sweep(sizes):
        return [f"check_lengths.py::test_each_length[{k}]" for k in sizes]

    main = read("main40", ".bin").read_bytes()
    trial = read("follow48", ".bin").read_bytes()
    data = dict(packets=audit(main, trial), sweep={}, spi={})
    full = sweep(range(64, 1519))
    edges = sweep([64, 65, 1517, 1518])
    packets = main[:2*(64 + 65 + 6)] + main[-2*(1517 + 1518 + 6):]
    for mode in ("main40", "follow48", "off40", "fixed48"):
        spi = [f"check_lengths.py::test_spi_recovery[{k}]" for k in ("short", "partial", "over", "fcs")]
        if mode == "follow48":
            spi.append("check_switch.py::test_switch_and_block")
        key = mode + "_spi"
        if mode in ("main40", "follow48"):
            data["sweep"][mode] = result(mode, full)
        else:
            spi.extend(edges)
            if read(key, ".bin").read_bytes() != packets:
                raise ValueError(f"Four edge cases differ in {mode}")
        data["spi"][mode] = result(key, spi)
    return data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("main40", "follow48", "main40_spi", "follow48_spi", "off40_spi", "fixed48_spi"):
        parser.add_argument(name, type=Path, help="common path before .log, .tsv and .bin")
    print(json.dumps(report(vars(parser.parse_args())), indent=2, sort_keys=True))
