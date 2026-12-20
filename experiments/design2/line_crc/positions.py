"""Exercise every data and checksum bit of the two eight-byte requests."""
from check_both import FIRST, SECOND, collect, link, put


def test_all_corruptions_and_the_next_frame():
    for first in [True, False]:
        sim, a, b, rx = link()
        expected = [], []
        for where in range(64):
            expected[0].append(put(a, FIRST, fault=where if first else None))
            expected[1].append(put(b, SECOND, fault=None if first else where))
        expected[0].append(put(a, FIRST))
        expected[1].append(put(b, SECOND))
        assert all(ok != first for _, ok in expected[0][:-1])
        assert all(ok == first for _, ok in expected[1][:-1])
        assert collect(sim, a, b, rx, 1024) == expected


def test_receiver_phase():
    # All four possible offsets of a tick on the programmed checker's clock.
    for shift in range(4):
        sim, a, b, rx = link(128)
        sim.run(shift)
        first = put(a, FIRST, bit=127)
        second = put(b, SECOND, bit=129)
        assert collect(sim, a, b, rx) == ([first], [second])


def test_spi_reads_while_both_lines_are_busy():
    sim, a, b, rx = link(417, spi=True)
    expected = [], []
    b.quiet(1, bit=412)
    for ka, kb in [(None, None), (48, None), (None, 1), (10, 63), (None, None)]:
        expected[0].append(put(a, FIRST, bit=422, fault=ka))
        expected[1].append(put(b, SECOND, bit=412, fault=kb))
    assert collect(sim, a, b, rx, 600) == expected
