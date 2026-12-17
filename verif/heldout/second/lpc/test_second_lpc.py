"""Non-blind second attempt. Round one's target bench plus memory cycles."""
import pytest

from mimic.sim import Sim
from verif.heldout.second.previous import bench_module
from verif.heldout.runs.lpc.lpc_peer import HostModel
from verif.heldout.second.lpc.driver import SOURCE, Target

first = bench_module("runs", "lpc")


class Host(HostModel):
    def _cycle(self, kind, addr, byte=None):
        if kind.startswith("io"):
            yield from super()._cycle(kind, addr, byte)
            return
        write = kind == "mem_write"
        yield 0, 0
        yield 1, 6 if write else 4
        for shift in range(28, -1, -4):
            yield 1, addr >> shift & 15
        if write:
            yield 1, byte & 15
            yield 1, byte >> 4
        yield 1, 15
        yield 1, None
        sync = yield 1, None
        if not write:
            lo = yield 1, None
            hi = yield 1, None
            byte = lo | hi << 4
        tar = [(yield 1, None), (yield 1, None)]
        self.done.append((kind, addr, byte, sync, tar))
        yield 1, None


def bench(period, source=SOURCE):
    host = Host(period=period)
    sim = Sim(pads=host.pads)
    host.sim = sim
    target = Target(sim.host, source)
    sim.run(3 * period)
    return sim, host, target


@pytest.mark.parametrize("n", range(3))
@pytest.mark.parametrize("write", [False, True])
def test_target(n, write):
    content = first.contents()[n]
    sim, host, target = bench(first.PERIOD)
    for kind, addr, data in content:
        op = kind + ("_write" if write else "_read")
        if write:
            host.todo.append((op, addr, data))
        else:
            target.queue(data)
            host.todo.append((op, addr))
        sim.run(24 * first.PERIOD)
        assert target.cycle() == (op, addr, data if write else None)
        assert host.done[-1] == (op, addr, data, 0, [15, 15])
    assert host.contention == 0 and len(host.done) == len(content)
    cycles = first.cycles_of(first.judge(sim))
    assert len(cycles) == len(content)
    for fields, lines in zip(content, cycles):
        expected = first.read_lines(*fields)
        if not write:
            assert lines == expected
            continue
        # Same limit as round one. The judge labels the DATA nibbles TAR.
        assert lines[1:3] == [expected[1].replace("read", "write"), expected[2]]
        tar = [s.split(": ")[1] for s in lines[3:] if s.startswith("TAR, cycle") and "expected" not in s]
        data = fields[2]
        assert tar[:2] == [format(data & 15, "04b"), format(data >> 4, "04b")]


def test_missing_data():
    sim, host, target = bench(first.PERIOD, SOURCE.replace("out pins, 4", "out null, 4"))
    target.queue(0xA5)
    host.todo.append(("mem_read", 0x12345678))
    sim.run(24 * first.PERIOD)
    assert host.done[0][2] != 0xA5
    assert first.judge(sim) != first.read_lines("mem", 0x12345678, 0xA5)


@pytest.mark.parametrize("period", [8, 12, 16, 40])
def test_alternating(period):
    """Exercise direction and address width changes without reloading either SM."""
    sim, host, target = bench(period)
    for kind, addr, data in first.contents()[0]:
        host.todo.append((kind + "_write", addr, data))
        sim.run(24 * period)
        op, address, byte = target.cycle()
        assert (op, address, byte) == (kind + "_write", addr, data)
        target.queue(byte)
        host.todo.append((kind + "_read", addr))
        sim.run(24 * period)
        assert target.cycle() == (kind + "_read", addr, None)
        assert host.done[-1] == (kind + "_read", addr, data, 0, [15, 15])
    assert host.contention == 0


def test_bad_turnaround():
    """The round's wrong peripheral program omits 1111 on the first TAR clock."""
    sim, host, target = bench(first.PERIOD, SOURCE.replace("set pins, 15", "nop"))
    content = first.io_contents()[0]
    for addr, data in content:
        target.queue(data)
        host.todo.append(("io_read", addr))
        sim.run(20 * first.PERIOD)
        assert target.cycle() == ("io_read", addr, None)
    lines = first.judge(sim)
    assert lines != [s for addr, data in content for s in first.read_lines("io", addr, data)]
    assert any("expected 1111" in s for s in lines)
