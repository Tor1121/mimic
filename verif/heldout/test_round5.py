"""Offline registration checks. Expand and pack only invented profiles."""
from collections import Counter, defaultdict
from hashlib import sha256
from io import BytesIO
import re
import subprocess
import json
from zipfile import ZipFile

import pytest

import pool5
import proof5
import round5
from round4 import HERE, rows


def test_all_kept_names_in_order(monkeypatch):
    fixtures = [f"fixture{i}" for i in reversed(range(17))]
    inventory = [[str(i), name, "OOK_TEST", "3", "keep"] for i, name in enumerate(fixtures)]
    inventory.append(["18", "excluded", "OOK_TEST", "3", "prior"])
    monkeypatch.setattr(round5, "rows", lambda _: inventory)
    assert round5.tasks() == sorted(fixtures)
    with pytest.raises(ValueError, match="unknown profile"):
        round5.task("excluded", None)
    for bad in [fixtures[:7], fixtures[:8], fixtures[:15], fixtures + fixtures[:1],
                fixtures + ["../bad"]]:
        monkeypatch.setattr(round5, "pool", lambda: bad)
        with pytest.raises(ValueError):
            round5.tasks()


def test_seeds():
    assert round5.seeds("fixture", 1, 100) == [56, 53, 44]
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
        "safety": 41, "prior": 13, "layout": 6, "family": 29, "keep": 31}
    rebuilt, rules = pool5.review(devices, hits)
    assert rebuilt == decisions
    assert len(rules) == 120
    assert len({rules[n][1] for n in rules if decisions[n] == "keep"}) == 31
    assert len({r[1] for r in rules.values() if r[0] in ("pass", "reference", "family")}) == 31
    assert sum(len(matches) for matches in hits.values()) == 1963
    for n in (77, 139, 160, 228, 253, 348):
        assert decisions[n].startswith("safety:")
    for n in (8, 11, 16, 18, 31):
        assert decisions[n] == "keep"
        assert "Original comment audit" in rules[n][-1]
        assert rules[n][2].startswith(("checksum", "CRC"))
    for n, (decision, family, *_) in rules.items():
        if decision == "family":
            assert any(m < n and rules[m][1] == family and decisions[m] == "keep" for m in rules)
    for n in (32, 69, 79, 152):
        assert decisions[n].startswith("prior:")
    assert decisions[pool5.CONTROL].startswith("prior:")
    hits[2] = range(2)
    with pytest.raises(ValueError, match="review"):
        pool5.review(devices, hits)


def test_reference_and_record_coverage():
    names = round5.pool()
    assert len(names) == len(set(names)) == 31
    assert {"companion_wtr001", "prologue", "ts_ft002"} <= set(names)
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
    for _, name, _, _, controls, field, bounds, reason in rows(HERE / "review5.tsv"):
        assert reason.strip("- ")
        if name in names:
            lo, hi = map(int, bounds.split("-"))
            assert hi - lo >= 2 and field != "-" and controls != "-"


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
    def judge(data):
        return subprocess.CompletedProcess(["judge"], 0, data)
    assert sent(judge(report * 2), 12, "id", 1, [expected]*2)
    assert not sent(judge(report), 12, "id", 1, [expected]*2)
    for result in [b"", wrong, report + wrong, report.replace(b"12", b"11")]:
        assert not sent(judge(result), 12, "id", 1, [expected])
    with pytest.raises(ValueError):
        sent(judge(report), 12, "id", 2, [expected])
    answer = b'{"model":"unit","time":0,"id":1}'
    assert received([expected], answer)
    for bad in [[], [expected] * 2, [dict(expected, id=True)], [{"id": 1}]]:
        assert not received(bad, answer)


def test_brief_only_contains_approved_reference(monkeypatch):
    monkeypatch.setattr(round5, "BASE", "a"*40)
    name = "fixture"
    ref = [name, "private.c", "private-source-hash", "description-hash", "table-hash"]
    review = ["17", name, "pass", name, "CRC", "id", "1-5", "complete"]
    monkeypatch.setattr(round5, "pool", lambda: [name] + [f"other{i}" for i in range(15)])
    monkeypatch.setattr(round5, "rows", lambda p: [ref if p.name == "refs5.tsv" else review])
    monkeypatch.setattr(pool5, "catalogue", lambda work: {17: "private-code"})
    monkeypatch.setattr(pool5, "references", lambda device: (ref, "layout\n", "widths\n"))
    prompt = round5.task(name, None)
    assert "layout\n~~~~" in prompt and "widths\n~~~~" in prompt
    assert all(s in prompt for s in [round5.BASE, "description-hash", "table-hash"])
    assert not any(s in prompt for s in ["private", "records5.tsv", ".cu8", ".json", "proof5.tsv"])
    for leak in ["other3", "test_other3.py", "private.c", "private-source-hash",
                 "case.cu8", "case.json", "refs5.tsv"]:
        monkeypatch.setattr(pool5, "references", lambda _: (ref, leak, "widths"))
        with pytest.raises(ValueError, match="unexpected reference"):
            round5.task(name, None)


def test_pack_only_prompt_and_frozen_export(monkeypatch, tmp_path):
    names = [f"invented{i:02}" for i in range(16)]
    refs = [[n, "hidden.c", "private-hash", "layout-hash", "width-hash"] for n in names]
    reviews = [[str(i), n, "pass", n, "none", "id", "1-5", "fixture"] for i, n in enumerate(names)]
    monkeypatch.setattr(round5, "pool", lambda: names)
    monkeypatch.setattr(round5, "rows", lambda p: refs if p.name == "refs5.tsv" else reviews)
    monkeypatch.setattr(pool5, "catalogue", lambda work: dict(enumerate(names)))
    monkeypatch.setattr(pool5, "references", lambda n: (refs[names.index(n)], "layout", "widths"))

    # Keep this offline test usable in a shallow checkout. The rehearsal uses real Git.
    export = BytesIO()
    with ZipFile(export, "w") as archive:
        for pattern in ["src/*.v", "src/*.vh", "sw/mimic/*.py"]:
            for path in round5.ROOT.glob(pattern):
                archive.write(path, "mimic/" + str(path.relative_to(round5.ROOT)))
        archive.writestr("mimic/docs/fixture.md", "frozen")
        expected = set(archive.namelist()) | {"BRIEF5.md"}

    def git(args, cwd):
        assert cwd == round5.ROOT and args[0] == "git" and "archive" in args
        assert args[-1] == "2e17f740fb854a58653172cb1c84a499c2916902"
        return export.getvalue()

    monkeypatch.setattr(subprocess, "check_output", git)
    (tmp_path / "case.json").write_text("private answer")
    output = tmp_path / "zips"
    monkeypatch.setattr("sys.argv", ["round5.py", "pack", str(tmp_path), str(output)])
    round5.main()
    assert sorted(p.stem for p in output.iterdir()) == names
    for name in names:
        with ZipFile(output / f"{name}.zip") as archive:
            assert set(archive.namelist()) == expected
            assert archive.read("mimic/docs/fixture.md") == b"frozen"
            prompt = archive.read("BRIEF5.md").decode()
            assert prompt == round5.task(name, tmp_path)
            assert name in prompt and not any(n in prompt for n in names if n != name)
            assert "private" not in prompt and "hidden.c" not in prompt
    with pytest.raises(ValueError, match="already exists"):
        round5.pack(tmp_path, output)
    with pytest.raises(ValueError, match="outside"):
        round5.pack(tmp_path, round5.ROOT / "zips")
    originals = {row[0]: row.copy() for row in refs}
    monkeypatch.setattr(pool5, "references", lambda n: (originals[n], "layout", "widths"))
    refs[-1][3] = "changed"
    with pytest.raises(ValueError, match="reference mismatch"):
        round5.pack(tmp_path, tmp_path / "partial")
    assert not (tmp_path / "partial").exists()


def test_reference_before_family_minimum(monkeypatch):
    # Deliberately unordered. The lowest number fails, the next two pass.
    rules = [
        ["8", "later", "pass", "group", "CRC", "id", "1-5", "complete"],
        ["2", "first", "reference", "group", "-", "-", "-", "no bit order"],
        ["6", "next", "pass", "group", "parity", "id", "1-5", "complete"],
        ["9", "alone", "reference", "other", "-", "-", "-", "no CRC rule"],
        [str(pool5.CONTROL), "control", "prior", "-", "-", "-", "-", "reviewed"],
    ]
    devices = {int(r[0]): (r[1], True, "OOK_TEST") for r in rules}
    hits = {n: range(3) for n in devices}
    monkeypatch.setattr(pool5, "rows", lambda _: rules)
    decisions, _ = pool5.review(devices, hits)
    assert [n for n in decisions if decisions[n] == "keep"] == [6]
    assert decisions[8] == "family: group, kept 6"
    rules[2][-1] = ""
    with pytest.raises(ValueError, match="invalid review"):
        pool5.review(devices, hits)


@pytest.mark.parametrize("args", [[], ["pack", ".", "absent"], ["task", "fixture", "."]])
def test_small_pool_stops_before_dispatch(monkeypatch, capsys, args):
    monkeypatch.setattr(round5, "pool", lambda: [f"fixture{i}" for i in range(15)])
    monkeypatch.setattr("sys.argv", ["round5.py", *args])
    with pytest.raises(SystemExit) as error:
        round5.main()
    assert error.value.code == 2
    result = capsys.readouterr()
    assert not result.out and "at least 16 distinct families" in result.err


def test_store_description_matches_frozen_registers():
    for path in [HERE / "BRIEF5.md", round5.ROOT / "docs/held-out-5.md"]:
        text = path.read_text()
        assert all(term in text for term in ("2,048", "two halves", "1,024", "STORE_BANK"))


def test_proofs_cover_all_descriptions_and_integrity_checks():
    proof5.validate()
    proofs = rows(HERE / "proof5.tsv")
    assert len({p[1] for p in proofs}) == len({p[-1] for p in proofs}) == 31
    assert sum(int(p[4]) for p in proofs) == 93
    assert sum(int(p[6]) for p in proofs) == 34
    assert {p[0]: p[5] for p in proofs if p[6] == "0"} == {
        "prologue": "none", "wssensor": "none", "missil_ml0757": "none",
        "maverick_et73x": "identity"}
    for name, _, digest, *_ in proofs:
        text = pool5.description(name)
        assert sha256(text.encode()).hexdigest() == digest
        assert all(line.startswith(("[C] ", "[D] ", "[P] ")) for line in text.splitlines())
        assert any(word in text for word in ("PPM ", "PWM ", "Manchester", "Differential"))
        assert "Report" in text


@pytest.mark.parametrize("column,value", [(1, "short"), (2, "0"*64), (3, "0"*64),
                                           (4, "2"), (5, "none"), (6, "0"), (7, "")])
def test_tampered_proof_fails(monkeypatch, column, value):
    proofs = rows(HERE / "proof5.tsv")
    proofs[0][column] = value
    monkeypatch.setattr(proof5, "rows", lambda p: proofs if p.name == "proof5.tsv" else rows(p))
    with pytest.raises(ValueError, match="invalid proof"):
        proof5.validate()


def test_proof_comparison_requires_all_fields_and_no_fault_event():
    expected = [dict(model="unit", id=5, channel=1)]
    good = [dict(expected[0], protocol=2)]
    proof5.check(good, expected, 2, "id", 5, "")
    proof5.check([], expected, 2, "id", 5, "CRC")
    for events in ([], good*2, [dict(good[0], id=True)], [dict(good[0], protocol=3)],
                   [dict(good[0], channel=2)], [dict(good[0], extra=1)]):
        with pytest.raises(ValueError):
            proof5.check(events, expected, 2, "id", 5, "")
    for fault in ["CRC", "parity", "identity"]:
        with pytest.raises(ValueError):
            proof5.check(good, expected, 2, "id", 5, fault)


def test_description_allowlist_and_tagged_timings(tmp_path, monkeypatch):
    monkeypatch.setattr(pool5, "HERE", tmp_path)
    path = tmp_path / "descriptions5" / "fixture.txt"
    path.parent.mkdir()
    source = tmp_path / "test.c"
    source.write_text("implementation")
    body = ".short_width = 10, // private\n.long_width = 20,\n.decode_fn = private,"
    device = ("fixture", True, "OOK_TEST", source, body)
    for bad in ["[D] ok\nmissing marker\n", "[D] #include\n", "[D] ~~~~\n", "[D] x"]:
        path.write_text(bad)
        with pytest.raises(ValueError):
            pool5.references(device)
    path.write_text("[D] approved\n")
    _, description, table = pool5.references(device)
    assert description == "[D] approved\n"
    assert table == "[D] modulation OOK_TEST\n[D] short_width 10 us\n[D] long_width 20 us\n"


def test_invalid_pulses_cannot_count_as_rejection():
    example = b";pulse data\n;version 1\n;timescale 1us\n100 200\n;end\n"
    assert proof5.valid_pulses(example)
    for replacement in (b"", b"1 0\n", b"100001 1\n", b"1 2\n"*1201, b"wrong\n"):
        assert not proof5.valid_pulses(example.replace(b"100 200\n", replacement))


@pytest.mark.parametrize("args", [[], ["pack", ".", "absent"], ["task", "fixture", "."]])
@pytest.mark.parametrize("base", [None, "", "abc", "A"*40, "g"*40, "a"*40 + "\n"])
def test_missing_registration_stops_before_reading(monkeypatch, capsys, args, base):
    monkeypatch.setattr(round5, "BASE", base)
    monkeypatch.setattr("sys.argv", ["round5.py", *args])
    with pytest.raises(SystemExit) as error:
        round5.main()
    result = capsys.readouterr()
    assert error.value.code == 2 and not result.out and "unset" in result.err


def test_exact_send_and_receive():
    from score5 import sent, received
    one = dict(model="unit", id=1, data=[True, {"count": 3}])
    two = dict(one, data=[False])
    def send(events, expected=None):
        result = subprocess.CompletedProcess(["judge"], 0, "\n".join(map(json.dumps, events)))
        return sent(result, 1, "id", 1, [one] if expected is None else expected)
    event = dict(one, protocol=1)
    assert send([dict(event, time="irrelevant", id=1.0)])
    for bad in [one, dict(event, protocol=True), dict(event, protocol=1.0),
                dict(event, protocol=2), dict(event, id=True), dict(event, model="other"),
                dict(event, extra=1), dict(event, data=[1, {"count": 3}]),
                dict(event, data=[True, {}]), dict(model="unit", protocol=1, id=1)]:
        assert not send([bad])
    assert not send([event, event])
    assert not send([dict(two, protocol=1), event], [one, two])
    for bad in [[], [dict(one, model=" ")], [dict(one, model=True)], [dict(one, protocol=1)],
                [dict(one, time=0)], [one, dict(one, id=2)], [dict(one, id=True)]]:
        with pytest.raises(ValueError):
            send([event], bad)
    answer = "\n".join(map(json.dumps, [one, two]))
    assert received([one, two], answer)
    for bad in [[two, one], [one], [one, one], [one, two, two], [dict(one, extra=0), two]]:
        assert not received(bad, answer)
    for invalid in [None, [None], [dict(one, id=float("nan"))]]:
        with pytest.raises(ValueError):
            received(invalid, answer)


def test_bad_evidence_is_no_control():
    from score5 import received, sent
    intended = [dict(model="unit", id=1)]
    good = '{"model":"unit","id":1,"protocol":1}'
    with pytest.raises(subprocess.CalledProcessError):
        sent(subprocess.CompletedProcess(["judge"], 1, good), 1, "id", 1, intended)
    for bad in [None, "[]", "null", "bad", '{"id":2,"id":1}', '{"time":NaN}', '{"id":Infinity}']:
        with pytest.raises(ValueError):
            sent(subprocess.CompletedProcess(["judge"], 0, bad), 1, "id", 1, intended)
        with pytest.raises(ValueError):
            received(intended, bad)
    for bad in ["", "{}", '{"model":"unit"}', '{"model":"","id":1}', '{"model":1,"id":1}']:
        with pytest.raises(ValueError):
            received(intended, bad)
    assert not received(intended, '{"model":"unit","id":1.000000000000000001}')


def test_no_incomplete_direction():
    from score5 import passes
    cases = [1, 2, 3]
    good = dict.fromkeys(cases, (True, False))
    assert passes(cases, good)
    for pair in [(), (True,), (True, None), (1, 0), (False, False), (True, True), None]:
        assert not passes(cases, good | {2: pair})
    assert not passes(cases, {1: good[1], 2: good[2]})
    assert not passes(cases, good | {4: good[1]})
    for bad in [[], [1, 2], [1, 1, 2]]:
        with pytest.raises(ValueError):
            passes(bad, good)


def test_capture_required_in_both_directions():
    from types import SimpleNamespace
    from score5 import check_capture
    def trace(inputs, enables):
        return SimpleNamespace(inp=inputs, out=[0]*len(inputs), oe=enables, pc=[0]*len(inputs))
    check_capture(trace([0], [1]))
    for bad in [trace([], []), trace([1], [0]), trace([0], [])]:
        with pytest.raises(ValueError):
            check_capture(bad)
    idle = [0]*4
    inputs = [0, 1, 0, 0]
    check_capture(trace(inputs, idle), levels=[1, 0], setup=1, drain=1)
    for bad in [trace(inputs, [0, 0, 0, 1]), trace(inputs[:-1], idle[:-1]),
                trace([1, 1, 0, 0], idle), trace([0, 1, 0, 1], idle), trace(idle, idle)]:
        with pytest.raises(ValueError):
            check_capture(bad, levels=[1, 0], setup=1, drain=1)


@pytest.mark.parametrize("hz", [0, -1, True, 1.5, 48_000_001])
def test_bad_clock(tmp_path, hz):
    import pads5
    with pytest.raises(ValueError):
        pads5.send(tmp_path / "case.ook", [1, 0], [1, 1], hz)
    with pytest.raises(ValueError):
        list(pads5.receive("missing", tmp_path / "case.cu8", hz))


def test_invalid_identifiers_and_missing_process():
    from score5 import sent, passes
    with pytest.raises(ValueError):
        passes([1, 2, 3], dict.fromkeys([True, 2, 3], (True, False)))
    judge = subprocess.CompletedProcess(["judge"], 0, '{"model":"unit","id":1,"protocol":1}')
    for result, number, field, seed in [(None, 1, "id", 1), (judge, True, "id", 1),
                                        (judge, 1, "model", 1), (judge, 1, "id", True)]:
        with pytest.raises(ValueError):
            sent(result, number, field, seed, [dict(model="unit", id=1)])
