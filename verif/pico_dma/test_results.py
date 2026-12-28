"""All lines in this file are synthetic. Never publish them as evidence."""

import pytest

import results as r


def planted():
    lines = ["PICO-DMA 1"]
    for j, f, load in r.CASES:
        timed = j in r.LIMITS
        size = 80000 if j == "capacity" else 1 if timed else 1000
        n = 10000 if timed else 4
        loops = (r.WINDOW[j] or size + 32) * f // 4
        idle = (loops * 4 + 10) * n
        usb = j in ("ls", "fs")
        busy = load * 100
        t = int(f * {"memory": 1, "ping": 11, "can": 2.5, "ls": 2, "fs": 0.25}.get(j, 0)) | int(timed)
        args = [
            n,
            size,
            loops,
            n * 2000,
            idle,
            idle + n * (4 + busy),
            idle + n * (4 + busy + usb * 160),
            2 * n * usb,
            72 * usb,
            busy,
            busy,
            t,
            t,
            t,
            t,
            0,
            0,
        ]
        fields = " ".join(f"{k}={v}" for k, v in zip(r.KEYS, args, strict=True))
        lines.append(f"CASE {j} {f} {load} {fields} PASS")
    return "\n".join(lines + ["END PICO-DMA PASS"])


@pytest.mark.parametrize("field", r.KEYS)
def test_out_of_range_and_malformed(field):
    import re

    for value in ("-1", "1.0", "99999999999999", "", "1x"):
        with pytest.raises(ValueError):
            r.parse(re.sub(r"\b" + field + "=[0-9]+", field + "=" + value, planted()))


def test_framing_and_identity():
    text = planted()
    lines = text.splitlines()
    for bad in (
        text[:-1],
        text + text,
        "\n".join(lines[1:]),
        text.replace(lines[1], lines[2]),
        text.replace(" 125 ", " 124 "),
        text.replace(" 1 n=", " 0 n="),
        text.replace("units=", "loops="),
        text.replace("PASS", "FAIL", 1),
        text.replace("10000 ", "9999 "),
        text.replace("busy_max=100", "busy_max=99"),
        text.replace("irq=20000", "irq=19999"),
        text.replace("min=13 ", "min=15 "),
    ):
        with pytest.raises(ValueError):
            r.parse(bad)


def test_measurements_and_miss():
    text = planted().replace(
        "mid_hi=13 max=13 late=0 errors=0 PASS", "mid_hi=15 max=31 late=1 errors=0 FAIL"
    )
    with pytest.raises(ValueError, match="final verdict"):
        r.parse(text)
    text = text.replace("END PICO-DMA PASS", "END PICO-DMA FAIL")
    d = r.parse(text)["fs", 48, 1]
    assert r.times(d, 48) == (r.Q(13, 48), r.Q(14, 48), r.Q(31, 48))
    assert r.costs(d) == (2, 264, 104, 160)
    assert r.costs(dict(d, total=d["dma"] - 1))[-1] == r.Q(-1, 10000)
    for change in ("late=0", "late=5000", "late=10001"):
        with pytest.raises(ValueError):
            r.parse(text.replace("late=1 ", change + " "))


@pytest.mark.parametrize(
    "j,inside,outside",
    [
        ("memory", 165, 167),
        ("ping", 461, 459),
        ("can", 97, 95),
        ("can", 167, 169),
        ("ls", 65, 63),
        ("ls", 207, 209),
        ("fs", 9, 7),
        ("fs", 29, 31),
    ],
)
def test_limits(j, inside, outside):
    d = r.parse(planted())[j, 48, 0]
    for t in (inside, outside):
        d.update(min=t, mid_lo=t, mid_hi=t, max=t)
        if t == inside:
            r.validate(j, 48, 0, d)
        else:
            with pytest.raises(ValueError, match="miss count"):
                r.validate(j, 48, 0, d)


def test_firmware_arithmetic(tmp_path):
    import ctypes
    import subprocess
    from pathlib import Path

    lib = tmp_path / "deadlines.so"
    subprocess.run(
        ["cc", "-shared", "-fPIC", "-I", str(Path(__file__).parent), "-x", "c", "-", "-o", str(lib)],
        input=b"""#include "deadlines.h"
        int accepts(int j, int t, int f) { return on_time(j,t,f); }
    """,
        check=True,
    )
    accepts = ctypes.CDLL(str(lib)).accepts
    for j, (lo, hi) in r.LIMITS.items():
        for f in (48, 125):
            for t in range(12 * f):
                assert accepts(r.JOBS.index(j), t, f) == (t >= lo * f and (hi is None or t <= hi * f))


def test_save_stops_on_fail_and_preserves_bytes(monkeypatch, capsys, tmp_path):
    import io

    import save

    buf = io.BytesIO()
    wire = b"CASE bad\r\nEND PICO-DMA FAIL\r\n"
    save.save(io.BytesIO(wire + b"other"), buf)
    assert buf.getvalue() == wire
    clock = iter([0, 1, 9999])
    monkeypatch.setattr(save.time, "monotonic", lambda: next(clock))
    with pytest.raises(TimeoutError):
        save.save(io.BytesIO(), buf)
    path = tmp_path / "run.txt"
    path.write_text(planted())
    assert r.main([str(path)]) == 0
    assert "fs 48 1 1 2000.00 2.0000 264.0000 104.0000 160.0000" in capsys.readouterr().out
    path.write_bytes(wire)
    with pytest.raises(SystemExit):
        r.main([str(path)])


def test_comparison_accounts_for_every_exchange():
    from pathlib import Path

    from test_mimic import COST

    def verify(md):
        rows = [line.split("|") for line in md.splitlines() if line.startswith("| ")][2:]
        assert len(rows) == len(r.JOBS)
        for row, job in zip(rows, r.JOBS, strict=True):
            setup, message, reply = COST[job]
            assert len(row) == 8 and not row[2].strip()
            assert row[3].strip() == f"{message[2]:,}"
            for transactions, nbytes, clocks in (setup, message):
                assert clocks == nbytes * 8
                assert f"**{transactions:,} / {nbytes:,} / {clocks:,}**" in md
            if job in r.LIMITS:
                mhz = 40 if job == "ping" else 48
                worst = max(reply) if isinstance(reply, list) else reply
                assert float(row[4].split()[0]) == round(worst / mhz, 4 if job in ("memory",) else 3)

    md = (Path(__file__).parents[2] / "docs/pico-dma.md").read_text()
    verify(md)
    for before, after in [("41,000", "41,008"), ("11.475", "11.45"), ("91 / 393", "92 / 393")]:
        with pytest.raises(AssertionError):
            verify(md.replace(before, after))
