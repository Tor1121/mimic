# SPDX-License-Identifier: Apache-2.0
"""D3Y evidence and classification. Does not require a board or a chip build."""
from collections import Counter
import csv
from io import StringIO
import json

import pytest

import combined as C
import d3y_emulator
import evidence as E
import followup as F
import matrix as M


@pytest.fixture(scope="module")
def combined():
    content = (E.HERE / "all.tsv").read_text()
    full = M.rows_from_table(content)
    actual = {chip: {key: v for key, v in results.items() if key[0] == "D3Y"}
              for chip, results in full.items()}
    raw, groups = C.ledger(actual)
    assert raw == content
    return content, actual, groups


def test_full_ledger(combined):
    content, results, groups = combined
    assert content.startswith((E.HERE / "rows.tsv").read_text())
    table = list(csv.DictReader(StringIO(content), delimiter="\t"))
    assert len(table) == 1036 and all(list(row) == M.HEADER for row in table)
    assert Counter(r["evidence"] for r in table) == {
        "printout": 726, "published": 6, "transcribed": 4, "inferred": 300}
    assert results["main"] == results["candidate-A"]
    assert results["C2"] == results["D2"]
    assert results["C2"] != results["main"]
    total = sum(groups.values(), Counter())
    assert [total[c] for c in M.CHIPS] == [203, 203, 126, 25, 132]
    assert [total[c, "Y"] for c in M.CHIPS] == [83, 83, 16, 0, 16]
    guide = (E.HERE / "README.md").read_text()
    assert C.summary(groups) in guide and M.impacts(groups) in guide


def test_evidence_lines(combined):
    rows = list(csv.DictReader(StringIO(combined[0]), delimiter="\t"))[-92:]
    raw = (E.DEC22 / C.RAW).read_bytes()
    assert len(raw) == 3039
    lines = E.checked(raw, C.DIGEST).splitlines()
    assert lines[0] == "D3Y RP2040 1" and lines[-1] == "D3Y END 092"
    for i, row in enumerate(rows, 1):
        assert row["source"] == f"{C.RAW}:{i+1}"
        assert row["probe"] == "D3Y" and row["evidence"] == "printout"
        assert lines[i] == f"D3Y {i:03d} {row['row']} {row['pico']}"
        assert row["prior"] == (row["C2"] if i <= 44 else row["E1"])
        assert row["alternative"] == row["pico"]
        if i <= 44:
            assert row["alternative"] == row["E1"]
    for i in (12, 24):
        row = rows[i-1]
        high = 1 if i == 12 else 256
        assert row["row"].endswith("-irqwait-auto") and row["host_idle"] == "Y"
        assert row["pico"] == row["E1"] == "35000000"
        assert row["different"] == "main,candidate-A,C2,D2"
        assert all(int(row[c], 16) == 0x35000000 | high for c in M.CHIPS if c != "E1")
        assert rows[i-4]["host_idle"] == "H"  # initial PC alone
        assert all(r["host_idle"] == "Y" for r in rows[i-3:i])


def test_widths_and_hypotheses(combined):
    observed = {r.key: r.observed for r in C.observations()}
    for mode, counts in (("C2", [39, 19, 33, 33]), ("E1", [20, 0, 14, 14]),
                         ("E1-extension", [24, 4, 18, 18])):
        actual = []
        for rule in ("clip", "shift", "fill", "ones"):
            predicted = F.predicted(mode, rule)
            assert set(predicted) == set(observed)
            actual.append(sum(predicted[k] != v for k, v in observed.items()))
        assert actual == counts
    missed = Counter()
    for key, val in list(observed.items())[44:]:
        _, count, optional, old, field = key.split("-")
        count, optional, old, field = int(count), int(optional), int(old, 16), int(field, 16)
        # Independent bit mapping. Test preservation of the lower latch
        # bits even when the side data is zero or the option is disabled.
        result = old
        if not optional or field & 16:
            for bit in range(5-optional):
                index = bit + count - 5
                result = (result & ~(1 << index)) | (((field >> bit) & 1) << index)
        assert val == result
        if combined[1]["E1"]["D3Y", key] != val:
            missed[count] += 1
            assert C.impact(key) == "W"
    assert missed == {6: 10, 7: 10}


def test_altered_capture_and_outputs(combined):
    raw = (E.DEC22 / C.RAW).read_text()
    for changed in (raw[:-8], raw.replace("092 side-", "091 side-"),
                    raw.replace("dirs-irqwait-auto", "levels-irqwait-auto"),
                    raw.replace("RP2040", "RP2350")):
        with pytest.raises(ValueError):
            F.check_log(changed, F.predicted(), "D3Y")
    with pytest.raises(ValueError, match="digest"):
        E.checked(raw.replace("35000000", "35000001", 1).encode(), C.DIGEST)
    with pytest.raises(ValueError, match="unclassified"):
        C.impact("side-5-0-00-00")
    damaged = {c: dict(r) for c, r in combined[1].items()}
    damaged["C2"].pop(("D3Y", "levels-irqwait-auto"))
    with pytest.raises(ValueError, match="missing"):
        C.ledger(damaged)


def test_receipts(tmp_path):
    raw = (E.HERE / "d3y-native.tsv").read_text()
    lines = raw.splitlines()[1:]
    assert len(lines) == 5
    for line in lines:
        name, body = line.split("\t", 1)
        (tmp_path / (name+".tsv")).write_text(body+"\n")
    assert C.receipt(tmp_path) == raw
    bad = tmp_path/"E1.tsv"
    text = bad.read_text()
    for forged in (text*2, text.replace("identical", "failed"), text.replace("\t1\t", "\t0\t"),
                   text.replace("test_d3y", "test_unknown")):
        bad.write_text(forged)
        with pytest.raises(ValueError, match="incomplete"):
            C.receipt(tmp_path)


def test_stopped_emulator():
    digest = "2f3c20d2da1b14b9fac263c962020768342dae07f0d65affdfb2462ebdef939b"
    data = json.loads(E.checked(d3y_emulator.RECEIPT.read_bytes(), digest))
    assert len(data) == 68
    assert d3y_emulator.differences(data) == {"mov": 9, "side-6": 12, "side-7": 12}
    bad = dict(data)
    bad[next(iter(data))] = -1
    with pytest.raises(ValueError, match="bad latch"):
        d3y_emulator.differences(bad)
    data.popitem()
    with pytest.raises(ValueError, match="incomplete"):
        d3y_emulator.differences(data)


def test_full_prediction_vectors():
    # A score by itself cannot distinguish the two sets of 39 misses.
    # On the original chips SM0's later write wins every MOV contest.
    outputs = M.rows_from_table((E.HERE / "all.tsv").read_text())
    c2 = F.predicted("C2")
    basic = c2.copy()
    for key in basic:
        if key.endswith("-lower"):
            basic[key] = 0x100 if key.startswith("pindirs-") else 1
    assert sum(basic[k] != c2[k] for k in basic) == 10
    predictions = (basic, basic, c2, F.predicted("E1"), c2)
    for chip, predicted in zip(M.CHIPS, predictions, strict=True):
        actual = {key: v for (tag, key), v in outputs[chip].items() if tag == "D3Y"}
        assert actual == predicted


def test_d3e_observed_masks_and_irq_races():
    rows = list(csv.DictReader((E.HERE / "all.tsv").read_text().splitlines(), delimiter="\t"))
    edges = {r["row"]: r for r in rows if r["probe"] == "D3E"}
    assert len(edges) == 289
    checked = set()

    def check(name, packed):
        row = edges[name]
        assert row["different"] == "-"
        assert all(int(row[c], 16) == packed for c in ("pico", "prior", *M.CHIPS))
        checked.add(name)

    # The first 26 writes from base 6 reach only 6 and 7 in the low
    # byte. Thereafter the observed byte grows from its low end.
    for n in range(64):
        if n < 2:
            byte = 0x40 * n
        else:
            byte = 0xc0 | ((1 << min(6, max(0, n - 26))) - 1)
        check(f"out-{n:02d}", byte * 0x101)
    for i in range(32):
        k = (i & 7)
        if i & 16:
            k = (1, 2, 3, 0, 5, 6, 7, 4)[k]
        check(f"index-{i:02d}", ((255 ^ (1 << k)) << 8) | (1 << k))

    for a in range(4):
        for b in range(4):
            if a != b:
                for tag in ("set-0", "tie-0", "tie-255", "consume-255"):
                    check(f"{tag}-{a}{b}", 0x1108ff)
                for tag in ("clear-255", "wait-255", "consume-0"):
                    check(f"{tag}-{a}{b}", 0x110800)
    for i in range(8):
        marker = 0x010300 | (1 << ((i + 4) % 8))
        for tag in ("w1c", "force"):
            idle = 0x010100 | ((1 << i) if tag == "w1c" else 0)
            check(f"{tag}-{i}-idle", idle)
            check(f"{tag}-{i}-host", marker)
            check(f"{tag}-{i}-race", idle if tag == "w1c" else marker)
    assert len(checked) == 64 + 32 + 24 + 24 + 36 + 16 + 32
