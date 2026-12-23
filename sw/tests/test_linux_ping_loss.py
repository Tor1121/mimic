"""Replay two live IPv6 TAP captures without a device or wall-clock timing.

See flow/reports/linux-ping-loss-2026-12-23.md. The FIFO cases are
historical controls. The Linux check on main must answer every request.
"""
from pathlib import Path

import pytest

from mimic.peers_eth import Cable
from test_eth_ping import eth_ping
from test_ethernet_rx import RD, TD, bursts, frame_in, pair
from test_ping_second_reply import Finished, Line
from test_ping_store import check_reply
from util import Bench


@pytest.mark.parametrize("missing", [2, 4])
@pytest.mark.parametrize("store", [False, True], ids=["fifo", "store"])
def test_linux_ping_loss(monkeypatch, missing, store):
    path = Path(__file__).with_name("data") / f"linux_ping_{missing}.txt"
    pending, dispatch, frames = [], [], []
    for row in path.read_text().splitlines()[1:]:
        ready, enqueue, data = row.split()
        frame = bytes.fromhex(data)
        pending.append((int(ready), frame))
        dispatch.append(int(enqueue))
        frames.append(frame.ljust(60, b"\0"))

    echoes = [i for i, f in enumerate(frames) if f[12:14] == b"\x08\x00"]
    assert [int.from_bytes(frames[i][40:42], "big") for i in echoes] == [1, 2, 3, 4, 5]
    arp = next(f for f in frames if f[12:14] == b"\x08\x06")
    delivered, queued_at = [], []

    class Peer:
        def read(self):
            # Echo 1 follows ARP resolution, one service tick later with
            # the store. The cable is busy either way.
            if pending and pending[0][0] <= b.model.cycle:
                if pending[0][1] == frames[echoes[0]] and not delivered:
                    return None
                return pending.pop(0)[1]

        def write(self, frame):
            delivered.append(b.model.cycle)

    def note(what, frame):
        if what == "on the line to the chip":
            queued_at.append(b.model.cycle)

    starts, lost, reads, arms = [], [], [], []

    def pads():
        m = b.model
        if "start" in m.mrx_did:
            starts.append((m.cycle, m.sm[0].pc, m.crc_owner if m.crc_en else None))
        if "bit lost" in m.mrx_did:
            lost.append(m.cycle)
        return line.pads()

    driver = eth_ping.ConcurrentEthernet if store else eth_ping.Ethernet

    class Observed(driver):
        def poll(self):
            got = super().poll()
            if got is not None:
                reads.append((b.model.cycle, *got))
            return got

        def listen(self):
            super().listen()
            arms.append(b.model.cycle)

    monkeypatch.setattr(eth_ping, driver.__name__, Observed)
    cable = Cable(seed=4)
    line = Line(Peer(), cable, lambda: line.clocks >= dispatch[-1] + 10000)
    line.note = note
    b = line.b = Bench(pads=pads, mid=lambda: cable.sample() << RD)
    with pytest.raises(Finished):
        eth_ping.run(b.host, TD, RD, wait=line.step, store=store)

    assert not pending and not line.waiting and not cable.busy()
    assert queued_at == dispatch and line.to_chip == frames
    assert len(starts) == len(reads) == len(arms) - 1 == len(frames) == 13
    assert delivered[0] < dispatch[echoes[0]] and delivered[-1] < dispatch[-1]

    i = echoes[missing - 1]
    assert i == echoes[missing - 2] + 1
    start, pc, owner = starts[i]
    end, data, good = reads[i]
    tx = bursts(pair(b))
    previous, wave = tx[missing - 1]  # ARP is burst zero
    assert previous < start < previous + len(wave)
    if store:
        assert arms[i] < previous and not lost
        assert [(f, ok) for _, f, ok in reads] == [(f, True) for f in frames]
    else:
        assert pc in (0, 1) and owner == 3
        assert reads[i - 1][0] < start < arms[i] < end
        assert any(start < clock < arms[i] for clock in lost)
        assert not good and len(data) == {2: 41, 4: 42}[missing]
        assert all(reads[k][1:] == (frames[k], True) for k in echoes if k != i)

    expected = [arp] + [frames[k] for k in echoes if store or k != i]
    assert len(tx) == len(delivered) == len(expected)
    for (_, wave), request in zip(tx, expected):
        check_reply(frame_in(wave), request)
    print(driver.__name__, "RX start, poll, bytes, good, rearm",
          [(s[0], t, len(f), ok, a) for s, (t, f, ok), a in zip(starts, reads, arms[1:])])
    print("TX start, delivered", [(s, t) for (s, _), t in zip(tx, delivered)])
