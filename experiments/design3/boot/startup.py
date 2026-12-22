# SPDX-License-Identifier: Apache-2.0
"""Boot a known full-speed endpoint before switching the same pins to interrupt polling."""
from copy import copy
from pathlib import Path

from mimic import isa, peers_usb as usb
from mimic.asm import assemble
import repeat

PROGS = assemble(Path(__file__).with_name("startup.pio").read_text())
WAIT_SOF, READY, NEXT, CHECKED, HANDOFF = PROGS["host_codes"].instructions
FIRST = 15*32
LIMIT = 832
ADDRESS = 11
DEVICE = bytes.fromhex("12 01 00 02 00 00 00 08 09 12 01 00 00 01 00 00 00 01")
CONFIG = bytes.fromhex("09 02 19 00 01 01 00 80 32 09 04 00 00 01 ff 00 00 00 07 05 81 03 08 00 01")


def pack(bits):
    return sum(bit << j for j, bit in enumerate(bits))


def tx(bits, action):
    """An SM2 command, followed by whole 32-bit chunks, in transmission order."""
    seq = usb.SYNC + bits
    assert len(seq) in (16, 32, 96)
    width = 15 if len(seq) == 16 else 31
    control = (width | (int(len(seq) == 96) << 5)) << 16
    return [control | action] + [pack(seq[i:i+32]) for i in range(0, len(seq), 32)]


def expected(bits):
    """Put the next count and reversed pin samples in one TX1 entry."""
    pairs = [a | (b << 1) for a, b in usb.symbols(bits)[:-3]]
    while pairs:
        # Leave at least six for the last trip around the comparison loop.
        n = min(14, len(pairs)-6) if len(pairs) > 14 else len(pairs)
        assert 6 <= n <= 14
        value = sum(pair << (2*i) for i, pair in enumerate(pairs[:n]))
        reflected = int(f"{value:0{2*n}b}"[::-1], 2)
        yield (reflected << 4) | (n-5)
        pairs = pairs[n:]
    yield 0


class Script:
    def __init__(self, first=0):
        self.frame = first
        self.words = []
        self.turns = []
        self.calls = []
        self.marker = False

    def issue(self, command, arg=0):
        value = PROGS["control_feed"].public[command] | (arg << 16)
        if self.marker:
            assert self.words[-1] == 0 and value < 1 << 28
            self.words[-1] = value << 4
            self.marker = False
        else:
            self.words.append(value)

    def copy(self, words, listen=0):
        assert 1 <= len(words) <= 32
        self.issue("copy", len(words) - 1 | (listen << 5))
        self.words.extend(words)

    def frame_start(self, short=False):
        frame = usb.lsb_first(self.frame, 11)
        sof = usb.lsb_first(0xA5, 8) + frame + usb.crc(frame, 5, 5)
        if short:
            self.words.append(pack(usb.SYNC + sof))
        else:
            self.copy(tx(sof, WAIT_SOF))
        self.turns.append(("host", sof))
        self.frame = (self.frame+1) & 2047

    def exchange(self, packets, response, send_ack=False):
        to_send = []
        for index, p in enumerate(packets):
            self.turns.append(("host", p))
            to_send.extend(tx(p, NEXT if index else READY))
        self.turns.append(("device", response))
        if send_ack:
            ack = usb.handshake('ACK')
            self.turns.append(("host", ack))
            to_send.extend(tx(ack, CHECKED))
        # Four entries in each queue, plus the command in SM2's OSR.
        assert len(to_send)-1 <= 8
        self.copy(to_send, 48 if len(packets) == 2 else 1)
        self.words.extend(expected(response))
        self.marker = True

    def control(self, address, request, response=None):
        self.calls.append((address, bytes(request), response))
        ack = usb.handshake("ACK")
        self.exchange([usb.token("SETUP", address, 0), usb.data("DATA0", request)], ack)
        if response is None:
            self.exchange([usb.token("IN", address, 0)], usb.data("DATA1", b""), True)
            return
        for i in range(0, len(response), 8):
            kind = "DATA0" if i//8 % 2 else "DATA1"
            self.exchange([usb.token("IN", address, 0)], usb.data(kind, response[i:i+8]), True)
        self.exchange([usb.token("OUT", address, 0), usb.data("DATA1", b"")], ack)

    def end(self):
        self.copy([HANDOFF])
        self.issue("done")
        self.words.append((~(self.frame-1)) & 0x7ff)
        self.head = self.words.pop(0)
        if FIRST + 2*len(self.words) > LIMIT:
            raise ValueError(f"Need {2*len(self.words)} halfwords, have {LIMIT-FIRST}")


def plan(*, quick=False, descriptor=True, configuration=True):
    script = Script()
    script.issue("copy", 0 if quick else 10)
    for _ in range(1 if quick else 11):
        script.frame_start(short=True)
    if descriptor:
        script.control(0, usb.get_descriptor(1, 0, len(DEVICE)), DEVICE)
    script.control(0, [0, 5, ADDRESS, 0, 0, 0, 0, 0])
    for _ in range(1 if quick else 3):
        script.frame_start()
    if configuration:
        script.control(ADDRESS, usb.get_descriptor(2, 0, len(CONFIG)), CONFIG)
    script.control(ADDRESS, [0, 9, 1, 0, 0, 0, 0, 0])
    script.end()
    return script


class Deferred:
    """Run the ordinary recovery setup while keeping the machines stopped."""
    def __init__(self, host):
        self.host = host
        self.mask = 0

    def __getattr__(self, name):
        return getattr(self.host, name)

    def enable_in_sync(self, mask):
        assert not self.mask
        self.mask = mask


def put_register(host, machine, value, reg):
    host.put(machine, value)
    host.sm_exec(machine, isa.encode_pull())
    host.sm_exec(machine, isa.encode_mov(reg, isa.MOV_OP_NONE, isa.SRC_OSR))


def arm(host, *, quick=False, descriptor=True, configuration=True):
    """Use quick=True only to probe the programs with compressed reset and recovery."""
    task = plan(quick=quick, descriptor=descriptor, configuration=configuration)
    boot = Deferred(host)
    repeat.arm(boot, cadence="sof", first_frame=task.frame, ack_retry=True, early_grant=True)
    assert boot.mask == 15 and PROGS['control_check'].public['reject'] == 29
    reset = copy(PROGS["bus_reset"])
    if quick:
        reset.instructions = list(reset.instructions)
        reset.instructions[reset.public["duration"]] = isa.encode_set(isa.SET_X, 0)
        reset.instructions[reset.public["frames"]] = isa.encode_set(isa.SET_Y, 0)
        # Short diagnostic frames. First tick after 8,192 clocks.
        word = (1549 << 14) | 2046
        put_register(host, 3, word, isa.MOVD_ISR)
        host.sm_exec(3, isa.encode_out(isa.OUT_Y, 14))
        host.sm_exec(3, isa.encode_out(isa.OUT_NULL, 18))
    host.load_program(PROGS["control_feed"], 1)
    host.load_program(reset, 2)
    put_register(host, 2, 8, isa.MOVD_ISR)
    host.store_page(0, PROGS["control_tx"])
    host.store_page(13, PROGS["control_feed"])
    host.store_page(14, PROGS["control_check"])
    host.put(1, task.head)
    host.sm_exec(1, isa.encode_pull())
    host.store_write(FIRST, task.words, wide=True)
    host.stream_tx(1, FIRST, len(task.words), wide=True)
    host.enable_in_sync(boot.mask)
    return task
