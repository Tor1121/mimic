"""External I2C controller and wire judge, independent of the register driver."""
from mimic.asm import assemble
from mimic.drivers.reserve_i2c import RegisterDevice
from mimic.peers import I2CController
from mimic.sim import Sim
from util import EXAMPLES

PROGRAMS = assemble((EXAMPLES / "i2c_target.pio").read_text())
# Seven-bit address, complete writes, register selection and byte count.
# A final pointer selection uses a repeated START.
CASES = {
    "MXC6225XU": (21, [], 0, 2),
    "XFP": (80, ["01 02"], 0, 2),
    "MLX90614": (90, [], 7, 3),
    "ADS1115": (72, ["02 e8 00"], 2, 2),
    "PCA9685": (64, ["08 b4"], 8, 1),
    "INA219": (64, ["05 10 02"], 5, 2),
    "TMP117": (72, ["02 14 c0"], 2, 2),
    "PCA9548A": (112, ["42"], None, 1),
    "LPS22HB": (92, ["0c 6c 01"], 12, 2),
    "HDC1080": (64, ["02 05 00"], 2, 2),
    "DAC7571": (76, ["0a 35"], None, 0),
    "LP5012": (20, ["04 96"], 4, 1),
}


def edges(line):
    return [i for i in range(1, len(line)) if line[i] != line[i-1]]


def capture(name):
    address, writes, pointer, count = CASES[name]
    script = [("w", address, bytes.fromhex(w)) for w in writes]
    if pointer is not None:
        script.append(("w", address, bytes([pointer]), True))
    if count:
        script.append(("r", address, count))
    controller = I2CController(script, half=50)
    enabled = False
    released = []

    def pads():
        if not enabled:
            return 3
        scl, sda = controller.scl_out, controller.sda_out
        released.append(sda)
        sda &= ~b.model.pads_oe
        controller.step(scl, sda)
        return scl << 1 | sda

    b = Sim(pads=pads)
    device = RegisterDevice(b.host, PROGRAMS, name)
    start = len(b.oe)
    enabled = True
    while not controller.done:
        assert len(b.oe) - start < 25000
        device.poll()
    # Verify the backing words separately from the wire comparison.
    for write in writes:
        data = bytes.fromhex(write)
        if pointer is None:
            slot = 0
        else:
            slot, data = data[0], data[1:]
        words = list(data) if name == "LPS22HB" else [int.from_bytes(data, "big")]
        assert b.host.store_read(slot, len(words)) == words
    clk, sda = b.line(1)[start:], b.line(0)[start:]
    oe = b.oe[start:]
    assert set(oe) == {0, 1} and not any(v & e for v, e in zip(b.out[start:], oe))
    ticks = [t for t in edges(clk) if clk[t]]
    # Each address and write byte ends with a target ACK. On reads
    # the target drives the data and releases every ninth clock.
    i = 0
    for direction, _, payload, *_ in script:
        for byte in range(1 + (payload if direction == "r" else len(payload))):
            for bit, t in enumerate(ticks[i:i+9]):
                device_turn = (direction == "r" and byte > 0) != (bit == 8)
                if device_turn:
                    assert released[t] and oe[t] == 1 - sda[t]
                else:
                    assert not oe[t]
            i += 9
        i += 1  # SCL rises for STOP or repeated START
    assert i == len(ticks)
    sample = ticks[-3 if count else -2]  # last data bit or DAC ACK
    bad = sda.copy()
    bad[sample-12:sample+60] = [1-sda[sample]] * 72
    return [clk, sda], [clk, bad], 10_000_000, "i2c:scl=0:sda=1"


def packets(clk, data):
    # A repeated START and a STOP each have one extra rising clock.
    assert clk[0] == clk[-1] == data[0] == data[-1] == 1
    marks = [i for i in edges(data) if clk[i-1] and clk[i]]
    clocks = edges(clk)
    assert all(b-a >= 47 for a, b in zip(clocks, clocks[1:]))
    out = []
    for start, end in zip(marks, marks[1:]):
        if data[start]:
            assert not data[end] and end-start >= 47
            continue
        ticks = [t for t in clocks if start < t < end and clk[t]]
        assert len(ticks) >= 19 and len(ticks) % 9 == 1
        assert all(data[t-2] == data[t] == data[t+1] for t in ticks)
        bits = [data[t] for t in ticks[:-1]]
        frame = bytes(sum(bits[i+j] << (7-j) for j in range(8)) for i in range(0, len(bits), 9))
        assert bits[8::9] == [0]*(len(frame)-1) + [frame[0] & 1]
        out.append((frame, bool(data[end])))
    return out


def check(name, pins):
    observed = packets(*pins)
    if name == "DAC7571":
        (write, stop), = observed
        assert stop and write[0] == 0x98 and len(write) == 3
        assert write[1] >> 4 == 0 and int.from_bytes(write[1:], "big") == 2613
        return
    read, stop = observed.pop()
    assert stop and read[0] & 1
    data = read[1:]
    if name == "PCA9548A":
        assert observed == [(b"\xe0\x42", True)] and read == b"\xe1\x42"
        return
    select, stop = observed.pop()
    assert not stop and len(select) == 2 and read[0] == select[0]+1
    if name == "MXC6225XU":
        assert not observed and select == b"\x2a\0" and data == bytes([37, 54])
    elif name == "MLX90614":
        # Figure 8. Verify the PEC by dividing the entire codeword.
        assert not observed and select == b"\xb4\x07" and len(data) == 3
        assert int.from_bytes(data[:2], "little") == 15058
        word = int.from_bytes(select + read, "big")
        while word >= 256:
            word ^= 0x107 << (word.bit_length()-9)
        assert word == 0
    elif name == "XFP":
        assert observed == [(b"\xa0\x01\x02", True)] and select == b"\xa0\0"
        assert data == b"\x06\x02"  # identifier and line-side loopback
    else:
        (write, stopped), = observed
        assert stopped and write[:2] == select and data == write[2:]
        # Write bytes and field meanings from the data sheets.
        addr, reg, size, code = {
            "ADS1115": (0x90, 2, 2, -6144 & 65535),  # signed low limit
            "PCA9685": (0x80, 8, 1, 180),  # LED0_OFF_L
            "INA219": (0x80, 5, 2, 2049 << 1),  # calibration bit 0 reserved
            "TMP117": (0x90, 2, 2, int(41.5 * 128)),
            "LPS22HB": (0xb8, 12, 2, int(22.75 * 16)),
            "HDC1080": (0x80, 2, 2, 1 << 10 | 1 << 8),
            "LP5012": (0x28, 4, 1, 150),
        }[name]
        assert select == bytes([addr, reg]) and len(data) == size
        assert int.from_bytes(data, "little" if name == "LPS22HB" else "big") == code
