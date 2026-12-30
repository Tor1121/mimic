"""Local synthetic checks. Run with pytest or execute this file directly."""
from hashlib import sha256
from itertools import groupby
from time import perf_counter

from mimic.sim import Sim
from mimic import regs as R

from driver import DRAIN, RX_HZ, TX_HZ, arm, receive, send


def reading(kind, ident, ok, pressed, ch, deg, rh=None):
    d = dict(model="Prologue-TH", subtype=kind, id=ident, battery_ok=ok,
             button=pressed, channel=ch, temperature_C=deg)
    if rh is not None:
        d["humidity"] = rh
    return d


A = reading(9, 17, 1, 0, 2, 21.5, 53)
B = reading(5, 255, 0, 1, 4, -12.3)
C = reading(9, 0, 0, 0, 1, 0.0, 0)


def bits(d):
    fields = (d["subtype"], d["id"], d["battery_ok"], d["button"],
              d["channel"] - 1, round(d["temperature_C"] * 10) % 4096,
              d.get("humidity", 204))
    return "".join(format(v, f"0{w}b") for v, w in
                   zip(fields, (4, 8, 1, 1, 2, 12, 8)))


def inspect_send(s):
    assert TX_HZ == 8000
    n = len(s.out)
    assert len(s.inp) == len(s.pc) == len(s.oe) == n
    assert not any(s.inp)
    assert s.oe == [0] * 202 + [1] * (n - 202)
    assert set(s.out) == {0, 1}
    assert s.line(0) == s.out
    runs = [(level, len(list(group))) for level, group in groupby(s.line(0))]
    assert runs.pop(0) == (0, 203)
    assert len(runs) == 520
    assert runs[::2] == [(1, 4)] * 260
    assert runs[-1] == (0, 400)
    spaces = [duration for level, duration in runs[1::2]]
    assert all(1 <= t * 125 <= 100000 for _, t in runs)
    copies = []
    for i in range(7):
        assert spaces[37*i] == 72
        copies.append("".join({16: "0", 32: "1"}[gap]
                              for gap in spaces[37*i+1:37*i+37]))
    assert len(set(copies)) == 1
    row = copies[0]
    assert len(row) == 36 and row[:4] == "1001"
    temp = int(row[16:28], 2) - (4096 if row[16] == "1" else 0)
    rh = int(row[28:], 2)
    decoded = reading(int(row[:4], 2), int(row[4:12], 2), int(row[12]),
                      int(row[13]), int(row[14:16], 2)+1, temp / 10,
                      None if rh == 204 else rh)
    print("TX", n, f"{int(row, 2):09x}", [decoded])
    return [decoded], row


def test_send():
    seeds = []
    for i in range(3):
        digest = sha256(f"5:prologue:{i}".encode()).digest()
        seeds.append(1 + int.from_bytes(digest, "big") % 63)
    assert seeds == [17, 11, 43]
    for value in seeds:
        want = dict(A, id=value)
        for faulty in (False, True):
            got, row = inspect_send(send(value, wrong=faulty))
            assert (got == [want]) == (not faulty)
            assert (row == bits(want)) == (not faulty)
            assert got == [dict(want, button=int(faulty))]


def burst(rows, *, lead=True, jitter=False, final=1200):
    """Independent fixture. All durations here are in 24 kHz clocks."""
    signal = bytearray()

    def pulse(gap):
        width = 12 if not jitter else 9 + len(signal) % 7
        signal.extend([1] * width)
        signal.extend([0] * gap)

    for i, row in enumerate(rows):
        if lead or i:
            pulse(216 if not jitter else 200 + i)
        for k, b in enumerate(row):
            delta = (k * 11 + i) % 17 - 8 if jitter else 0
            pulse((48 if b == "0" else 96) + delta)
    pulse(final)
    return signal


def listen(signal, faulty=False):
    assert RX_HZ == 24000 and DRAIN == 6144
    source = iter(())
    sim = Sim(pads=lambda: next(source, 0), store=True)
    arm(sim, wrong=faulty)
    setup = len(sim.inp)
    source = iter(signal)
    actual = receive(sim, len(signal))
    n = len(sim.inp)
    assert setup == 1189 and n == setup + len(signal) + DRAIN
    assert bytes(sim.inp) == bytes(setup) + signal + bytes(DRAIN)
    assert not any(sim.oe) and not any(sim.out)
    assert sim.bus.read(R.STORE_BANK) == 8
    assert sim.bus.read(R.PIO_COMPAT) == sim.bus.read(R.INPUT_SYNC_BYPASS) == 0
    assert sim.bus.read(R.FLEVEL) == 0
    assert sim.bus.read(R.FDEBUG) & 0xF0FFFFFF == 0  # TXSTALL on blocking pulls is normal
    print("RX", len(signal), n, actual)
    return actual


def test_receive():
    for want in (A, B, C):
        signal = burst([bits(want)] * 7)
        for faulty in (False, True):
            got = listen(signal, faulty)
            assert (got == [want]) == (not faulty)
            assert len(got) == 1
            assert got[0]["id"] == (want["id"] ^ (255 if faulty else 0))


def test_matching_and_order():
    a, b, c = map(bits, (A, B, C))
    # Differences in each of the three separately compared store words.
    variants = [bits(dict(A, subtype=5)), bits(dict(A, id=16)),
                bits(dict(A, humidity=52))]
    rows = [variants[0], a, variants[1], a+"1", variants[2], a, a+"0"]
    stream = (burst(rows, jitter=True) + burst([b] * 4, lead=False)
              + burst([b] * 4) + burst([c] * 4, final=0))
    assert listen(stream) == [A, B, B, C]


def test_rejection():
    a = bits(A)
    variants = [bits(dict(A, subtype=5)), bits(dict(A, id=16)),
                bits(dict(A, humidity=52))]
    stream = (burst([a, variants[0], a, variants[1], a, variants[2], a+"00"])
              + burst(["10101010"] + [a] * 4, lead=False)
              + burst([bits(dict(A, subtype=8))] * 4)
              + burst([a] * 3 + [a[:-1]])
              + burst([a]))
    assert listen(stream) == []


def test_gap_windows():
    # The four possible threshold-adjacent data gaps and both ends
    # of the separator interval. Long high enough for every polling phase.
    signal = bytearray()
    for gap in (169, 240, 169, 240):
        signal += bytes([1]) * 12 + bytes(gap)
        for i, b in enumerate(bits(A)):
            clocks = (48, 71) if b == "0" else (72, 168)
            signal += bytes([1]) * 12 + bytes(clocks[i % 2])
    signal += bytes([1]) * 12 + bytes(241)
    assert listen(signal) == [A]


def test_limits():
    low = reading(5, 128, 1, 1, 3, -204.8, 100)
    high = reading(9, 127, 0, 0, 4, 204.7, 1)
    stream = (burst(["0" * 9] + [bits(low)] * 4, lead=False)
              + burst([bits(high)] * 4, jitter=True))
    assert listen(stream) == [low, high]


if __name__ == "__main__":
    start = perf_counter()
    for check in (test_send, test_receive, test_matching_and_order, test_rejection, test_gap_windows, test_limits):
        check()
        print(check.__name__, "passed", round(perf_counter() - start, 3), "s cumulative")
