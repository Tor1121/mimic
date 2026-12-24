# SPDX-License-Identifier: Apache-2.0
"""Decode SPI pin levels and compare the cold starts and live transfers on both sides."""
from argparse import ArgumentParser
import json
from pathlib import Path

from audit_bridge import bus_word, digest, inspect, intervals, read


def octets(bits):
    assert not len(bits) % 8
    return bytes(sum(v << (7-i) for i, v in enumerate(bits[j:j+8])) for j in range(0, len(bits), 8))


def decode(pins, device, begin):
    selected = intervals(bytes(1 - (x >> 1 & 1) for x in pins), 1)
    assert selected and 0 <= selected[0][0] < 6
    expected = {}
    reads, counts = [], []
    writes = 0
    last = 0
    for on, off in selected:
        assert pins[last:on] == bytes([2])*(on-last)
        # Sample at each SCK rising edge. The command MSB selects rate and direction.
        write = bool(pins[on] & 4)
        width = 6 if write else 8
        assert (off-on) % (8*width) == 0
        mosi, miso = [], []
        for bit, pos in enumerate(range(on, off, width)):
            levels = pins[pos:pos+width]
            assert set(levels) <= {0, 1, 4, 5, 9, 25}
            assert [x & 1 for x in levels] == [0]*(width//2)+[1]*(width//2)
            assert len({x & 4 for x in levels}) == 1
            mosi.append(levels[width//2] >> 2 & 1)
            sample = [] if write or bit < 8 else [width//2]
            assert [i for i, x in enumerate(levels) if x & 8] == sample
            if sample:
                miso.append(levels[width//2] >> 4)
        tx = octets(mosi)
        addr = tx[0] & 127
        if write:
            n = 2 if addr == 16 else 4
            assert len(tx) > 1 and (len(tx)-1) % n == 0
            if n == 2:
                counts.append((len(tx)-1)//2)
            else:
                assert len(tx) == 5
            for i in range(1, len(tx), n):
                value = int.from_bytes(tx[i:i+n]*(4//n), "little")
                expected[on+(i+n)*48+1] = (2, addr, value)
                writes += 1
        else:
            assert len(tx) == 5 and tx[1:] == bytes(4)
            value = int.from_bytes(octets(miso), "little")
            reads.append((addr, value))
            expected[on+72] = (12, addr, value)
        last = off
    assert len(pins)-last == 12+24
    assert pins[last:] == bytes([2])*(len(pins)-last)
    for (a, b), (c, _) in zip(selected, selected[1:]):
        assert c-b == (12 if pins[a] & 4 else 16)
    assert reads == [(1, 0x0f000f00), (0x43, 22), (0, 0), (0x69, 2)]
    assert len(counts) == 4 and sum(counts) == 119 and len(expected) == writes+len(reads)
    assert expected[max(expected)] == (2, 0, 15)
    assert all(bus_word(device, begin+i) == expected.get(i, (0, 0, 0)) for i in range(len(pins)))
    assert all(event[1] not in (0x0c, 0x1b, 0x1c) for event in expected.values())
    return dict(transactions=len(selected), writes=writes, reads=len(reads), miso_bits=32*len(reads),
                instruction_bursts=counts, lead=selected[0][0], final_guard=24, clocks=len(pins),
                pin_sha256=digest(pins))


def compare(host, original, changed, pins, lose=True):
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    direct = inspect(host, original, lose=lose)
    switched = inspect(host, changed, lose=lose)
    for key in ("boot", "host_sha256", "status_end", "pages_sha256", "switch", "reports",
                "packet_count", "inputs", "polls", "masked", "forwarded"):
        assert direct[key] == switched[key], key
    a = direct["switch"] + direct["boot"]["device"]["setup"]
    b = a+len(pins)
    assert direct["armed"] < switched["armed"] == direct["switch"]+len(pins)
    assert original[:16*a] == changed[:16*a] and original[16*b:] == changed[16*b:]
    serial = decode(pins, changed, a)
    assert serial["writes"] == switched["switch_writes"]
    assert serial["reads"] == switched["switch_reads"]
    # Counterfactual old serial cost, one command per existing operation.
    # Charge the same two-bit select gaps and final quiet guard.
    old_w, old_r, instr = (direct[k] for k in ("switch_writes", "switch_reads", "instruction_words"))
    bits_cost = 6*(40*old_w-16*instr)+8*40*old_r
    with_gaps = bits_cost + 12*old_w + 16*old_r + 24
    budget = direct["inputs"][0]["window"][0] - direct["switch"]
    assert len(pins) < budget < bits_cost
    return dict(serial=serial, old_separate_no_gaps=bits_cost, old_separate_with_gaps=with_gaps,
                coupled_clocks=direct["duration"]+3, masked=direct["masked"],
                saved_clocks=with_gaps-len(pins), available_clocks=budget, spare_clocks=budget-len(pins),
                armed=switched["armed"], host_sha256=direct["host_sha256"],
                original_device_sha256=direct["device_sha256"], changed_device_sha256=switched["device_sha256"],
                identical_suffix_clocks=len(changed)//16-b, identical_suffix_sha256=digest(original[16*b:]),
                packet_count=switched["packet_count"], reports=switched["reports"],
                overlap=[row["overlap"] for row in switched["polls"] if row.get("fresh")])


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("direct", type=Path)
    p.add_argument("switched", type=Path)
    p.add_argument("--no-loss", action="store_true")
    args = p.parse_args()
    result = compare(read(args.direct/"host.bin.gz"), read(args.direct/"device.bin.gz"),
                     read(args.switched/"device.bin.gz"), (args.switched/"switch.bin").read_bytes(),
                     not args.no_loss)
    print(json.dumps(result, indent=2))
