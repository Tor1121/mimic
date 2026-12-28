"""Offline fixtures for the stopped-tick experiment."""
import io
from pathlib import Path
import sys

import pytest

BASE = Path(__file__).resolve().parents[2]/"verif/silicon/pairs"
sys.path.insert(0, str(BASE))
import step_pairs as host
from check import load, Bus, lock


def test_idle_guard_and_cleanup():
    b = 0x50200000
    rst = 0x4000c000

    class Fake:
        resets = 0

        def __init__(self):
            self.regs = {rst+8: 1024}
            for i in range(4):
                r = b+200+24*i
                self.regs.update({r: 65536, r+4: 0x1f000, r+8: 0xc0000, r+20: 0x14000000})
            self.pc = 0

        def __getitem__(self, addr):
            if addr == b+216:
                return self.pc              # not zeros, as on the Pico of December 26
            return self.regs.get(addr, 0)

        def __setitem__(self, addr, data):
            if addr == b+216:
                self.pc = data
            elif addr == rst+0x2000:
                assert data == 1024
                self.resets += 1
                self.__init__()
            elif addr == rst+0x3000:
                assert data == 1024
            else:
                assert b <= addr < b+0x140
                self.regs[addr] = data

    regs = Fake()
    initial = regs.regs.copy()
    scope = load(type("Stub", (), {"settle": None})())
    scope["mem32"] = regs

    def interrupt(k):
        regs[b] = 1
        regs[b+200] = 0
        raise KeyboardInterrupt

    scope["trial"] = interrupt
    for addr in (b, b+48, b+200, b+200+24*3+20):   # running, a flag, a clock, a pin setting
        regs[addr] = initial.get(addr, 0) ^ 1
        with pytest.raises(ValueError):
            scope["batch"]([0])
        assert regs.pc == regs.resets == 0
        regs[addr] = initial.get(addr, 0)
        regs.regs = initial.copy()
    with pytest.raises(KeyboardInterrupt):
        scope["batch"]([0])
    assert regs.resets == 1 and regs.regs == initial


def test_model_and_missing_witnesses():
    _, table = host.expected()
    bench = load(Bus("pair-test", None, lock.Mimic))
    for k in (0, 40, 126, 400, 845, 1180, 2100, 4199):
        # Column 1 is the rule that the Pico confirmed. The model has it now.
        assert bench["trial"](k) == table[k][0][1]
    old = {tuple(r.split("\t")[:2]) for r in (BASE/"prior.tsv").read_text().splitlines()}
    new = set()
    for _, steps in table:
        new.update(zip(steps, steps[1:]))
    missing = set()
    for row in (BASE/"missing.tsv").read_text().splitlines():
        a,b,k,t = row.split()
        assert table[int(k)][1][int(t)-1:int(t)+1] == [a,b]
        missing.add((a,b))
    assert missing == new-old
    for op, flag in (("in", "P"), ("out", "R")):
        assert any(a.startswith(op+"/") and "/past/" in a and flag in a.split("/")[-1]
                   and b.startswith(op+"/") for a,b in missing)


def test_capture_and_compare(capsys):
    source, table = host.expected()

    class Replay:
        def execute(self, code):
            if code == source:
                return ""
            left, right = map(int, code.removeprefix("batch(range(").removesuffix("))\n").split(","))
            return "".join(f"{i} {t} {table[i][0][0]}\n"
                           for i in range(left, right) for t in range(2))

    log = io.StringIO()
    host.collect(Replay(), source, log)
    raw = log.getvalue()
    assert not host.compare(raw, table)
    capsys.readouterr()
    with pytest.raises(ValueError):
        host.compare(raw[:-10], table)
    changed = raw.replace("0 1 456666666", "0 1 446666666", 1)
    assert host.compare(changed, table)
    text = capsys.readouterr().out
    assert "tick 2 out/x" in text and "repeat mismatch" in text and "1 outside all" in text


def test_open_rules_and_fast_coverage():
    _, table = host.expected()
    assert len({tuple(values[j] for values,_ in table) for j in range(5)}) == 5
    assert sum(len(set(values)) > 1 for values,_ in table) == 84
    assert sum(int(values[0].split()[-1]) > 0 for values,_ in table) == 840
    prior = {tuple(r.split("\t")[:2]) for r in (BASE/"prior.tsv").read_text().splitlines()}
    extra = (BASE/"fast-extra.tsv").read_text().splitlines()
    assert len(extra) == 55
    for row in extra:
        a,b,k,status = row.split()
        assert int(k) % 5 == 0 and 0 <= int(k) < len(table)
        assert status == ("old" if (a,b) in prior else "missing")


def test_the_pico_follows_one_rule(capsys):
    """Read on December 26. The model without that rule misses 84 cases."""
    _, table = host.expected()
    assert host.compare((BASE / "readings-2026-12-26.txt").read_text(), table)
    lines = capsys.readouterr().out.splitlines()
    assert lines[-7:-2] == ["model 84 different", "past-threshold 0 different", "count-past-32 80 different",
                            "takes-32 72 different", "to-null 56 different"]
    assert lines[-2:] == ["0 outside all rules, 0 repeat mismatches", "whole-file fit past-threshold"]
