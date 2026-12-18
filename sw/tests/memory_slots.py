"""Outside master and edge-based 1-Wire judges, standard speed."""
from device_pins import edges
from mimic.drivers.onewire_device import rom_code
from mimic.drivers.onewire_memory import OneWireMemory
from mimic.sim import Sim

# Command sequences and lengths the controller clocks back.
DEVICES = {
    "DS28EA00": (0x42, "4e 34 f6 7f", "be", 9),
    "DS2408": (0x29, "cc 8b 00 43 21", "f0 8b 00", 2),
    "DS2433": (0x23, "0f 18 01 01 02 04 08 10 20 40 80", "aa", 11),
}


def capture(name):
    family, write, read, length = DEVICES[name]
    rom = rom_code(family, 0x123456789abc)
    wave = [1]*400

    def slot(one):
        low = 16 if one else 128
        wave.extend([0]*low + [1]*(160-low))

    for command in (write, read):
        wave.extend([0]*1040 + [1]*1040)
        for byte in b"\x55" + rom + bytes.fromhex(command):
            for n in range(8):
                slot(byte >> n & 1)
    reply = len(wave)
    for _ in range(length*8):
        slot(True)
    wave.extend([1]*400)
    samples = iter(())
    b = Sim(pads=lambda: next(samples, 1) & ~b.model.pads_oe)
    dev = OneWireMemory(b.host, rom, 2)
    start = len(b.oe)
    samples = iter(wave)
    while len(b.oe)-start < len(wave):
        dev.poll()
    pin = b.line(0)[start:start+len(wave)]
    assert set(b.oe[start:]) == {0, 1}
    assert not any(v & e for v,e in zip(b.out, b.oe))
    assert all(wave[i] == 1 and pin[i] == 1-b.oe[start+i] for i in range(reply+28, len(wave)-400, 160))
    changed = pin.copy()
    # Invert one complete read slot while preserving a legal slot length.
    t = reply + 160*(length*8-1)
    changed[t+16:t+80] = [1-pin[t+28]]*64
    return [pin], [changed], 2_000_000, "onewire_link:owr=0,onewire_network"


def check(name, signals):
    pin, = signals
    ticks = edges(pin)
    assert pin[0] == pin[-1] == 1
    packets = []
    reset = last = None
    for fall,rise in zip(ticks[::2], ticks[1::2]):
        width = rise-fall
        if width >= 960:
            assert width <= 1920
            packets.append([])
            reset = rise
        elif reset is not None:
            assert 30 <= fall-reset <= 120 and 120 <= width <= 480
            reset = None
            last = None
        else:
            if last is not None:
                assert 120 <= fall-last <= 240
            last = fall
            assert packets
            offset = {"DS28EA00": 10, "DS2408": 12, "DS2433": 10}[name]
            reading = len(packets) == 2 and len(packets[-1]) >= offset*8
            # 2 MHz. Read zeros must cover the sample and release
            # within 60 us. Write zeros must persist for at least 60 us.
            if reading:
                assert 2 <= width <= 120
            else:
                assert 2 <= width <= 28 or 120 <= width <= 240
            packets[-1].append(pin[fall+28])
    assert len(packets) == 2 and all(len(p) % 8 == 0 for p in packets)
    write, read = [bytes(sum(bit << j for j,bit in enumerate(bits[i:i+8]))
                         for i in range(0, len(bits), 8)) for bits in packets]
    family = {"DS28EA00": 0x42, "DS2408": 0x29, "DS2433": 0x23}[name]
    assert write[:9] == read[:9] and write[:2] == bytes([0x55, family])
    assert int.from_bytes(write[2:8], "little") == 0x123456789abc
    assert valid_crc(write[1:9])
    write, read = write[9:], read[9:]
    if name == "DS28EA00":
        assert write == bytes([78, 52, 246, 127]) and read[0] == 190
        assert read[1:3] == b"\x50\x05" and read[3:6] == write[1:]
        assert read[6:9] == bytes([255, 12, 16]) and len(read) == 10 and valid_crc(read[1:])
    elif name == "DS2408":
        assert write[:3] == bytes([204, 139, 0]) and read[:3] == bytes([240, 139, 0])
        assert read[3:] == write[3:] == bytes([67, 33])  # mask and polarity
    else:
        assert write[:3] == bytes([15, 24, 1]) and read[:4] == bytes([170, 24, 1, 31])
        assert read[4:] == write[3:] == bytes(1 << i for i in range(8))


def valid_crc(data):
    # Feed LSB first into the non-reflected x^8+x^5+x^4+1 divider.
    value = 0
    for byte in data:
        for k in range(8):
            value = (value << 1) | (byte >> k & 1)
            if value >= 256:
                value ^= 0x131
    return value == 0
