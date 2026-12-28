"""All lines in this file are synthetic. Never publish them as evidence."""

import pytest

import results as r


def planted():
    lines = ["PICO-DMA 2"]
    for j, f, load, mode, bits in r.CASES:
        timed = j in r.LIMITS
        size = 80000 if j == "capacity" else 1 if timed else 1000
        n = 10000 if timed else 4
        loops = (r.WINDOW[j] or size + 32) * f // 4
        idle = (loops * 4 + 10) * n
        usb = mode in ("normal", "high")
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
            idle + n * (busy + 100) if mode == "poll" else 0,
            64 // bits * n if usb else 0,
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
        lines.append(f"CASE {j} {f} {load} {mode} {bits} {fields} PASS")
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
        text.replace(" 1 normal", " 0 normal"),
        text.replace("high 16", "normal 16"),
        text.replace("poll 32", "poll 8"),
        text.replace("core1=0", "core1=1"),
        text.replace("irq=40000", "irq=20000"),
        text.replace("PICO-DMA 2", "PICO-DMA 1"),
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
    d = r.parse(text)["fs", 48, 1, "normal", 32]
    assert r.times(d, 48) == (r.Q(13, 48), r.Q(14, 48), r.Q(31, 48))
    assert r.costs(d) == (2, 264, 104, 160, 0, 160)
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
    key = (j, 48, 0, *(("normal", 32) if j in r.USB else ("base", 0)))
    d = r.parse(planted())[key]
    for t in (inside, outside):
        d.update(min=t, mid_lo=t, mid_hi=t, max=t)
        if t == inside:
            r.validate(*key, d)
        else:
            with pytest.raises(ValueError, match="miss count"):
                r.validate(*key, d)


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
    assert "fs 48 1 normal 32 1 2000.00 2.0000 264.0000 104.0000 160.0000" in capsys.readouterr().out
    path.write_bytes(wire)
    with pytest.raises(SystemExit):
        r.main([str(path)])


def test_comparison_accounts_for_every_exchange():
    from pathlib import Path

    from test_mimic import COST
    from traffic import FAST

    def verify(md):
        table = md[md.index("| Job |") : md.index("## What goes over SPI?")].split("\n\n")[0]
        rows = [line.split("|") for line in table.splitlines()][2:]
        assert len(rows) == len(r.JOBS)
        for row, job in zip(rows, r.JOBS, strict=True):
            setup, message, reply = COST[job]
            assert len(row) == 9        # the board's columns: test_readings.py
            best = min(path[1][2] for path in FAST[job].values())
            assert row[3].strip() == f"{message[2]:,} → **{best:,}**"
            for pair in [(setup, message), *FAST[job].values()]:
                for transactions, nbytes, clocks in pair:
                    assert clocks <= nbytes * 8
                    assert f"**{transactions:,} / {nbytes:,} / {clocks:,}**" in md
            if job in r.LIMITS:
                mhz = 40 if job == "ping" else 48
                worst = max(reply) if isinstance(reply, list) else reply
                assert float(row[5].split()[0]) == round(worst / mhz, 4 if job in ("memory",) else 3)

    md = (Path(__file__).parents[2] / "docs/pico-dma.md").read_text()
    verify(md)
    for before, after in [
        ("41,000", "41,008"),
        ("11.475", "11.45"),
        ("91 / 393", "92 / 393"),
        ("2,008", "8,008"),
        ("32,088", "32,080"),
    ]:
        with pytest.raises(AssertionError):
            verify(md.replace(before, after))


def test_poll_cost_and_winner():
    rows = r.parse(planted())
    assert len(rows) == 70
    assert len([k for k in rows if k[0] in r.USB]) == 48
    d = rows["fs", 48, 1, "poll", 16]
    assert r.costs(d) == (0, 104, 104, 0, 1746, 1746)
    assert r.costs(dict(d, total=d["total"] + 20000))[-1] == 1748
    for field, bad in [("core1", d["total"] - 1), ("irq", 1), ("handler", 1)]:
        with pytest.raises(ValueError):
            r.validate("fs", 48, 1, "poll", 16, dict(d, **{field: bad}))
    assert r.best(rows, "fs") == (125, "normal", 32)
    assert r.best(rows, "fs", (48,)) == (48, "normal", 32)
    # A better quiet time alone must not hide a worse loaded bound.
    rows["fs", 48, 0, "poll", 16].update(min=9, mid_lo=9, mid_hi=9, max=9)
    assert r.best(rows, "fs", (48,)) == (48, "normal", 32)
    d.update(min=11, mid_lo=11, mid_hi=11, max=11)
    assert r.best(rows, "fs") == (48, "poll", 16)
    d.update(late=1, max=31)
    assert r.best(rows, "fs") == (125, "normal", 32)


def test_uf2_digest():
    import hashlib
    from pathlib import Path

    here = Path(__file__).parent
    digest = hashlib.sha256((here / "pico_dma.uf2").read_bytes()).hexdigest()
    assert digest in (here.parents[1] / "docs/pico-dma.md").read_text()


def test_traffic_arithmetic():
    from traffic import Exchange, cost

    single = Exchange(bytes(1001))
    quad = Exchange(bytes(1001), lanes=4, gap=464)
    assert cost([single]) == (1, 1001, 8008)
    assert cost([quad]) == (1, 1001, 2008)
    assert cost([single, quad]) == (2, 2002, 10016)
    quad.gap = 0
    assert cost([quad]) == (1, 1001, 2008)
    quad.tx = bytes(1000)
    assert cost([quad]) != (1, 1001, 2008)


def test_deadline_failure_keeps_valid_alternatives(tmp_path, capsys):
    path = tmp_path / "miss.txt"
    lines = planted().splitlines()
    key = ("fs", 125, 1, "normal", 32)
    index = 1 + r.CASES.index(key)
    lines[index] = lines[index].replace("max=31 late=0", "max=79 late=1").replace("PASS", "FAIL")
    lines[-1] = "END PICO-DMA FAIL"
    path.write_text("\n".join(lines))
    assert r.main([str(path)]) == 1
    report = capsys.readouterr().out
    assert "BEST_AT fs 125 normal 16" in report
    assert "BEST fs 125 normal 16" in report
    assert "BEST fs 125 normal 32" not in report
    assert "0.632000 1" in report
