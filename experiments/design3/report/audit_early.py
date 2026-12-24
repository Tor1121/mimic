# SPDX-License-Identifier: Apache-2.0
"""Check page arbitration and the two live Ethernet queues during ACK."""
from collections import Counter
from json import dumps
from struct import pack

from mimic import regs
from mimic.sim import Sim

from repeat import arm
from retry_bench import FRAMES, WINDOW, RetryingEndpoint


def monitor(sim, peer):
    """Watch one poll only. The host remains completely silent."""
    model = sim.model
    original = model._plan
    counts = Counter()
    header, tail, lookups, enqueued = [], [], [], []
    linked, input_words, writes = [], [], []

    def plan(bus):
        assert bus is None
        decisions = original(bus)
        fetch, service = decisions[4:6]
        if fetch:
            kind, addr = fetch
            if kind == "look":
                assert not addr % 2
                lookups.append(addr // 2)
                counts["lookup_with_page_active"] += int(model.pg_busy)
            else:
                assert kind == "page"
        if service == "look_tx":
            enqueued.append(peer.now)
        return decisions

    def trace(cycle, out, oe):
        t = peer.now
        if 2 in model.linked:
            input_words.append((t, model.linked[2]))
        if 3 in model.linked:
            linked.append((t, model.linked[3]))
        if model.last[2].push:
            writes.append(model.last[2].push_data)
        for sm, changes in ((0, header), (3, tail)):
            effect = model.last[sm]
            assert not effect.txstall
            if effect.pins_mask & 0x30:
                assert effect.pins_mask & 0x30 == 0x30
                changes.append((t, (out >> 4) & 3))
        counts["encoder_wait"] += int(model.last[2].rxstall)
        counts["watchdog"] += sum(int(effect.wdt_fire) for effect in model.last)

    model._plan = plan
    sim.model_bus.trace = trace
    sim.run(WINDOW)
    model._plan = original
    sim.model_bus.trace = None
    row = peer.rows[-1]
    assert counts["watchdog"] == 0
    report = [v for t, v in input_words if t < row["ack_K"]][-2:]
    assert b"".join(pack("<I", v) for v in report) == peer.data
    if "ethernet_enable" not in row:
        assert not any((header, tail, linked, lookups, enqueued, writes))
        return
    assert 0 < counts["lookup_with_page_active"] < 192
    assert lookups == list(range(832, 1024)) and len(enqueued) == 192
    assert len(header) == 960 and len(tail) == 322 and len(linked) == 20
    assert writes == [v for t, v in linked]
    assert tail[0][0] == header[-1][0] + 2 == row["ethernet_enable"] + 1 + 2304
    assert [v for t, v in tail[:-2]] == [
        (word >> bit) & 3 for t, word in linked for bit in range(0, 32, 2)]
    headroom = min(header[5*i][0] - t for i, t in enumerate(enqueued))
    margin = min(tail[16*i][0] - t for i, (t, value) in enumerate(linked))
    assert headroom > 0 and margin > 0
    row.update(counts=counts, min_lookup_to_use=headroom, min_link_to_use=margin,
               first_tail=tail[0][0], last_prefix=header[-1][0])


def audit(record=None):
    peer = None

    def sample():
        if peer is None:
            return 8
        oe, out = sim.model.pads_oe, sim.model.pads_out
        pins = peer.sample(oe, out)
        if record:
            record(pins, oe, out & 255)
        return pins

    sim = Sim(pads=sample)
    sim.model_bus.trace = None
    arm(sim.host, cadence="sof", first_frame=FRAMES[0], ack_retry=True, early_grant=True)
    peer = RetryingEndpoint()
    for index in range(len(FRAMES)):
        sim.run(47_660 if not index else 48_000 - WINDOW)
        monitor(sim, peer)
        assert len(peer.rows) == index + 1
    digest = peer.digest.hexdigest()
    record = None
    assert sim.bus.read(regs.INTR) == 0xF0
    return dict(polls=peer.rows, sha256_pads_oe_out=digest)


def test_early_grant():
    result = audit()
    assert all(row["ack_gap"] == gap for row, gap in zip(result["polls"], (19, 18, 19)))


if __name__ == "__main__":
    print(dumps(audit(), indent=2))
