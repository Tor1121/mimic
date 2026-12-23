"""Compare the reports to the frozen table and exercise each new profile."""

import sys
from pathlib import Path
from compare import BASE, HERE, table, play, FAMILIES, fingerprint
from bench import receive, pd_decode


def check_boundaries(root, final, previous):
    """Diagnostic checks only. Never change the reference or the grade."""
    import numpy as np
    from evidence import sensor
    from score import loadref

    # The experimental SPI stream matched by value, but was a byte early.
    path = root / "work/777.npz"
    c, t, v = play.read(path)
    _, _, _, _, lengths = play.stimulus("spi", c, t, v)
    ticks = dict(zip(t, np.cumsum([0, *lengths])))
    assert v[0] == 2 and ticks[498] == 885 and ticks[500] == 889
    edges = t[1:-1][(v[1:] & 6 == 2) & (v[:-1] & 2 == 0)]
    assert list(np.histogram(edges, bins=[0, 87, 226, 366, 500])[0]) == [7, 8, 8, 8]
    ref = loadref(path.with_suffix(".ref"), "spi", c, t[-1])
    assert [ticks[start] for start, byte in ref] == [246, 494, 739]
    assert [byte for start, byte in ref] == [0x35] * 3
    experiment = path.with_suffix(".second").read_text().splitlines()[1:]
    assert [int(line.split()[0]) for line in experiment] == [149, 397, 644]
    print("777 previous experimental first byte at tick 149, reference starts at 246")

    # Two failed scores include more valid replies than annotated.
    for n, count in (("29", 10), ("44", 3)):
        path = root / "work" / (n + ".npz")
        c, t, v = play.read(path)
        pulses = [reply for reply in sensor(c[0], t, v) if reply[1]]
        ref = [
            event for _, event in loadref(path.with_suffix(".ref"), "am230x", c, t[-1])
        ]
        assert receive("am230x", c, t, v) == pulses and len(pulses) == count
        assert len(ref) < len(pulses) and final[n]["second"] == "wrong"
        print(n, len(ref), "annotated replies,", count, "checksum-valid replies read")

    pairs = [
        (previous[n], r)
        for n, r in final.items()
        if n in previous and r["protocol"] == "spi"
    ]
    recovered = [r for p, r in pairs if p["retry"] != "full" and r["first"] == "full"]
    assert len(recovered) == 16 and all(r["second"] == "full" for r in recovered)
    print(
        "Earlier experimental full reads absent here",
        [
            n
            for n, r in previous.items()
            if r["retry"] == "full" and final[n]["second"] != "full"
        ],
    )


def main(root):
    first = table(BASE / "results.tsv")
    previous = table(BASE / "second.tsv")
    split = table(HERE / "split.tsv")
    candidates = {}
    for h in ("choose", "evaluate"):
        rows = table(HERE / (h + ".tsv"))
        assert set(rows) == {n for n, s in split.items() if s["half"] == h}
        assert sum(row["origin"] == "hardware" for row in rows.values()) == 278
        candidates.update(rows)
    final = table(HERE / "comparison.tsv")
    assert set(final) == set(first) == set(split) == set(candidates)
    causes = table(HERE / "causes.tsv")
    assert len(causes) == 260
    assert set(causes) == {
        n
        for n, r in first.items()
        if r["origin"] == "hardware" and r["outcome"] != "full"
    }
    for n, r in final.items():
        candidate = candidates[n]
        if n in causes:
            assert all(r[key] == value for key, value in causes[n].items())
        if candidate["change"] in ("unchanged", "outside timing", "same"):
            assert candidate["rx_sha256"] == first[n]["rx_sha256"]
        assert r["first"] == first[n]["outcome"]
        assert r["half"] == split[n]["half"]
        if r["first"] == "full":
            assert r["second"] == "full"
            if r["second"] == candidate["candidate"]:
                assert candidate["rx_sha256"] == first[n]["rx_sha256"]
        if r["first"] == "part":
            assert r["second"] in ("part", "full")
        assert candidate["change"] != "loss", n
        assert candidate["candidate"] == r["second"]
    check_boundaries(root, final, previous)
    for k in FAMILIES:
        options = [
            n
            for n, r in candidates.items()
            if r["protocol"] == k
            and r["change"] == "gain"
            and split[n]["half"] == "choose"
        ]
        assert options, k
        n = min(options, key=lambda i: int(first[i]["cycles"]))
        path = root / "work" / (n + ".npz")
        config, t, v = play.read(path)
        if k == "usb_power_delivery":
            words = [
                int(line.split()[1])
                for line in path.with_suffix(".rtl").read_text().splitlines()[1:]
            ]
            clean = pd_decode(words)
            # Corrupt a bit after the preamble and ordered set.
            words[3] ^= 1 << 12
            broken = pd_decode(words)
            assert "ERR" in broken
        else:
            clean = receive(k, config, t, v)
            stuck = v.copy()
            if k in ("spi", "i2c"):
                stuck ^= 1  # invert the data input, preserving the clock
            else:
                stuck[:] = v[0]
            broken = receive(k, config, t, stuck)
        assert clean and fingerprint(clean) == candidates[n]["rx_sha256"]
        assert broken != clean
        print(k, n, "damage broke the clean match")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
