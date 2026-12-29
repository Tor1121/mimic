"""Encode the same driver accesses as streams. One Exchange holds CS low."""

from dataclasses import dataclass
from itertools import groupby

from mimic import regs as R
from mimic.drivers.ethernet import EthernetTx, frame_words
from mimic.host import SMConfig
from mimic.spi import SpiBus

import vectors as v


@dataclass
class Exchange:
    tx: bytes
    expected: bytes | None = None
    lanes: int = 1
    gap: int = 0  # extra core clocks between consecutive data bytes

    @property
    def clocks(self):
        return 8 + (len(self.tx) - 1) * 8 // self.lanes

    def export(self):
        return [
            self.tx.hex(),
            None if self.expected is None else self.expected.hex(),
            self.lanes,
            self.gap,
        ]


def cost(phase):
    return len(phase), sum(len(t.tx) for t in phase), sum(t.clocks for t in phase)


class Plan(SpiBus):
    def __init__(self):
        self.phase = []
        self.expected = None
        super().__init__(self.add, xfer_nibble=lambda tx: self.add(tx, 4))

    def add(self, tx, lanes=1):
        self.phase.append(Exchange(tx, self.expected, lanes))
        data, self.expected = self.expected, None
        return bytes(1) + data if data is not None else bytes(len(tx))

    def take(self):
        phase, self.phase = self.phase, []
        return phase

    def batch(self, trace):
        for cmd, group in groupby(trace, lambda row: int(row[0][:2], 16)):
            rows = list(group)
            addr = cmd & 127
            if addr not in (R.IMEM_DATA, R.STORE_DATA):
                for tx, rx in rows:
                    self.phase.append(Exchange(bytes.fromhex(tx), bytes.fromhex(rx) if rx else None))
            elif cmd & 128:
                self.write_stream(
                    addr, [int.from_bytes(bytes.fromhex(t)[1:], "little") for t, _ in rows]
                )
            else:
                self.expected = bytes.fromhex("".join(rx for _, rx in rows))
                self.read_stream(addr, len(rows))


def plans(job, phases, path):
    if path == "driver":
        return [
            [Exchange(bytes.fromhex(t), bytes.fromhex(r) if r else None) for t, r in p] for p in phases
        ]
    bus = Plan()
    bus.batch(phases[0])
    if path == "stream":
        result = [bus.take()]
        for trace in phases[1:]:
            bus.batch(trace)
            result.append(bus.take())
        return result

    lanes = int(path)
    if job in ("ls", "ls24", "fs", "can"):
        # Fixed successful request only. The peer has already observed ACK.
        if lanes == 4:
            bus.write(R.SYSCFG, 1 << R.SYSCFG_HOSTNIB_R_LSB)
        result = [bus.take()]
        for trace in phases[1:]:
            n = 4 if job == "can" else 3
            fifo = R.sm_reg(int(job != "can"), R.SM_RXF)
            data = trace[1 : 2 * n : 2]
            assert all(int(t[:2], 16) == fifo for t, _ in data)
            bus.expected = bytes.fromhex("".join(r for _, r in data))
            bus.read_stream(fifo, n)
            # USB still checks READY, empty and the outstanding transfer.
            if job != "can":
                bus.batch(trace[2 * n + 1 :])
            result.append(bus.take())
        return result

    assert job in ("uart", "spi", "eth")
    if lanes == 4:
        bus.write(R.SYSCFG, 1 << R.SYSCFG_HOSTNIB_W_LSB)
    tx = R.sm_reg(0, R.SM_TXF)
    width = R.sm_reg(0, R.SM_EXTCTRL)
    narrow = SMConfig().set_host_width(8).extctrl
    if job == "uart":
        for t in bus.phase:
            if t.tx[0] == 128 | width:
                assert t.tx[1:] == bytes(4)
                t.tx = bytes([t.tx[0]]) + narrow.to_bytes(4, "little")
        bus.hostw[0] = 1
    if job == "eth":
        assert lanes == 4
        # Each OUT of a count consumes a word, then one word per 8 data bits.
        for t in bus.phase:
            if t.tx[0] == 128 | R.sm_reg(3, R.SM_SHIFTCTRL):
                value = int.from_bytes(t.tx[1:], "little") | 8 << R.SHIFTCTRL_PULL_THRESH_LSB
                t.tx = bytes([t.tx[0]]) + value.to_bytes(4, "little")
    setup = bus.take()
    if job == "spi":
        bus.write(tx, 999)
    if job == "eth":
        count = frame_words(v.FRAME)[0]
        bus.write_stream(tx, [count & 65535, count >> 16])
    if job != "uart":
        bus.write(width, narrow)
    if job == "eth":
        bus.write_stream(tx, v.wire(v.FRAME)[:8])
        bus.write(R.IRQ_FORCE, 1 << EthernetTx.GO)
    bus.write_stream(tx, v.FRAME)
    bus.phase[-1].gap = {"uart": 480, "spi": 432, "eth": 16}[job] - 64 // lanes
    if job == "spi":
        bus.expected = bytes(1)
        bus.read(R.sm_reg(0, R.SM_RXF))
    if job != "uart":
        bus.write(width, 0)  # ready for the next full-width count
    return [setup, bus.take()]


# Expected (setup, message) by path. Numbers are pinned independently
# of future changes to the encoders and the chip.
FAST = {
    "uart": {
        "stream": ((23, 119, 952), (3, 4011, 32088)),
        "1": ((23, 119, 952), (1, 1001, 8008)),
        "4": ((24, 124, 992), (1, 1001, 2008)),
    },
    "spi": {
        "stream": ((23, 129, 1032), (5, 4021, 32168)),
        "1": ((23, 129, 1032), (5, 1018, 8144)),
        "4": ((24, 134, 1072), (5, 1018, 2120)),
    },
    "record": {"stream": ((2, 38, 304), (26, 4126, 33008))},
    "capacity": {"stream": ((2, 38, 304), (26, 4222, 33776))},
    "eth": {"stream": ((64, 366, 2928), (4, 2040, 16320)), "4": ((65, 371, 2968), (6, 1034, 2176))},
    "memory": {"stream": ((74, 1544, 12352), (0, 0, 0))},
    "ping": {"stream": ((72, 1626, 13008), (0, 0, 0))},
    "can": {
        "stream": ((30, 206, 1648), (9, 45, 360)),
        "1": ((30, 206, 1648), (1, 17, 136)),
        "4": ((31, 211, 1688), (1, 17, 40)),
    },
    "ls24": {
        "stream": ((87, 611, 4888), (12, 60, 480)),
        "1": ((87, 611, 4888), (6, 38, 304)),
        "4": ((88, 616, 4928), (6, 38, 232)),
    },
    "ls": {
        "stream": ((87, 611, 4888), (12, 60, 480)),
        "1": ((87, 611, 4888), (6, 38, 304)),
        "4": ((88, 616, 4928), (6, 38, 232)),
    },
    "fs": {
        "stream": ((88, 628, 5024), (12, 60, 480)),
        "1": ((88, 628, 5024), (6, 38, 304)),
        "4": ((89, 633, 5064), (6, 38, 232)),
    },
}


def paths(job):
    return ["driver", *FAST[job]]
