"""8N1 and MDIO pin checks. Compare the reply to the preceding request."""
from mimic.drivers.reserve_serial import Cfp, SerialDevice
from mimic.sim import Sim
from reserve_i2c_pins import edges

CASES = ("PAN1321", "Amulet ASCII", "TMP107", "CFP")


def run(wave, name):
    stream = iter(())
    board = Sim(pads=lambda: (next(stream, 1) & ~board.model.pads_oe)
                | (board.model.pads_out & board.model.pads_oe))
    target = Cfp(board.host) if name == "CFP" else SerialDevice(board.host, name)
    start = len(board.oe)
    stream = iter(wave)
    while len(board.oe)-start < len(wave):
        target.poll()
    slot, expected = {
        "PAN1321": (0, [1]),
        "CFP": (0, [0x0e, 0x2032]),
        "Amulet ASCII": (4 * 0x9f, list(b"Z43\0")),
        "TMP107": (2, [0x1980]),
    }[name]
    assert board.host.store_read(slot, len(expected)) == expected
    span = slice(start, start+len(wave))
    return board.line(0)[span], board.line(1)[span], board.oe[span]


def capture(name):
    if name == "CFP":
        return management()
    shared = name == "TMP107"
    wave = [3]*128
    windows = []

    def send(data, gap):
        for byte in data:
            for level in [0] + [(byte >> i) & 1 for i in range(8)] + [1]:
                wave.extend([level | 2]*32)
        windows.append((len(wave), len(wave)+gap))
        wave.extend([3]*gap)

    if shared:
        send(bytes.fromhex("55 08 a2 80 19"), 4096)
        send(bytes.fromhex("55 0a a2"), 1000)
    elif name == "Amulet ASCII":
        send(b"\xd79FZ43\x00", 500)
        send(b"\xd29F", 2600)
        send(b"\xf0", 256)
    else:
        send(b"AT+JAAC=1\r\n", 1600)
    rx, tx, oe = run(wave, name)
    assert set(oe) == {0, 1 if shared else 2}
    for t, drive in enumerate(oe):
        if drive:
            assert any(lo <= t < hi for lo, hi in windows)
    lines = [rx] if shared else [rx, tx]
    starts = frames(lines[-1])
    for _, t in starts[-2 if shared else 0:]:
        assert all(oe[t+16+32*i] for i in range(10))
    t = starts[{"TMP107": -1, "Amulet ASCII": -2, "PAN1321": 1}[name]][1]+32
    bad = lines[-1].copy()
    bad[t:t+32] = [1-bad[t]]*32
    baud = 9600 if shared else 115200
    # Amulet's decoder has one parser for both directions. Give it the
    # display's output alone. PAN1321 distinguishes host TX and host RX.
    channel = {"TMP107": "rx=0", "Amulet ASCII": "rx=1", "PAN1321": "tx=0:rx=1"}[name]
    return lines, lines[:-1]+[bad], baud*32, f"uart:{channel}:baudrate={baud}"


def frames(data):
    out = []
    at = 1
    while True:
        try:
            t = data.index(0, at)
        except ValueError:
            return out
        assert data[t-1] and t+320 <= len(data)
        bits = [data[t+16+32*i] for i in range(10)]
        for i, bit in enumerate(bits):
            assert data[t+32*i:t+32*(i+1)] == [bit]*32
        assert bits[0] == 0 and bits[9] == 1
        out.append((sum(b << i for i, b in enumerate(bits[1:9])), t))
        at = t+320


def check(name, pins):
    if name == "CFP":
        return check_mdio(*pins)
    packets = [frames(line) for line in pins]
    words = [bytes(b for b, t in row) for row in packets]
    if name == "TMP107":
        # TI figures 26 and 27, A = 1, high limit 1. LSB first.
        seq, = words
        assert len(seq) == 10 and seq[0] == seq[5] == 85
        assert seq[1] == 1 << 3 and seq[6] == seq[1] | 2
        assert seq[2] == seq[7] == (0xa0 | 2)
        assert seq[3:5] == seq[8:] and int.from_bytes(seq[8:], "little") == int(25.5 * 64) << 2
        assert 0 <= packets[0][8][1] - packets[0][7][1] - 320 <= 48
        return
    host, device = words
    sent, reply = packets
    if name == "PAN1321":
        assert host == b"AT+JAAC=1\r\n" and device == b"OK\r\n"
        assert reply[0][1] >= sent[-1][1]+320
    else:
        assert host == b"\xd79FZ43\0\xd29F\xf0"
        assert device[:2] == bytes([240, 226]) and device[2:] == host[1:7]
        assert sent[6][1]+320 <= reply[0][1] < sent[7][1]-319
        assert sent[9][1]+320 <= reply[1][1] and reply[-1][1]+320 <= sent[-1][1]


def management():
    wave = [1]*96
    for cmd, data in ((0, 0xa010), (1, 0x2032), (0, 0xa010), (3, None),
                      (0, 0x8000), (3, None)):
        tail = (1 << 18) - 1 if data is None else 2 << 16 | data
        word = (cmd << 28) | (1 << 18) | tail
        for b in "1"*32 + f"{word:032b}":
            wave.extend([int(b)]*40 + [int(b)+2]*40)
    wave.extend([1]*96)
    data, clk, oe = run(wave, "CFP")
    ticks = [t for t in edges(clk) if clk[t]]
    expected = [0]*64*6
    for frame in (3, 5):
        expected[frame*64+47:(frame+1)*64] = [1]*17
    assert [oe[t] for t in ticks] == expected and not oe[-1]
    bad = data.copy()
    t = ticks[-1]
    bad[t-20:t+30] = [1-data[t]]*50
    return [clk, data], [clk, bad], 8_000_000, "mdio:mdc=0:mdio=1"


def check_mdio(clk, data):
    ticks = [t for t in edges(clk) if clk[t]]
    assert len(ticks) == 384 and all(b-a == 80 for a, b in zip(ticks, ticks[1:]))
    assert all(data[t-2] == data[t] == data[t+1] for t in ticks)
    seen = []
    for start in range(0, len(ticks), 64):
        frame = int("".join(str(data[t]) for t in ticks[start:start+64]), 2)
        assert frame >> 30 == 0xffffffff << 2
        assert frame >> 16 & 4095 == 6  # port 0, device 1 and TA 10 or Z0
        seen.append((frame >> 28 & 3, frame & 65535))
    assert seen[:3] == [(0, 0xa010), (1, 0x2032), (0, 0xa010)]
    assert seen[3:] == [(3, seen[1][1]), (0, 0x8000), (3, 14)]
