"""A phase step that can turn a boundary into a data bit."""
from collections import deque

from eth_10base_t import edges
from long_frame import RD, listen
from mimic.sim import Sim
from test_ethernet_store_rx import packet


def shifted(raw, displacement):
    # 192 units per ns. A half clock is exactly 2,000 units.
    for ns, value in edges(raw):
        delta = -displacement if ns < 6900 else displacement
        yield 97800 + int(192 * (ns + delta)), value


def test_step():
    raw = packet(64)
    events = deque()
    level = time = 0

    def sample():
        nonlocal level, time
        while events and events[0][0] <= time:
            _, level = events.popleft()
        time += 2000
        return level << RD

    board = Sim(pads=sample, mid=sample, spi=True)
    port = listen(board.host)
    for index, displacement in enumerate([7.25, 7.5, 7.25]):
        if index:
            port.listen()
        time = 0
        assert level == 0 and not events
        events.extend(shifted(raw, displacement))
        board.run(3600)
        assert not events
        damaged = bytes([raw[0] ^ 0x20]) + raw[1:]
        expected = (damaged, False) if displacement == 7.5 else (raw, True)
        assert port.poll_raw() == expected
        assert port.poll_raw() is None
