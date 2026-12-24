# SPDX-License-Identifier: Apache-2.0
"""Check IN source 5, the PULL barrier and FIFO join flags independently."""
import argparse
from pathlib import Path
import re

from check_pico import Model, run_stopped
import on_pico_status as S


def predictions():
    want = {}
    for side in ("tx", "rx"):
        for label, high in (("0n0", False), ("0n1", True), ("1n1", False), ("1n2", True)):
            want[side + label] = (0x15ff if high else 0x1500, 0xffffffff if high else 0, 0x1500)
    want["count"] = (0x15ff, 0x10, 0x20)
    for side, residue in (("left", 0x22334400), ("right", 0x00112233)):
        want[side + "-partial"] = (0x55667788, 0x10, 4)
        want[side + "-ifempty"] = (residue, 0x11, 4)
        want[side + "-nop"] = (residue, 0x11, 4)
        want[side + "-full"] = (0x55667788, 0x10, 4)
    for n, flags in enumerate((0x01000100, 0x01000101, 0x01010100, 0x01010101)):
        want[f"join{n}"] = (flags, 0, 0xc0000 | n << 30)
    return want


def classify(rows):
    refs = predictions()
    names = list(refs)[:8]
    if any(rows[k][1:] != refs[k][1:] for k in names):
        return "inconclusive MOV STATUS or IN NULL control"
    if all(rows[k][0] == refs[k][0] for k in names) and rows["count"] == refs["count"]:
        return "shifted STATUS and counted"
    if all(rows[k][0] == 0x1500 for k in names) and rows["count"] == (0x1500, 0x10, 0x20):
        return "shifted zeroes and counted"
    if all(rows[k][0] == 21 for k in names) and rows["count"] == (21, 0, 0x10):
        return "left ISR and count unchanged"
    return "other result"


def check_log(data):
    lines, expected = data.splitlines(), predictions()
    if (len(lines) != len(expected) + 2 or lines[0] != "D3S RP2040 1"
            or lines[-1] != f"D3S END {len(expected):02d}"):
        raise ValueError("wrong board, version or length")
    rows = {}
    for i, key in enumerate(expected, 1):
        if not re.fullmatch(rf"D3S {i:02d} {key}(?: [0-9a-f]{{8}}){{3}}", lines[i]):
            raise ValueError(f"bad row {i}")
        rows[key] = tuple(int(x, 16) for x in lines[i].split()[3:])
    return rows


def capture(bus, groups=(S.status, S.pulls, S.joins)):
    rows = {}

    def report(name, *values):
        if name in rows:
            raise ValueError(f"duplicate row {name}")
        rows[name] = values

    for group in groups:
        group(bus, report)
    return rows


def emulator():
    return run_stopped(lambda bus: capture(bus, (S.status,)))


def test_model():
    assert capture(Model()) == predictions()


def test_emulator():
    assert emulator() == dict(list(predictions().items())[:9])


def test_status_assembly(tmp_path):
    import json
    import os
    import subprocess
    from mimic.asm import assemble

    source = tmp_path / "status.pio"
    for target in ("rp2040", "0"):
        code = f".pio_version {target}\n.program probe_status\nin status, 8\n"
        source.write_text(code)
        encoded = subprocess.check_output([os.environ["PIOASM"], "-o", "json", source])
        program, = json.loads(encoded)["programs"]
        assert program["pioVersion"] == 0
        assert [int(i["hex"], 16) for i in program["instructions"]] == [S.IN5]
        assert assemble(code)["probe_status"].instructions == [S.IN5]


def test_checker():
    import pytest

    rows = predictions()
    log = ["D3S RP2040 1"]
    for i, (key, values) in enumerate(rows.items(), 1):
        log.append(f"D3S {i:02d} {key} " + " ".join(f"{v:08x}" for v in values))
    log.append("D3S END 21")
    data = "\n".join(log)
    assert check_log(data) == rows
    assert classify(rows) == "shifted STATUS and counted"
    with pytest.raises(ValueError):
        check_log(data.replace("tx0n1", "rx0n1"))
    for sample, count, expected in ((0x1500, (0x1500, 0x10, 0x20), "shifted zeroes and counted"),
                                    (21, (21, 0, 0x10), "left ISR and count unchanged")):
        for k in list(rows)[:8]:
            rows[k] = (sample, *rows[k][1:])
        rows["count"] = count
        assert classify(rows) == expected


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, nargs="?")
    parser.add_argument("--emulator", action="store_true")
    args = parser.parse_args()
    if args.capture and args.emulator:
        parser.error("choose a capture or --emulator")
    if args.capture:
        got = check_log(args.capture.read_text())
        print("21 Pico observations")
    elif args.emulator:
        got = emulator()
        print("9 stopped-machine observations on the unmodified emulator")
    else:
        port = Model()
        got = capture(port)
        print(f"21 predictions, {port.sim.model.cycle} model clocks, no Pico")
    want = predictions()
    if list(got) != list(want)[:9 if args.emulator else 21]:
        raise ValueError("missing, extra or misordered rows")
    print("IN source 5", classify(got))
    failed = False
    for name, values in got.items():
        if values != want[name]:
            print(name, "predicted", *(f"{v:08x}" for v in want[name]),
                  "observed", *(f"{v:08x}" for v in values))
            failed = True
    if failed:
        raise SystemExit(1)
