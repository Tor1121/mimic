"""Non-blind Z80 second attempt with the original board and judge."""
import pytest

from mimic.sim import Sim
from verif.heldout.second.previous import bench_module
from verif.heldout.second.z80.driver import SOURCE, WAIT, WaitBus

first = bench_module("runs2", "z80")


def play(seed, div, waits, source=SOURCE, sequence=None):
    mem, ports, cycles, rng = first.draw(seed)
    if sequence is not None:
        cycles = sequence
    # Make the board take longer than an unextended fetch when waits are requested.
    board = first.Board(mem, ports, 3 * div - 3 + waits * 2 * div, rng)

    def pads():
        if sequence is not None:
            # Keep noise on the bus until just before each sampling edge.
            out = sim.model.pads_out
            if not out & (1 << first.M1):
                ticks = 3
            else:
                ticks = 4 if out & (1 << first.IORQ) else 5
            board.t_acc = (ticks + 2 * waits) * div - 3
        byte = board.pads()
        # Assert from /MREQ or /IORQ. Release between the penultimate
        # and final sampling edges, with two clocks for the synchronizer.
        memory, io, _, _ = board.key
        ticks = (2 if memory else 3) + 2 * waits
        hold = waits and (memory or io) and board.now - board.since < (ticks - 1) * div - 1
        return byte | int(not hold) << WAIT

    sim = Sim(pads=pads)
    board.sim = sim
    bus = WaitBus(sim.host, div, source)
    board.live = True
    start = len(sim.out)
    sim.run(20)
    got = bus.run(cycles, timeout=3000)
    bus.run([first.CLOSING], timeout=3000)
    sim.run(40 * div)
    return sim, start, board, got, cycles, first.expected(mem, ports, cycles)


@pytest.mark.parametrize("index", range(3))
@pytest.mark.parametrize("div,waits", [(2, 0), (2, 1), (5, 0), (5, 1), (5, 3)])
def test_wait(index, div, waits):
    sim, start, board, got, cycles, expected = play(first.SEEDS[index], div, waits)
    lines, reads, writes = expected
    assert first.sigrok(first.wires(sim, start)) == lines
    assert got == reads and board.written == writes and board.clash == 0
    # Check the exact strobe widths, including the automatic I/O wait.
    for pin in (first.RD, first.WR):
        low = sim.wave(pin)[start:]
        edges = [i for i in range(1, len(low)) if low[i] != low[i - 1]]
        assert len(edges) % 2 == 0
        widths = [b - a for a, b in zip(edges[::2], edges[1::2])]
        want = []
        for kind, *_ in cycles + [first.CLOSING]:
            for a, b in first.LOW[kind].get(pin, []):
                want.append((b - a + 2 * waits) * div)
        assert widths == want


def test_ignored_wait():
    source = SOURCE.replace("jmp pin fetch_high", "nop")
    sim, start, _, _, _, expected = play(first.SEED, 5, 1, source)
    assert first.sigrok(first.wires(sim, start)) != expected[0]


@pytest.mark.parametrize("waits", [0, 2])
def test_figures(waits):
    """Round two's consecutive cycles with Tw inserted before T3."""
    div = 5
    cycles = [("fetch", 5), ("mem_rd", 2), ("mem_wr", 6, 0xA5), ("io_rd", 1), ("io_wr", 3, 0x3C)]
    sim, start, board, got, _, (lines, reads, writes) = play(first.SEED, div, waits, sequence=cycles)
    assert first.sigrok(first.wires(sim, start)) == lines
    assert got == reads and board.written == writes and not board.clash
    pos = sim.wave(first.M1).index(0, start)
    for kind, addr, *data in cycles:
        t3 = 6 if kind.startswith("io") else 4
        for half in range(2 * (first.T_STATES[kind] + waits)):
            # During the extension the bus holds the levels just before T3.
            h = half if half < t3 else max(t3 - 1, half - 2 * waits)
            for _ in range(div):
                out, oe = sim.out[pos], sim.oe[pos]
                for pin in (first.M1, first.MREQ, first.IORQ, first.RD, first.WR):
                    low = any(a <= h < b for a, b in first.LOW[kind].get(pin, []))
                    assert out >> pin & 1 == (not low)
                assert out >> first.ADDR & 7 == (0 if kind == "fetch" and h >= 4 else addr)
                if data and h >= 1:
                    assert oe == 255 and out & 255 == data[0]
                else:
                    assert oe == 0
                pos += 1
