"""Check a continuous run against the same packets and the SRAM port transcript."""
from hashlib import sha256
import json
from pathlib import Path

if __package__:
    from . import compare, lengths
else:
    import compare
    import lengths


def order():
    for k in range(1518 - 64 + 1):
        n = 64 + k // 2 if k % 2 == 0 else 1518 - k // 2
        yield n, 1
        yield n, 2


def pair(n):
    raw = lengths.frame(n)
    return lengths.encode(lengths.bad_frame(raw), False) + lengths.encode(raw, True)


def verify(cases, data, log, original=None):
    lines = log.splitlines()
    by_mode = {1: {}, 2: {}}
    frames = index = ptr = refreshes = writes = reads = 0
    for size, mode in cases:
        if mode not in by_mode or size in by_mode[mode]:
            raise ValueError("Repeated frame pair or unknown mode")
        count = 2*(size + 3)
        raw = data[index:index+count]
        if raw != pair(size):
            raise ValueError(f"Byte or verdict changed at length {size} in mode {mode}")
        by_mode[mode][size] = raw
        index += count
        for _ in range(2):
            w = size // 2 + 2
            refreshes += int(ptr < w)
            r = int(ptr < w) + 1 + (size + 1) // 2
            ptr = (size + 1) // 2
            writes += w
            reads += r
            frames += 1
            if frames > len(lines) or lines[frames-1] != f"{frames} {w} {r}":
                raise ValueError(f"Unexpected memory activity in frame {frames}")
    if not frames or len(lines) != frames or index != len(data):
        raise ValueError("Incomplete or extra run")
    summary = dict(frames=frames, writes=writes, reads=reads, refreshes=refreshes,
                   access_sha256=sha256(log.encode()).hexdigest(),
                   data_sha256=sha256(data).hexdigest())
    if original is not None:
        for mode, stream in by_mode.items():
            recording = b"".join(stream[n] for n in sorted(stream))
            summary[f"setting_{mode}"] = compare.audit(original, recording)
    return summary


def collect(folder, original):
    def replays(stem):
        log = folder / stem
        return compare.replay(log.with_suffix(".tsv").read_text(), log.with_suffix(".log").read_text(),
                              [f"check_live.py::test_{stem}"])

    path = folder / "sweep"
    report = verify(order(), path.with_suffix(".bin").read_bytes(), path.with_suffix(".access").read_text(),
                    original.read_bytes())
    report["replay"] = replays("sweep")
    sample = [(n, mode) for n in (65, 1518, 64, 1517) for mode in (1, 2)]
    report["probe"] = verify(sample, (folder / "probe.bin").read_bytes(), (folder / "probe.access").read_text())
    report["probe"]["replay"] = replays("probe")
    failure = (folder / "old.tsv").read_text()
    if ("check_live.py::test_old\t1\t" not in failure or "DIFFERENT:" not in failure or
            "early read in frame 1 at 34 with 34 writes" not in failure):
        raise ValueError("The old driver did not trigger the expected control")
    report["old"] = dict(frame=1, address=34, writes=34)
    report["monitor_sha256"] = sha256(Path(__file__).with_name("watch_reads.sv").read_bytes()).hexdigest()
    return report


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("original", type=Path, help="main40.bin from the original driver")
    print(json.dumps(collect(**vars(p.parse_args())), indent=2, sort_keys=True))
