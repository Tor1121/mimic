"""Digital full-speed USB, then two live addresses during Ethernet reception."""
from eth_10base_t import edges
from long_frame import RD, RX, TD, TX
from mimic import regs as R
from mimic.drivers.ethernet import StoreEthernet
from mimic.host import SMConfig
from reuse_clock import DP, finished, packet, prepare_usb, usb_sample
from util import example

HALF_PS = 10417
INACTIVE = 1 << 7


def configure(host):
    host.manchester_rx_clock(48, follow=True)
    port = StoreEthernet(host, TX, RX, TD, RD, pulse_log2=None)
    host.set_enabled(14, False)
    prog = example("address_match")
    for sm, source in enumerate((R.VPIN_MATCH, R.VPIN_MATCH_B), 1):
        host.pin_match({2: sm & 1, 3: sm >> 1, 7: 0}, second=sm == 2)
        host.load_program(prog, sm)
        cfg = SMConfig.for_program(prog).set_in_pins(source).set_set_pins(sm - 1, 1)
        host.sm_init(sm, cfg)
        host.sm_set_pindirs(sm, sm, sm)
    host.enable_in_sync(6)
    port.listen()
    return port


def stimulus(raw):
    """Each slot begins a quarter clock before sampling the input.
    Slot 0 feeds a falling edge and slot 1 the next rising edge.
    """
    line = {}
    for ns, level in edges(raw, start=503.7):
        # Put each transition halfway between samples, within 5.21 ns
        # of its ideal time. Keep the timing of the sender independent.
        half = round(ns * 1000 / HALF_PS)
        assert half not in line
        line[half] = level << RD
    data, expect = {}, {}
    for i in range(40):
        at = 1024 + 32 * i
        address, disable = i % 4, i // 4 % 2
        data[at] = address << 2 | disable << 7
        expect[at + 24] = address if not disable and address in (1, 2) else 0
    assert max(expect) < max(line)
    request, value = INACTIVE, 0
    changes = {}
    for i in sorted(set(data) | set(line)):
        value = line.get(i, value)
        request = data.get(i, request)
        changes[i] = request | value
    return changes, expect


def test_bus_change():
    from mimic.sim import Sim

    idle = 1 << DP
    peer = None
    events = {}
    slot = 0

    def read(middle=False):
        nonlocal slot, idle
        if peer and not peer.done and not middle:
            return usb_sample(peer, board.model.pads_oe, board.model.pads_out)
        idle = events.get(slot, idle)
        slot += 1
        return idle

    board = Sim(spi=True, pads=read, mid=lambda: read(True))
    host = board.host
    peer = prepare_usb(host, 11)
    board.run(4096)
    finished(peer)
    host.clear()
    assert board.model.pads_oe == 0
    idle = INACTIVE
    port = configure(host)
    raw = packet(65)
    slot = 0
    events, expect = stimulus(raw)
    for at, reply in expect.items():
        assert (at - slot) % 2 == 0
        board.run((at - slot) // 2)
        assert slot == at
        assert board.model.pads_oe & 3 == 3
        assert board.model.pads_out & 3 == reply
    board.run((max(events) - slot) // 2 + 200)
    assert port.poll_raw() == (raw, True)
    assert port.poll_raw() is None
    host.clear()
    assert board.model.pads_oe == 0
