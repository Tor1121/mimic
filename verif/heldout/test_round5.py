"""Offline registration checks. Rank only invented keys, never the actual pool."""
from collections import Counter, defaultdict
from hashlib import sha256
import re

import pytest

import pool5
import round5
from round4 import HERE, rows


def test_fixture_order_and_no_replacement():
    fixtures = [f"fixture{i}" for i in reversed(range(10))]
    order = [2, 6, 1, 3, 0, 9, 5, 4]
    assert round5.draw("0" * 64, fixtures) == [f"fixture{i}" for i in order]
    for bad in ["0" * 63, "0" * 65, "A" * 64, "g" * 64, "0" * 64 + "\n"]:
        with pytest.raises(ValueError):
            round5.draw(bad, fixtures)
    for bad in [fixtures[:7], fixtures + fixtures[:1]]:
        with pytest.raises(ValueError):
            round5.draw("0" * 64, bad)


def test_round_gate(monkeypatch):
    signature = "01" * 48
    randomness = sha256(bytes.fromhex(signature)).hexdigest()
    response = dict(round=1, signature=signature, randomness=randomness)
    monkeypatch.setattr(round5, "ROUND", None)
    with pytest.raises(ValueError, match="unset"):
        round5.beacon(response)
    monkeypatch.setattr(round5, "ROUND", 35045812)
    assert round5.when().isoformat() == "2026-12-22T12:00:00+00:00"
    monkeypatch.setattr(round5, "ROUND", 1)
    assert round5.beacon(response) == randomness
    for change in [dict(round=2), dict(randomness="0"*64), dict(signature="00")]:
        with pytest.raises(ValueError):
            round5.beacon(response | change)


def test_seeds():
    assert sorted(round5.seeds("fixture", 5, 7)) == [5, 6, 7]
    with pytest.raises(ValueError):
        round5.seeds("fixture", 1, 2)


def test_matching_requires_exact_answers_and_single_protocol():
    event = b'{"protocol":17,"time":"ignored","model":"unit","id":4}\n'
    answer = pool5.messages(b'{"time":"other","model":"unit","id":4}')
    assert pool5.identify(event, answer) == 17
    for bad in [b"", event + event, event.replace(b"4", b"3"),
                event.replace(b'"protocol":17,', b"")]:
        assert pool5.identify(bad, answer) is None
    assert pool5.identify(event + event.replace(b"17", b"18"), answer * 2) is None


def test_full_inventory_and_review():
    round5.verify_chip()
    devices, hits, decisions = {}, {}, {}
    for num, name, mod, count, decision in rows(HERE / "inventory5.tsv"):
        n = int(num)
        assert n not in devices
        devices[n] = name, decision != "disabled", mod
        if count != "-":
            hits[n] = range(int(count))
        decisions[n] = decision
    assert set(devices) == set(range(1, 428)) - {5, 9, 27, 28, 65, 66}
    assert Counter(d.split(":")[0] for d in decisions.values()) == {
        "disabled": 56, "other modulation": 160, "fewer than three": 85,
        "safety": 35, "prior": 9, "layout": 6, "family": 33, "keep": 37}
    rebuilt, rules = pool5.review(devices, hits)
    assert rebuilt == decisions
    assert len(rules) == 120
    assert len({rules[n][1] for n in rules if decisions[n] == "keep"}) == 37
    assert decisions[pool5.CONTROL].startswith("prior:")
    hits[2] = range(2)
    with pytest.raises(ValueError, match="review"):
        pool5.review(devices, hits)


def test_reference_and_record_coverage():
    names = round5.pool()
    assert len(names) == len(set(names)) == 37
    refs = rows(HERE / "refs5.tsv")
    assert sorted(r[0] for r in refs) == names
    for _, path, *hashes in refs:
        assert path.endswith(".c") and len(hashes) == 3
        assert all(re.fullmatch("[0-9a-f]{64}", h) for h in hashes)
    records = defaultdict(list)
    for name, capture, digest, answer, answer_hash in rows(HERE / "records5.tsv"):
        assert capture.startswith("tests/") and capture.endswith((".cu8", ".cs8", ".cs16"))
        assert capture.rsplit(".", 1)[0] + ".json" == answer
        assert all(re.fullmatch("[0-9a-f]{64}", h) for h in (digest, answer_hash))
        records[name].append(digest)
    assert records.keys() == set(names) | {"oregon_scientific_sl109h"}
    for digests in records.values():
        assert len(digests) == 3 and sorted(set(digests)) == digests
    for _, name, _, _, lines, field, bounds in rows(HERE / "review5.tsv"):
        if name in names:
            lo, hi = map(int, bounds.split("-"))
            assert hi - lo >= 2 and field != "-" and lines != "-"


def test_extract_is_comment_only(tmp_path):
    source = tmp_path / "fixture.c"
    source.write_text("/*\nlayout\n@fn private\n*/\nimplementation\n")
    body = ".short_width = 10, // not for writer\n.long_width = 20,\n.decode_fn = private,"
    assert pool5.extract(source, body, "OOK_TEST", "2") == (
        "layout\n", "modulation OOK_TEST\nshort_width 10 us\nlong_width 20 us\n")
    for lines in ["2-5", "5", "3", "2,2"]:
        with pytest.raises(ValueError):
            pool5.extract(source, body, "OOK_TEST", lines)
    with pytest.raises(ValueError):
        pool5.extract(source, body.replace("20", "private"), "OOK_TEST", "2")


def test_verdicts_use_one_comparison_for_good_and_wrong():
    from score5 import sent, received
    expected = {"model": "unit", "id": 1}
    report = b'{"protocol":12,"model":"unit","id":1}\n'
    wrong = report.replace(b'":1}', b'":2}')
    assert sent(report * 2, 12, "id", 1, expected)
    for result in [b"", wrong, report + wrong, report.replace(b"12", b"11")]:
        assert not sent(result, 12, "id", 1, expected)
    with pytest.raises(ValueError):
        sent(report, 12, "id", 2, expected)
    answer = b'{"model":"unit","time":0,"id":1}'
    assert received([expected], answer)
    for bad in [[], [expected] * 2, [dict(expected, id=True)], [{"id": 1}]]:
        assert not received(bad, answer)


def test_brief_only_contains_approved_reference(monkeypatch):
    name = "fixture"
    ref = [name, "private.c", "private-source-hash", "comment-hash", "table-hash"]
    review = ["17", name, "family", name, "3-4", "id", "1-5"]
    monkeypatch.setattr(round5, "pool", lambda: [name])
    monkeypatch.setattr(round5, "rows", lambda p: [ref if p.name == "refs5.tsv" else review])
    monkeypatch.setattr(pool5, "catalogue", lambda work: {17: "private-code"})
    monkeypatch.setattr(pool5, "references", lambda device, lines: (ref, "layout\n", "widths\n"))
    prompt = round5.task(name, None)
    assert "layout\n~~~~" in prompt and "widths\n~~~~" in prompt
    assert all(s in prompt for s in [round5.BASE, "comment-hash", "table-hash"])
    assert not any(s in prompt for s in ["private", "records5.tsv", ".cu8", ".json"])
