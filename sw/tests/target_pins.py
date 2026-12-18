"""Outside controllers. The replies come only from the target pads."""
from dataclasses import replace

from device_pins import Capture, RATE, edges, octet, spi_packets
from mimic.drivers.register_targets import SpiWindow, i2c_window
from mimic.peers import I2CController
from mimic.sim import Sim
from test_i2c import STANDARD_MODE, bus_times

# Address, pointer, write data (empty for the read-only display).
I2C = {
    "M24C02": (0x50, 0xad, "65 00 c3"),
    "DS1307": (0x68, 0, "37 58 21 05 17 12 26"),
    "PCF8563": (0x51, 2, "37 58 21 17 04 12 26"),
    "TCA6408A": (0x20, 1, "59"),
    "MCP23017": (0x20, 0x14, "35 a6"),
    "EDID": (0x50, 0, ""),
}


def i2c_target(device):
    address, pointer, data = I2C[device]
    index, payload = bytes([pointer]), bytes.fromhex(data)
    transfers = [("w", address, index + payload)] if data else []
    transfers.extend([("w", address, index, True), ("r", address, len(payload) or 128)])
    # Allow 5 ms after EEPROM programming. The RAM itself is instantaneous.
    peer = I2CController(transfers, half=40, gap=40000 if device == "M24C02" else 160)
    active = False
    released = []

    def pads():
        if not active:
            return 3
        scl, sda = peer.scl_out, peer.sda_out
        released.append(sda)
        sda &= ~b.model.pads_oe
        peer.step(scl, sda)
        return (scl << 1) | sda

    b = Sim(pads=pads)
    memory = i2c_window(b.host, device)
    begin = len(b.out)
    active = True
    for _ in range(2000):
        b.run(128)
        if peer.done:
            break
    assert peer.done
    oe = b.oe[begin:]
    assert set(oe) == {0, 1} and not any(v & e for v, e in zip(b.out[begin:], oe))
    pins = Capture(b.line(1)[begin:], b.line(0)[begin:])
    # Prove ownership independently of the resolved data. On every ninth
    # clock the listener supplies ACK, except for the final NACK.
    for group in i2c_groups(pins):
        for j, tick in enumerate(group):
            target = (j >= 9 and pins.data[group[7]] == 1) != (j % 9 == 8)
            if target:
                assert released[tick] and oe[tick] == 1 - pins.data[tick]
            else:
                assert oe[tick] == 0
    active = False
    memory.stop()
    image = memory.image()
    if data:
        assert image[pointer:pointer+len(payload)] == payload
    return pins


def i2c_groups(pins):
    clk, data = pins.clock, pins.data
    changes = [i for i in edges(data) if clk[i-1] and clk[i]]
    assert [data[i] for i in changes] in ([0, 1, 0, 0, 1], [0, 0, 1])
    rises = [i for i in edges(clk) if clk[i]]
    assert all(b-a >= 80 for a, b in zip(rises, rises[1:]))
    for start, end in zip(changes, changes[1:]):
        if data[start]:
            continue
        group = [i for i in rises if start < i < end]
        assert data[group.pop()] == 1 - data[end]  # setup for Sr or P
        assert len(group) >= 18 and len(group) % 9 == 0
        yield group


def i2c_exchange(device, pins):
    clk, data = pins.clock, pins.data
    times = bus_times(clk, data, 1e9 / RATE)
    required = set(STANDARD_MODE)
    if device == "EDID":
        required.remove("bus free between STOP and START")
    assert all(times[k] >= STANDARD_MODE[k] for k in required)
    if device == "M24C02":
        assert times["bus free between STOP and START"] >= 5e6
    packets = []
    for group in i2c_groups(pins):
        bits = [data[i] for i in group]
        packet = bytes(octet(bits[i:i+8]) for i in range(0, len(bits), 9))
        assert bits[8::9] == [0] * (len(packet)-1) + [packet[0] & 1]
        packets.append(packet)
    *writes, select, read = packets
    assert len(select) == 2 and select[0] % 2 == 0 and read[0] == select[0] + 1
    if device == "EDID":
        assert not writes
    else:
        write, = writes
        assert write[:2] == select
    return select, writes[0][2:] if writes else b"", read[1:]


# Controller traffic in wire order. Dummy bytes during reads are zero.
SPI = {
    "ADXL345": ["31 0b", "b1 00"],
    "CC1101": ["06 2b", "86 00"],
    "nRF24L01+": ["25 47", "05 00"],
    "nRF905": ["04 11", "14 00"],
    "ENC28J60": ["5f 00", "42 7b", "02 00"],
    "ST25R3916": ["0f 65", "4f 00"],
    "MRF24J40": ["03 6b", "05 92", "02 00", "04 00"],
    "W25Q80DV": ["06", "02 00 00 ad 63 00 c5", "03 00 00 ad 00 00 00"],
    "AVR ISP": ["ac530000 4000126d 480012a3 4c000000 20001200 28001200"],
}


def spi_target(device):
    # Build the entire stimulus before starting the chip. The host sees
    # only the machine FIFO. Its accesses consume clocks on this timeline.
    mode = {"ST25R3916": 1, "ADXL345": 3}.get(device, 0)
    idle = mode >> 1
    wave = []

    def hold(clocks, cs=1, clk=idle, bit=0):
        wave.extend([cs << 2 | clk << 1 | bit] * clocks)

    # SPI host port at 1 MHz. Allow seven host transactions between
    # bytes (a 40-bit transfer plus two SCKs takes 336 chip clocks).
    pause = 2400
    hold(128)
    for frame in SPI[device]:
        hold(160000 if device == "AVR ISP" else pause, 0)
        for j, value in enumerate(bytes.fromhex(frame)):
            if device == "AVR ISP" and j == 16:
                hold(36000, 0)
            for k in reversed(range(8)):
                bit = value >> k & 1
                for level in ([1-idle, idle] if mode & 1 else [idle, 1-idle]):
                    hold(48, 0, level, bit)
            hold(pause, 0, idle if mode & 1 else 1-idle, value & 1)
        hold(48, 0)
        hold(32000 if device == "W25Q80DV" and frame.startswith("02") else 4096)

    samples = iter(())
    b = Sim(spi=True, pads=lambda: next(samples, 4 | idle << 1))
    target = SpiWindow(b.host, device)
    begin = len(b.out)
    samples = iter(wave)
    while len(b.out) - begin < len(wave):
        target.poll()
    oe = b.oe[begin:begin+len(wave)]
    assert set(oe) == {0, 8}
    span = slice(begin, begin + len(wave))
    pins = Capture(b.line(1)[span], b.line(0)[span], b.line(2)[span], mode, b.line(3)[span])
    # A pull-down on idle MISO cannot substitute for driven zero bits.
    # Check ownership throughout every reply, including the ISP echo.
    selects = edges(pins.select)
    ticks = [i for i in edges(pins.clock) if pins.clock[i] == (mode != 1)]
    for start, stop in zip(selects[::2], selects[1::2]):
        assert not oe[start-1] and not any(oe[stop+32:stop+128])
        samples_in_frame = [t for t in ticks if start < t < stop]
        if device == "AVR ISP":
            reply = samples_in_frame
        elif device == "MRF24J40" and start in selects[-4::2]:
            reply = samples_in_frame[8:]
        elif start == selects[-2]:
            reply = samples_in_frame[32 if device == "W25Q80DV" else 8:]
        else:
            continue
        assert reply and all(oe[t-1:t+2] == [8] * 3 for t in reply)
    return pins


def spi_exchange(device, pins):
    mode = {"ST25R3916": 1, "ADXL345": 3}.get(device, 0)
    sent = spi_packets(pins, mode)
    received = spi_packets(replace(pins, data=pins.miso), mode)
    if device == "AVR ISP":
        # RESET remains low across all four-byte instructions.
        start, stop = edges(pins.select)
        rises = [i for i in edges(pins.clock) if pins.clock[i]]
        assert rises[0] - start >= RATE // 50  # 20 ms
        assert rises[128] - rises[127] >= 36000  # tWD_FLASH
        assert len(sent[0]) == 24
        return tuple(tuple(p[i:i+4] for i in range(0, 24, 4)) for p in (sent[0], received[0]))
    if device == "W25Q80DV":
        selects = edges(pins.select)
        assert selects[-2] - selects[-3] >= RATE // 250  # tPP, 4 ms
    return sent, received
