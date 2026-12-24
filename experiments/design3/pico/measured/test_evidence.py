# SPDX-License-Identifier: Apache-2.0
"""Read both unchanged hardware logs. Never open a board or regenerate predictions."""
from collections import Counter
import json

import pytest

import evidence as E
import emulator_compare
import matrix as M


@pytest.fixture(scope="module")
def all_rows():
    return E.archive()


def test_sources(all_rows):
    for name, size, endings in ((E.RAW, 14160, 507), (E.EXTRA, 4457, 0), (E.FLAGS, 404, 0)):
        raw = (E.DEC22 / name).read_bytes()
        assert len(raw) == size
        assert raw.count(b"\r\n") == endings
        with pytest.raises(ValueError, match="digest"):
            E.checked(raw[:-1], E.HASHES[name])
    assert len(all_rows) == len(set(r.source for r in all_rows)) == 944
    assert Counter(M.support(r) for r in all_rows) == {
        "printout": 634, "transcribed": 4, "published": 6, "inferred": 300,
    }
    assert Counter(r.group for r in all_rows) == {
        "D3": 106, "D3S": 21, "D3E": 289, "D3X": 62, "D3T": 16, "D3P": 50,
        "D3F2": 72, "restart": 4, "delay": 3, "TXSTALL": 5, "reserved": 6,
        "corners": 6, "IN": 4, "random": 300,
    }


def test_supplied_file_line_numbers(all_rows):
    logs = {name: E.read(name).splitlines() for name in (E.RAW, E.EXTRA)}
    seen = Counter()
    for r in all_rows:
        name, number = r.source.split(":")
        if name not in logs:
            continue
        seen[name] += 1
        fields = logs[name][int(number) - 1].split()
        if r.group in ("restart", "delay"):
            assert int(fields[-1]) == r.observed
        elif r.group == "D3T":
            assert fields[:2] == [r.group, r.key]
            assert tuple(map(int, fields[2:])) == r.observed
        else:
            assert [fields[0], fields[2]] == [r.group, r.key]
            words = tuple(int(v, 16) for v in fields[3:])
            assert words == (r.observed if r.group == "D3S" else (r.observed,))
    assert seen == {E.RAW: 494, E.EXTRA: 129}


def test_original_predictions(all_rows):
    cases = [r for r in all_rows if r.group.startswith("D3")]
    assert len(cases) == 616
    assert Counter(r.group for r in cases if not E.same(r.group, r.prediction, r.observed)) == {
        "D3": 8, "D3E": 33, "D3X": 31, "D3P": 12,
    }
    assert Counter(r.group for r in cases if r.alternative is not None
                   and not E.same(r.group, r.alternative, r.observed)) == {
        "D3X": 18, "D3P": 16, "D3T": 16, "D3F2": 12,
    }
    assert {r.key: r.observed for r in cases if r.group == "D3" and r.observed != r.prediction} == {
        "mov": 1, "hold-mov": 1, "live-mov": 0x30003, "side7": 0x83, "indexed": 0x10,
        "indexed-data": 0x33, "movdirs": 0, "wait-jmp1": 0,
    }
    assert [r.observed for r in cases if r.group == "D3T"] == [(0, 10, 11, 9, 10)] * 16
    assert [r.observed for r in all_rows if r.group in ("restart", "delay")] == [0, 1, 1, 1, 0, 1, 0]
    assert all(r.observed == 0x101031 for r in cases if r.key.startswith("fifo-"))
    branches = [r for r in cases if r.group == "D3P"]
    assert all(r.observed == r.prediction for r in branches[:20])
    assert all((r.observed ^ r.prediction) in (0, 1 << 31) for r in branches)
    separating = [r for r in branches if r.prediction != r.alternative]
    assert len(separating) == 4 and all(r.observed == r.prediction for r in separating)


def test_damage():
    raw, extra = E.read(E.RAW), E.read(E.EXTRA)
    for text in (raw[:-8], raw.replace("01 tx0n0", "01 tx0n1"), raw.replace("small-6", "small-7"),
                 raw.replace("D3T 12 0 10", "D3T 12 0 11"), raw.replace("Pico W", "other")):
        with pytest.raises(ValueError):
            list(E.recent(text, extra))
    for text in (extra[:-8], extra.replace("must be 1 1", "must be 1 0"),
                 extra.replace("r2-d4-b0-10", "r2-d4-b0-11"),
                 extra.replace("mov-resume-after", "mov-resume-before")):
        with pytest.raises(ValueError):
            list(E.recent(raw, text))


def test_matrix(all_rows):
    data = (E.HERE / "rows.tsv").read_text()
    outputs = M.rows_from_table(data)
    fresh, groups = M.compare(all_rows, outputs)
    assert fresh == data
    assert outputs["candidate-A"] == outputs["main"]
    guide = (E.HERE / "README.md").read_text()
    assert M.summary(groups) in guide
    assert M.impacts(groups) in guide
    for row in all_rows:
        tag, key = row.group, row.key
        if tag.startswith("D3"):
            assert outputs["C2"][tag, key] == row.prediction
            expected = row.alternative if tag in ("D3P", "D3X", "D3T") else row.prediction
            assert outputs["D2"][tag, key] == expected
        if tag == "D3T":
            assert outputs["main"][tag, key] == outputs["E1"][tag, key] == row.prediction
    bad = [(r.group, r.key) for r in all_rows if not E.same(
        r.group, outputs["E1"][r.group, r.key], r.observed)]
    assert bad == [("D3", "side7"), ("D3E", "small-6"), ("D3E", "small-7"),
                   ("restart", "sm0"), ("restart", "sm1")]
    removed = outputs["C2"].pop(("D3", "mov"))
    assert removed == 2
    with pytest.raises(ValueError, match="missing"):
        M.compare(all_rows, outputs)
    with pytest.raises(ValueError, match="duplicate"):
        M.rows_from_table(data + data.splitlines()[1] + "\n")


def test_mixed_files(tmp_path):
    (tmp_path / "D3.json").write_text(json.dumps(["D2", {"mov": 2}]))
    with pytest.raises(ValueError, match="mixed chip"):
        M.load_trace(tmp_path, "main")
    bad = tmp_path / "receipt.tsv"
    for line in ("a\t1\t3\tDIFFERENT\n", "a\t0\t0\tidentical\n", "a\t1\t3\tidentical\n" * 2):
        bad.write_text(line)
        with pytest.raises(ValueError, match="failed or duplicate"):
            M.read_receipt(bad)


def test_replay_receipts():
    records = (E.HERE / "native.tsv").read_text().splitlines()
    assert records[0] == "chip\ttest\tinstances\tclocks\tstatus"
    assert len(records) == 1 + 318 * len(M.CHIPS)
    groups = {c: [] for c in M.CHIPS}
    for line in records[1:]:
        chip, result = line.split("\t", 1)
        groups[chip].append(result)
    guide = (E.HERE / "README.md").read_text()
    for c, logs in groups.items():
        n, instances, clocks = M.check_receipt(logs, c)
        assert (n, instances) == (318, 352)
        assert f"{c} {clocks:,}" in guide
    with pytest.raises(ValueError, match="incomplete"):
        M.check_receipt(groups["main"][:-1], "main")


def test_stopped_emulator():
    saved = E.checked(emulator_compare.RECEIPT.read_bytes(),
                      "8002ed97785ec698f0b745639cc578c99bc144281884b1d695c519024bb4b5d6")
    results = json.loads(saved)
    board, prior = emulator_compare.summarize(results)
    assert board == {"D3": 23, "D3S": 0, "D3E": 72, "D3X": 5, "D3P": 10}
    assert prior == {"D3": 23, "D3S": 0, "D3E": 41, "D3X": 12, "D3P": 10}
    assert sum(board.values()) == 110
    assert results["D3"]["mov"] == 2 and results["D3"]["hold-mov"] == 1
    assert results["D3X"]["mov0-stopped"] == results["D3X"]["out0-stopped"] == 9
    results["D3P"].pop("dirs-priority")
    with pytest.raises(ValueError, match="incomplete"):
        emulator_compare.summarize(results)
