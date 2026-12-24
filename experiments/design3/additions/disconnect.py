# SPDX-License-Identifier: Apache-2.0
"""Compare every recorded host and peripheral output with E1's SPI and core model."""
from argparse import ArgumentParser
import csv
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
BASE = "6034bc5cc17e9226092f7fc50cb24db48e83c659"
TRACES = {
    "ethernet": ("86af4b48faafa95cb75d3f98c01e0ed26c1890da0d82a581a551befe7f6f0140", 197579),
    "i2c": ("677639e9060a8b25010dfc81163859a1c742832e8da8a25bdb3b479fcc8df9d6", 228186),
}
HEADER = "cycle stopped cs_n sck mosi miso sda scl eeprom_low mimic_low rd td_p td_n td_oe".split()
SIZE = len(HEADER) - 1


def inputs(build):
    checked = {}
    for line in (build/"sources.sha256").read_text().splitlines():
        expected, name = line.split("  ", 1)
        path = Path(name)
        assert path.name not in checked and sha256(path.read_bytes()).hexdigest() == expected
        checked[path.name] = expected
    assert checked == json.loads((HERE.parent/"bridge/e1-spi.json").read_bytes())["compiled_sha256"]
    return sha256(json.dumps(checked, sort_keys=True).encode()).hexdigest()


def expand(name):
    raw = subprocess.check_output(["git", "show", f"{BASE}:sw/no_host/traces/{name}.csv.gz"], cwd=HERE)
    expected, count = TRACES[name]
    assert sha256(raw).hexdigest() == expected
    lines = csv.reader(gzip.decompress(raw).decode("ascii").splitlines())
    assert next(lines) == HEADER
    data = bytearray()
    previous = None
    last = -1
    cut = transactions = 0
    for row in lines:
        clock, *values = map(int, row)
        assert len(values) == SIZE and all(v in (0, 1) for v in values[:-1]) and values[-1] in (0, 3)
        assert last < clock < count and (last >= 0 or clock == 0)
        if previous is not None:
            data.extend(previous*(clock-last))
        step = bytes(values)
        if step[0]:
            assert step[1] == 1 and step[2] == 0
            if not cut:
                cut = clock
        else:
            assert not cut
            transactions += int(step[1] == 0 and (previous is None or previous[1] == 1))
        last, previous = clock, step
    data.extend(previous)
    assert len(data) == SIZE * count and cut and transactions
    return data, cut, transactions


def run(exe, name):
    data, cut, transactions = expand(name)
    out = subprocess.run([exe], input=data, stdout=subprocess.PIPE, check=True)
    result = json.loads(out.stdout)
    proof = "transmit" if name == "ethernet" else "sda_low"
    assert result["cutoff"] == cut > result["last_access"]
    assert result["clocks"] == len(data)//SIZE and result[proof] > 0
    result.update(transactions=transactions, quiet_clocks=result["clocks"]-cut,
                  trace_sha256=TRACES[name][0], expanded_sha256=sha256(data).hexdigest())
    # Damage a sampled SPI return and a later autonomous output separately.
    damage = {}
    for signal, error in (("miso", "MISO"), ("td_p", "transmit") if name == "ethernet"
                          else ("mimic_low", "output enable")):
        offset = HEADER.index(signal)-1
        clock = 8 if signal == "miso" else next(n for n in range(cut, result["clocks"])
                                              if data[n*SIZE + offset])
        changed = data.copy()
        changed[clock*SIZE+offset] ^= 1
        trial = subprocess.run([exe], input=changed, capture_output=True)
        assert trial.returncode == 1 and trial.stderr.decode().startswith(f"clock {clock}: {error} ")
        damage[signal] = clock
    result["broken_output_rejected"] = damage
    return result


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    p = ArgumentParser(description=__doc__)
    p.add_argument("build", type=Path)
    p.add_argument("executable", type=Path)
    a = p.parse_args()
    source = inputs(a.build)
    receipt = dict(reference=BASE, source=source, circuit="e1", clock_ns=25,
                   monitor=sha256((HERE/"disconnect.cpp").read_bytes()).hexdigest(),
                   driver=sha256(Path(__file__).read_bytes()).hexdigest(),
                   examples={name: run(a.executable.resolve(), name) for name in TRACES})
    print(json.dumps(receipt, indent=2, sort_keys=True))
