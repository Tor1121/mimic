"""Generate full-speed EP0 IN requests and check the digital handshake."""
from pathlib import Path

from mimic import peers_usb as peer
from mimic.asm import assemble
from mimic.drivers.usb_device import UsbDevice
from mimic.host import Host, ModelBus
from mimic.model import Mimic
from mimic.paths import span


def packed(bits):
    return sum(b << i for i, b in enumerate(bits))


def requests(out):
    # The independent host makes both the token CRC5 and the stuffed
    # waveform. Put J before shorter requests to align the end of packet.
    print("function [64:0] request(input [6:0] addr); case (addr)", file=out)
    for addr in range(128):
        packet = peer.token("IN", addr, 0)
        symbols = peer.symbols(packet)[:-3]
        assert len(symbols) in (32, 33)
        wire = packed(dm for dm, dp in symbols) << (33 - len(symbols))
        token = packed(peer.SYNC + packet)
        print(f"7'd{addr}: request = {{32'h{token:08x}, 33'h{wire:09x}}};", file=out)
    print("endcase endfunction", file=out)


def response(model, packet, answer, extra):
    # D- on pad 0, D+ on pad 1. Drive through SE0, then release to J.
    for dm, dp in peer.symbols(packet)[:-1]:
        for _ in range(4):
            model.step(dm | dp << 1)
            assert model.pads_oe == 0
    samples = []
    for _ in range(120):
        model.step(model.pads_out if model.pads_oe else 2)
        assert model.pads_oe in (0, 3)
        samples.append(model.pads_out if model.pads_oe else None)
    start = samples.index(1)
    expected = [dm | dp << 1 for dm, dp in answer for _ in range(4)]
    assert samples[:start] == [None] * (start - 6 - extra) + [2] * (6 + extra)
    assert samples[start:] == expected + [None] * (len(samples) - start - len(expected))
    return start + 1


def prepare(out, image, extra):
    source = Path(__file__).resolve().parents[3] / "sw/examples/usb_device.pio"
    text = source.read_text()
    if extra:
        anchor = "bits:\n    out pins, 1      [1]"
        assert text.count(anchor) == 1
        text = text.replace(anchor, f"    nop [{extra - 1}]\n" + anchor)
    programs = assemble(text)
    hs = programs["usb_hs"]
    assert span(hs, 0, hs.labels["bits"]).times == {12 + extra, 13 + extra}
    requests(out)
    for stalled, reply in enumerate(("NAK", "STALL")):
        answer = peer.symbols(peer.handshake(reply))
        dm_bits = packed(a for a, b in answer[:-3])
        print(f"localparam [15:0] {reply} = 16'h{dm_bits:04x};", file=out)
        ages = set()
        for addr in range(128):
            model = Mimic()
            device = UsbDevice(Host(ModelBus(model, pads=lambda: 2)), programs, 1,
                               48_000_000, addr=addr, full_speed=True)
            packet = peer.token("IN", addr, 0)
            assert model.sm[device.IN].y == packed(peer.SYNC + packet)
            assert model.sm_enable == 15 and model.pads_out == 2 and not model.pads_oe
            assert (model.cod_nrzi, model.cod_stuff, model.cod_idle, model.cod_pair) == (1, 6, 0, 0)
            if not stalled and addr == 0:
                hs_sm = model.sm[device.HS]
                assert hs_sm.pc == 0
                image(out, model, model.sm[device.IN], "IN_")
                image(out, model, hs_sm, "HS_")
                print(f"localparam [31:0] ACK = 32'h{hs_sm.isr:08x}, REPLIES = 32'h{hs_sm.y:08x};",
                      file=out)
            if stalled:
                device.stall()
            ages.add(response(model, packet, answer, extra))
        assert ages == {18 + stalled + extra}
        print(f"  {reply}: first K at {ages.pop()} clocks for all 128 addresses")
