"""Judge I2C responses, a dual DAC command and the NES latch protocol."""
from device_pins import (Capture, RATE, TARGET, corrupt_payload, edges,
                         i2c_capture, i2c_packets)
from mimic.drivers.peripheral_frames import ReportTarget, ltc2607, nes_pad
from mimic.peers import I2CController
from mimic.sim import Sim


def report(name):
    if name == "Nunchuk":
        address, request, data = 0x52, b"\0", bytes.fromhex("55 b3 87 64 72 96")
        length = 6
    else:
        address, request = 0x60, bytes.fromhex("03 07 30 00 00 00 03 5d")
        data, length = bytes([0, 2, 0, 8]), 7
    peer = I2CController([("w", address, request), ("r", address, length)], half=40, gap=16100)
    released = []

    def pads():
        if not active:
            return 3
        clk, sda = peer.scl_out, peer.sda_out
        released.append(sda)
        sda &= ~b.model.pads_oe
        peer.step(clk, sda)
        return (clk << 1) | sda

    active = False
    b = Sim(pads=pads)
    target = ReportTarget(b.host, TARGET, name, data)
    start = len(b.out)
    active = True
    while not peer.done:
        assert len(b.oe)-start < 100000
        target.poll()
        b.run(24)
    oe = b.oe[start:]
    assert set(oe) == {0, 1} and not any(v & e for v,e in zip(b.out[start:], oe))
    p = Capture(b.line(1)[start:], b.line(0)[start:])
    ticks = [t for t in edges(p.clock) if p.clock[t]][-1-9*length:-1]
    for i,t in enumerate(ticks):
        if i % 9 != 8:
            assert released[t] and oe[t] == 1-p.data[t]
        else:
            assert not oe[t]
    return p


def gamepad():
    # A 12 us latch and eight 12 us clocks. Button inputs active low.
    b = Sim()
    b.pads_in = 4
    nes_pad(b.host, 0x91)
    start = len(b.out)
    b.run(64)
    b.pads_in = 6
    b.run(96)
    b.pads_in = 4
    for _ in range(8):
        b.run(48)
        b.pads_in = 0
        b.run(48)
        b.pads_in = 4
    b.run(96)
    assert set(b.oe[start:]) == {1}
    clk, latch, data = [b.line(pin)[start:] for pin in (2, 1, 0)]
    damaged = data.copy()
    t = edges(clk)[-2]
    damaged[t-24:t+24] = [1]*48
    return [clk, latch, data], [clk, latch, damaged], RATE, "spi:clk=0:miso=2:cpol=1"


def capture(name):
    if name == "NES pad":
        return gamepad()
    if name == "LTC2607":
        p = i2c_capture(0x10, lambda m: ltc2607(m, 1, 0x9999))
    else:
        p = report(name)
    bad = corrupt_payload(p, 7)
    return [p.clock, p.data], [bad.clock, bad.data], RATE, p.stack()


def check(name, signals):
    if name == "NES pad":
        clk, latch, data = signals
        begin, end = edges(latch)
        ticks = edges(clk)
        assert end-begin == 96 and ticks[0]-end == 48 and len(ticks) == 16
        assert clk[begin] == clk[end] == clk[-1] == 1
        assert all(b-a == 48 for a,b in zip(ticks,ticks[1:]))
        buttons = ["A", "B", "Select", "Start", "Up", "Down", "Left", "Right"]
        assert [key for key,t in zip(buttons,ticks[::2]) if not data[t]] == ["A", "Start", "Right"]
        return
    clk, data = signals
    if name == "LTC2607":
        packet, = i2c_packets(Capture(clk, data), 16)
        assert packet[0] >> 4 == 3 and packet[0] & 15 == 1
        assert int.from_bytes(packet[1:], "big") * 5 == 3 * 65535
        return
    start, stop, restart, end = [t for t in edges(data) if clk[t-1] and clk[t]]
    assert restart-stop >= 16000
    mid = (stop+restart)//2
    address = 82 if name == "Nunchuk" else 96
    sent, = i2c_packets(Capture(clk[:mid], data[:mid]), address)
    reply, = i2c_packets(Capture(clk[mid:], data[mid:]), address, True)
    if name == "Nunchuk":
        assert sent == b"\0" and len(reply) == 6 and list(reply[:2]) == [85, 179]
        assert reply[5] & 3 == 2  # Z pressed, C released
        assert [(reply[i] << 2) | (reply[5] >> (2*i-2) & 3) for i in range(2,5)] == [541, 401, 458]
    else:
        assert sent == bytes([3, 7, 48, 0, 0, 0, 3, 93])
        assert reply[0] == len(reply) == 7 and reply[1:5] == bytes([0, 2, 0, 8])
        # Long division of the reflected input with sixteen zero bits appended.
        dividend = int("".join(f"{b:08b}"[::-1] for b in reply[:-2]), 2) << 16
        while dividend >= 65536:
            dividend ^= 0x18005 << (dividend.bit_length()-17)
        assert int.from_bytes(reply[-2:], "little") == dividend
