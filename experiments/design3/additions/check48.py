# SPDX-License-Identifier: Apache-2.0
"""Measure specialized 48 MHz programs beside the stock catalogue."""
from binascii import crc32
from collections import Counter
from hashlib import sha256
from itertools import groupby
import json
import os
from pathlib import Path
from struct import pack

import pytest

from mimic import regs as R
from mimic.sim import Sim
from mimic.store import WORDS, PAGE_WORDS, JMP_0
from tools import fits
from check_overlap import capture
from experiments.design2.ethernet48.line48 import sample_frame
from traffic import Case, Traffic, _bursts
from bench import Probe
from relay import prepare, PROGRAMS
from single import arm, pages
from turn import run, REQUEST
import varying


HERE = Path(__file__).resolve().parent
KERNEL = HERE.parent / "loop/kernel.json"
if not __debug__:
    raise RuntimeError("Run the peer and driver checks with assertions enabled")


def emit(name, result):
    """One machine-readable row per successful measurement."""
    row = json.dumps(dict(job=name, **result), sort_keys=True)
    print(row)
    if "FIT_LOG" in os.environ:
        with open(os.environ["FIT_LOG"], "a") as out:
            print(row, file=out)


def test_catalogue():
    pairs = [
        ("usb-interrupt ethernet-ping", "DOES NOT FIT"),
        ("usb-interrupt ethernet-send", "DOES NOT FIT"),
        ("usb-paged ethernet-send", "DOES NOT FIT"),
        ("usb-packet-rx usb-packet-tx ethernet-send", "UNKNOWN"),
    ]
    for names, expected in pairs:
        r = fits.assess(names.split(), mhz=48)
        assert r.verdict == expected
        if expected == "DOES NOT FIT":
            assert r.crc == 2 and "only one CRC unit" in r.reasons
        else:
            assert r.crc == 1 and "concurrent timing not measured" in r.reasons
        emit(names, vars(r))


def spans(addresses):
    """Coalesce occupied addresses into half-open ranges."""
    result = []
    for a in sorted(addresses):
        if result and result[-1][1] == a:
            result[-1][1] += 1
        else:
            result.append([a, a+1])
    return result


class Scope:
    """Observe the input and result of each model step, including the original recorder."""
    def attach(self, host):
        model = self.model = host.bus.model
        assert model.cycle == 0
        self.access = []
        self.wire = []
        self.crc = []
        self.loads = {}
        self.queues = []
        self.fetched = {}
        self.written = {}
        self.trace = sha256()
        self.original = model.step
        model.step = self.step

    def step(self, pads_in=0, bus=None, mid=None):
        model = self.model
        core = model.core
        n = len(self.wire)
        self.wire.append((pads_in | (mid or 0) | core.pads_out, core.pads_oe, core.irq))
        if bus:
            self.access.append((n, *bus))
        # The current CRC controls select the consumer of this clock's effect.
        on, owner, send = core.crc_en, core.crc_owner, core.crc_send
        poly = core.crc_poly[core.crc_set]
        tx, rx = model.tx.addr, model.rx.addr
        result = self.original(pads_in, bus, mid)
        # Mirror the recorder's public replay format. The independent saved
        # kernel tape below checks this encoding against its earlier digest.
        flags, addr, data = int(mid is not None), 0, 0
        if bus:
            addr = bus[1]
            if bus[0] == "w":
                flags |= 2
                data = bus[2]
            else:
                flags |= 4
                if result is not None:
                    flags |= 8
                    data = result
        self.trace.update(pack("<HHBBIHBxxx", pads_in, mid or 0, flags, addr, data & 0xffffffff,
                               core.pads_out, core.pads_oe))
        if "macro: tx" in model.did:
            assert tx not in self.fetched and "macro: rx_store" not in model.did
            self.fetched[tx] = n
        if "macro: rx_store" in model.did:
            assert rx not in self.written
            self.written[rx] = n
        for i, effect in enumerate(core.last):
            if effect.push:
                self.queues.append((n, "rx", i))
            if effect.pop:
                self.queues.append((n, "tx", i))
        if on:
            event = core.last[owner]
            shifted = event.crc_sent if send else event.crc_bit >= 0
            if shifted:
                width = {0x04C11DB7: 32, 0x80050000: 16}[poly]
                self.crc.append((n, owner, width, "send" if send else "input"))
        if model.pg_busy:
            machine = self.loads.setdefault(model.pg_page, model.pg_sm)
            assert machine == model.pg_sm
        return result

    def order(self, start, *, fill_tail):
        """For an incoming capture, free each outgoing word before overwriting.
        For a generated tail, write each word before the transmitter reads it.
        """
        records = []
        for addr in sorted(self.fetched.keys() & self.written.keys()):
            read, write = self.fetched[addr]-start, self.written[addr]-start
            gap = read-write if fill_tail else write-read
            records.append([gap, addr, read, write])
        assert all(r[0] for r in records)
        if fill_tail:
            assert len(records) == 40 and min(records)[0] > 0
        return dict(required_first="write" if fill_tail else "fetch", shared=len(records),
                    violations=spans([a for d, a, _, _ in records if d < 0]),
                    minimum=min(records, default=None), maximum=max(records, default=None),
                    timeline_sha256=sha256(json.dumps(records).encode()).hexdigest())

    def report(self, start, length, image, pins, overlap, expected, *, fill_tail=False):
        end = start + length
        assert len(self.wire) >= end
        assert not any(start <= t < end for t, *_ in self.access)
        # Decode the actual setup writes. Count a stream's reservation, even
        # if the test frame was shorter. Count shared addresses only once.
        slots = [set() for _ in range(4)]
        initial = {}
        streams = {}
        config = {}
        for t, op, addr, *value in self.access:
            if t >= start or op != "w":
                continue
            word, = value
            config[addr] = word
            if addr in (R.PIO_COMPAT, R.PAGE_ORDER):
                assert word == 0
            if addr == R.IMEM_PTR:
                sm, pc = word >> 8, word & 31
            elif addr == R.IMEM_DATA:
                assert pc < 32
                for i in range(4):
                    if sm >> i & 1:
                        slots[i].add(pc)
                pc += 1
            elif addr == R.STORE_PTR:
                target = word
            elif addr == R.STORE_DATA:
                assert 0 <= target < WORDS
                initial[target] = word
                target += 1
            elif addr in (R.STREAM_RX, R.STREAM_TX):
                assert word >> 31 and addr not in streams
                assert not (word >> R.STREAM_LOOK_LSB & 1)
                begin, limit = word & 1023, word >> 16 & 1023
                assert begin < (limit or WORDS)
                streams[addr] = set(range(begin, limit or WORDS))

        assert config[R.CTRL] & 15 == 15 and all(slots)
        assert all(config[p] >> 16 == 12 for p in (R.PIN_MATCH, R.PIN_MATCH_B))
        words = list(map(len, slots))
        maximum = words.copy()
        assert set(image) == set(self.loads)
        for p, program in image.items():
            codes = program.instructions
            sm = self.loads[p]
            assert 0 < len(codes) <= PAGE_WORDS
            maximum[sm] = max(maximum[sm], len(codes))
            assert [initial[p * PAGE_WORDS + j] for j in range(PAGE_WORDS)] == (
                codes + [JMP_0] * (PAGE_WORDS-len(codes)))
        rx, tx = streams[R.STREAM_RX], streams[R.STREAM_TX]
        assert list(self.fetched) == sorted(tx)
        assert list(self.written) == sorted(rx)[:len(self.written)]
        reserved = set(initial) | rx | tx
        assert len(reserved) == expected <= WORDS
        enabled = used = both = flags = 0
        for levels, oe, irq in self.wire[start:end]:
            enabled |= oe
            used |= levels | oe
            both += (oe & 60) == 60
            flags |= irq
        assert enabled == 60 and used == sum(1 << i for i in pins) and both == overlap
        phases = []
        for (sm, width, mode), events in groupby(self.crc, key=lambda e: e[1:]):
            times = [e[0]-start for e in events]
            assert 0 <= times[0] <= times[-1] < length
            phases.append(dict(sm=sm, width=width, mode=mode,
                               first=times[0], last=times[-1], bits=len(times)))
        assert self.model.swaps == len(image)

        def fifo(counts, direction):
            return [counts[direction, i] for i in range(4)]

        host = Counter((op, addr) for _, op, addr, *_ in self.access)
        traffic = Counter((queue, i) for n, queue, i in self.queues if start <= n < end)
        return dict(loaded=words, largest=maximum, pages=len(image), store=len(reserved),
                    replay_sha256=self.trace.hexdigest(), replay_clocks=len(self.wire),
                    sparse_slots={i: spans(s) for i, s in enumerate(slots) if max(s)+1 != len(s)},
                    reserved=spans(reserved), rx_stream=spans(rx), tx_stream=spans(tx),
                    order=self.order(start, fill_tail=fill_tail),
                    flags_high=[i for i in range(8) if flags >> i & 1],
                    pads=pins, both_pairs_enabled=both, setup=start, silent=length,
                    setup_accesses=dict(Counter(op for t, op, *_ in self.access if t < start)),
                    readout_accesses=dict(Counter(op for t, op, *_ in self.access if t >= end)),
                    host_tx_writes=[host["w", R.sm_reg(i, R.SM_TXF)] for i in range(4)],
                    host_rx_reads=[host["r", R.sm_reg(i, R.SM_RXF)] for i in range(4)],
                    host_store_writes=host["w", R.STORE_DATA], host_store_reads=host["r", R.STORE_DATA],
                    service_tx_pops=fifo(traffic, "tx"), service_rx_pushes=fifo(traffic, "rx"),
                    crc_steps=phases, coder_ctrl=config[R.CODER_CTRL], mrx_clock=config.get(R.MRX_CLOCK))


def predict_wire(case, scope, gaps):
    """Predict each Manchester sample even when the transmitted FCS is wrong."""
    planned = b"\x55"*7 + b"\xd5" + case.tx + crc32(case.tx).to_bytes(4, "little")
    raw = bytearray(planned)
    first = min(scope.fetched)
    for gap, addr in gaps:
        if gap < 0:
            i = 2*(addr-first)
            raw[i:i+2] = scope.model.mem[addr].to_bytes(2, "little")
    halves = []
    for byte in raw:
        for i in range(8):
            halves.extend((2, 1) if byte >> i & 1 else (1, 2))
    halves.extend([1]*6)  # positive end pulse
    expected = [0]*7
    for j, level in enumerate(halves):
        expected.extend([level] * (2, 3, 2, 3, 2)[j % 5])
    sent = [v & 3 for v in case.eth_wire if v & 4]
    assert sent[:len(expected)] == expected and not any(sent[len(expected):])
    fcs = int.from_bytes(raw[-4:], "little")
    correct = crc32(raw[8:-4])
    assert (fcs == correct) == (raw == planned) == all(d > 0 for d, _ in gaps)
    return dict(bytes_changed=sum(a != b for a, b in zip(planned, raw)),
                fcs_sent=f"{fcs:08x}", fcs_computed=f"{correct:08x}")


@pytest.mark.parametrize("mode", ["independent", "full", "late"])
def test_independent(mode):
    scope = Scope()

    class Observed(Traffic):
        def load(self, host):
            scope.attach(host)
            return super().load(host)

    full = mode != "independent"
    late = mode == "late"
    case = Observed("both", Case(receive_size=1518, send_size=1514) if full else Case())
    # Same data, sample phases and +100 ppm Ethernet sender on both long runs.
    links, gaps = capture(case, unsafe=late)
    start = len(scope.wire) - case.cycles
    assert links.shared == full and len(gaps) == (500 if full else 0)
    assert {a for d, a in gaps} == (set(range(261, 761)) if full else set())
    assert all(d != 0 for d, _ in gaps)
    if late:
        assert min(gaps)[0] < 0
        assert links.read() == (case.rx, True) and links.usb.acknowledged()
        levels = [v & 3 for v in case.eth_wire if v & 4]
        with pytest.raises(AssertionError):
            sample_frame(levels[6:])
        assert not any(u & e & 4 for u, e in zip(case.usb_wire, case.eth_wire))
    else:
        assert all(d > 0 for d, _ in gaps)
        assert case.check(links).overlap == 476
    report = scope.report(start, case.cycles, {}, [2, 3, 4, 5, 6, 7], 0 if late else 476,
                          1024 if full else 816)
    assert [p["width"] for p in report["crc_steps"]] == [32]
    assert report["service_rx_pushes"][0] == len(case.rx)//2 + 2
    assert gaps == [(t-scope.fetched[a], a) for a, t in scope.written.items() if a in scope.fetched]
    usb_windows = list(_bursts(case.usb_wire))
    tx_window, = _bursts(case.eth_wire)
    assert [b-a for a, b in usb_windows] == [398, 78]
    emit(mode, dict(report, rx_bytes=len(case.rx), tx_body_bytes=len(case.tx),
                    usb_windows=usb_windows, tx_window=tx_window,
                    wire=predict_wire(case, scope, gaps),
                    overwritten_before_fetch=sum(d < 0 for d, _ in gaps),
                    usb_first_1500_sha256=sha256(case.usb_wire[:1500]).hexdigest()))


def test_forward():
    scope = Scope()
    peer = None

    def wire():
        return 8 if peer is None else peer.sample(sim.model.pads_oe, sim.model.pads_out)

    sim = Sim(pads=wire)
    scope.attach(sim.host)
    prepare(sim.host)
    start = len(sim.out)
    peer = Probe(REQUEST)
    sim.run(4032)
    assert peer.check(REQUEST)
    report = scope.report(start, 4032, {5: PROGRAMS["encode_tail"]}, [0, 2, 3, 4, 5], 70, 177,
                          fill_tail=True)
    assert [p["width"] for p in report["crc_steps"]] == [16, 32, 32]
    emit("forward", report)


def test_variable_reply():
    """Use the saved kernel response and require the exact original replay bytes."""
    scope = Scope()
    case, = json.loads(KERNEL.read_bytes())["cases"]

    def setup(host):
        scope.attach(host)
        arm(host, variable_ip=True)

    def service(request):
        assert request == bytes.fromhex(case["tx"]["bytes"])[:-4]
        return bytes.fromhex(case["rx"]["bytes"])

    check, _, _ = run(REQUEST, bytes.fromhex(case["reply"]), setup=setup, service=service)
    assert check["completed"] and check["replay_sha256"] == case["replay_sha256"]
    image = pages()
    varying.install(image)
    report = scope.report(check["setup"], check["clocks"], image, [0, 2, 3, 4, 5, 6], 78, 901,
                          fill_tail=True)
    assert report["replay_sha256"] == check["replay_sha256"]
    emit("variable_reply", report)
