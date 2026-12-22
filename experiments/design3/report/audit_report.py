"""Record real stream reads separately from host read-ahead. Check the clocks."""
from hashlib import sha256
from json import dumps

from mimic.sim import Sim

from bench import Probe
from relay import prepare


def audit(report, **options):
    line = None
    trace, reads, writes, pages = bytearray(), {}, {}, {}
    enabled = False

    def pads():
        if line is None:
            return 8
        oe, out = sim.model.pads_oe, sim.model.pads_out
        sample = line.sample(oe, out)
        trace.extend((sample, oe, out & 255))
        return sample

    sim = Sim(pads=pads)
    real = sim.model._plan

    def observe(bus):
        if enabled:
            assert bus is None
        decisions = real(bus)
        transfer = decisions[4]
        if transfer:
            what, addr = transfer
            table = {"tx": reads, "rx_store": writes, "page": pages}[what]
            assert addr not in table
            table[addr] = len(sim.out)
            if what == "tx" and 104 <= addr < 144:
                assert addr in writes and table[addr] > writes[addr]
        return decisions

    sim.model._plan = observe
    # Pretend the uninitialised words were a prior packet. Use real host
    # accesses so this case also replays unchanged on the RTL.
    sim.host.store_write(104, [0x6996, 0x9669] * 20)
    prepare(sim.host)
    base = len(sim.out)
    enabled = True
    line = Probe(report, **options)
    sim.run(4032)
    assert line.check(report)
    assert list(reads) == list(range(145))
    assert list(writes) == list(range(104, 144))
    assert list(pages) == list(range(160, 192))
    assert sim.model.swaps == 1
    assert sim.model.irq == 0xBD
    return {
        "usb_reply_start": line.start,
        "ack_start": line.ack_start,
        "ack_gap": line.ack_gap,
        "usb_release": line.usb_end,
        "ethernet_enable": line.ether_start,
        "ethernet_preamble": line.ether_start + 1,
        "ethernet_release": line.ether_end,
        "both_pairs_enabled": line.usb_end - line.ether_start,
        "page_reads": [min(pages.values()) - base, max(pages.values()) - base],
        "tail_writes": [writes[104] - base, writes[143] - base],
        "tail_reads": [reads[104] - base, reads[143] - base],
        "min_write_to_read": min(reads[a] - writes[a] for a in writes),
        "sha256_pads_oe_out": sha256(trace).hexdigest()
    }


def test_report_buffer():
    first = audit(bytes(8))
    second = audit(bytes([255] * 8))
    assert first["sha256_pads_oe_out"] != second["sha256_pads_oe_out"]
    assert first["min_write_to_read"] == second["min_write_to_read"] > 0


if __name__ == "__main__":
    print(dumps(audit(bytes.fromhex("7fc3ff018000a601")), indent=2))
