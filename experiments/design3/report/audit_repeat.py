"""Trace the on-chip handoff between two Ethernet transmitters."""
from collections import Counter
from hashlib import sha256
from json import dumps
from struct import pack

from mimic.sim import Sim

from bench import Probe
from repeat import arm


def inspect(report):
    line = None
    digest = sha256()

    def sample():
        if line is None:
            return 8
        oe, out = sim.model.pads_oe, sim.model.pads_out
        pads = line.sample(oe, out)
        digest.update(bytes((pads, oe, out & 255)))
        return pads

    sim = Sim(pads=sample)
    model = sim.model
    arm(sim.host)
    lookups, pages = [], []
    real = model._plan

    def plan(bus):
        assert bus is None
        decisions = real(bus)
        if decisions[4]:
            what, addr = decisions[4]
            if what == "page":
                pages.append(addr)
            else:
                assert what == "look" and not addr % 2
                lookups.append((line.time, addr // 2))
        return decisions

    report_words, encoded, produced = [], [], []
    header, tail = [], []
    counts = Counter()

    def trace(cycle, out, oe):
        t = line.time  # first clock the pins reflect this edge
        if 2 in model.linked:
            report_words.append((t, model.linked[2]))
        if 3 in model.linked:
            encoded.append((t, model.linked[3]))
        if model.last[2].push:
            produced.append((t, model.last[2].push_data))
        for sm, events in ((0, header), (3, tail)):
            effect = model.last[sm]
            assert not effect.txstall
            if effect.pins_mask & 0x30:
                assert effect.pins_mask & 0x30 == 0x30
                events.append((t, (out >> 4) & 3))
        counts["encoder_wait"] += int(model.last[2].rxstall)
        counts["receiver_park"] += int(model.last[1].wdt_fire)

    model._plan = plan
    sim.model_bus.trace = trace
    line = Probe(report, repeat=True)
    sim.run(4608)
    assert line.check(report)
    assert not model.irq and not model.hold
    assert [a for t, a in lookups] == list(range(832, 1024))
    assert pages == [p * 32 + j for p in (8, 3, 4, 1, 9, 2) for j in range(32)], pages[::32]
    assert counts["receiver_park"] == 0
    assert [v for t, v in produced] == [v for t, v in encoded]
    assert b"".join(pack("<I", v) for t, v in report_words) == report
    assert len(header) == 960 and len(tail) == 322 and len(encoded) == 20
    assert tail[0][0] == line.ether_start + 1 + 2304 == header[-1][0] + 2
    assert [v for t, v in tail[:-2]] == [
        (word >> bit) & 3 for t, word in encoded for bit in range(0, 32, 2)]
    assert all(line.ether[t - line.ether_start] == sample for t, sample in header + tail)
    lead = min(tail[16 * i][0] - ready for i, (ready, _) in enumerate(encoded))
    assert lead > 0
    return dict(usb_reply=line.start, ack_start=line.ack_start, ack_gap=line.ack_gap,
                usb_release=line.usb_end, ethernet_enable=line.ether_start,
                ethernet_release=line.ether_end, report_link=[t for t, v in report_words],
                lookup_range=[lookups[0][0], lookups[-1][0]], header_last=header[-1][0],
                data_first=tail[0][0], encoded_link=[encoded[0][0], encoded[-1][0]],
                min_link_to_use=lead, counts=counts, sha256_pads_oe_out=digest.hexdigest())


def test_handoff():
    first = inspect(bytes(8))
    second = inspect(bytes([255] * 8))
    assert first["sha256_pads_oe_out"] != second["sha256_pads_oe_out"]
    assert first["min_link_to_use"] == second["min_link_to_use"]


if __name__ == "__main__":
    print(dumps(inspect(bytes.fromhex("7fc3ff018000a601")), indent=2))
