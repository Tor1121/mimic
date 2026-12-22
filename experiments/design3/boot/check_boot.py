# SPDX-License-Identifier: Apache-2.0
"""Check the independent decoder, archived receipts and exact negative input set."""
from hashlib import sha256
import json
from pathlib import Path

import pytest

from damage import mutations
from examine import expected, inspect, read

HERE = Path(__file__).resolve().parent / "evidence"
REPORTS = {"fast": "7fc3ff018000a601", "live": "0001027effffffaa", "late": "ffffffffffffffff"}


def captures(name):
    home = HERE/name
    return (read(home/"host.bin.gz"), read(home/"device.bin.gz"), json.loads((home/"receipt.json").read_bytes()))


@pytest.mark.parametrize("name", REPORTS)
def test_cold(name):
    h, d, record = captures(name)
    receipt, packets = inspect(h, d, report=REPORTS[name], quick=name == "fast")
    assert receipt == {k: record[k] for k in receipt}
    assert record["status_end"] == packets[-5]["end"]
    if name != "fast":
        assert packets[-2]["k"] + 64 == 1248562
    assert record["configured"] <= record["queued"] < packets[-3]["k"]
    assert [p for _, name, p in record["events"] if name == "SETUP"] == [
        packets[i+1]["value"] for i, pkt in enumerate(packets) if pkt["name"] == "SETUP"]
    assert [p["value"] for p in packets if p["name"] == "SOF"] == list(range(3 if name == "fast" else 15))


def test_late_choice():
    h1, d1, a = captures("live")
    h2, d2, b = captures("late")
    assert b["queued"] - b["status_end"] == 530
    assert a["status_end"] == b["status_end"] == 1206039
    assert a["queued"] == a["configured"] == b["configured"]
    for name in ("host", "device"):
        assert a[name]["setup_sha256"] == b[name]["setup_sha256"]
    # The peripheral first diverges in a firmware write. The host agrees
    # all the way to the first DATA0 payload bit after sync and PID.
    dev = 16*(a["device"]["setup"] + a["queued"]) + 4
    assert d1[:dev] == d2[:dev] and (d1[dev], d2[dev]) == (2, 0)
    first = 16*(a["host"]["setup"] + 1248562)
    assert h1[:first] == h2[:first] and (h1[first], h2[first]) == (8, 4)
    assert all((x["host"]["reads"], x["host"]["writes"]) == (0, 0) for x in (a, b))
    assert a["overlap"] == b["overlap"] == 62
    assert a["frame"] != b["frame"]
    assert [t+28 for t in a["ethernet"]] == b["ethernet"]


def test_edits():
    h, d, record = captures("fast")
    result, packets = inspect(h, d, report=record["report"], quick=True)
    test = json.loads((HERE/"faults.json").read_bytes())
    assert result["session"] == 39768
    assert test["failed"] == {}
    assert test["inputs"] == [sha256(w).hexdigest() for w in (h, d)]
    assert test["controls"] == (len(h)+len(d))//16
    trials = {}
    for name, raw in mutations(h, packets, result["host"]["setup"]):
        assert len(raw) == 16*test["clocks_per_edit"]
        assert name not in trials
        trials[name] = sha256(raw).hexdigest()
    assert len(trials) == len(set(trials.values())) == 104
    assert trials == test["silent"]


@pytest.mark.parametrize("damage", ["mixed", "late", "access", "oe", "direction", "sync", "same_input",
                                      "se1", "bad_eop", "slow", "report", "fcs", "wrong_launch"])
def test_reject(damage):
    h, d, record = captures("fast")
    h, d = bytearray(h), bytearray(d)
    start, remote = record["host"]["setup"], record["device"]["setup"]
    quick, report = True, record["report"]
    if damage == "mixed":
        d = read(HERE/"live/device.bin.gz")
    elif damage == "late":
        h.extend(h[-16:])
    elif damage == "access":
        h[(start+120)*16+4] = 12
    elif damage == "oe":
        h[(start+200)*16+12] ^= 4
    elif damage == "direction":
        d[(remote+200)*16+12] = 12
    elif damage in ("sync", "se1", "bad_eop"):
        t = {"sync": 17328, "se1": 17364, "bad_eop": 17396}[damage]
        for i in range(t, t+4):
            val = 12 if damage == "se1" else 4
            h[(start+i)*16] = d[(remote+i)*16] = d[(remote+i-1)*16+10] = val
    elif damage == "same_input":
        h[(start+17800)*16] ^= 4
    elif damage == "slow":
        quick = False
    elif damage == "report":
        report = "0000000000000000"
    elif damage == "wrong_launch":
        # Replace the final enable word, keeping the rest of the tape identical.
        h[(start-1)*16+6] ^= 1
    else:
        end = record["ethernet"][1]
        for i in range(end-80, end-50):
            h[(start+i-1)*16+10] ^= 48
    with pytest.raises((AssertionError, ValueError)):
        inspect(h, d, report=report, quick=quick)


def test_protocol_counts():
    assert len(expected(False, None)) == 59
    assert len(expected(False, REPORTS["live"])) == 63
    assert len(expected(True, REPORTS["fast"])) == 51
