"""Plain pytest tests. Also executable as a script with only the stdlib and Mimic."""
import hashlib
from itertools import groupby
from time import perf_counter

from mimic.sim import Sim
import driver


SEEDS = (55, 4, 56)
FRAMES = ("fd800037aa7fffc7", "fd800004aa7ffffa", "fd800038aa7fffc6")
TX_HALF = 9
RX_HALF = 36


def reading(identifier, button):
    return dict(model="PowerSmart-Remote", id=identifier, channel=identifier >> 16,
                data=(identifier >> 8) & 255, button=button,
                control={0: "Unknown", 1: "Down", 2: "Up", 3: "Stop"}[button],
                mic="CHECKSUM")


def encode(identifier, button):
    middle = ((button >> 1) << 15) | ((identifier >> 8) << 1) | (button & 1)
    a, b = divmod(middle, 256)
    y = identifier & 255
    return bytes([253, a, b, y, 170, 255 - a, 255 - b, (254 - y) % 256])


def levels(frame):
    return [level for byte in frame for n in reversed(range(8))
            for level in ((1, 0) if byte & (1 << n) else (0, 1))]


def runs(samples):
    return [(v, sum(1 for _ in g)) for v, g in groupby(samples)]


def test_profile():
    selected = []
    for i in range(3):
        digest = hashlib.sha256(f"5:power_smart:{i}".encode()).digest()
        value = int.from_bytes(digest, "big") % 63 + 1
        if value not in selected:
            selected.append(value)
    assert tuple(selected) == SEEDS
    assert tuple(encode(i, 2).hex() for i in SEEDS) == FRAMES
    assert driver.TX_HZ * 225 == TX_HALF * 1_000_000
    assert driver.RX_HZ * 225 == RX_HALF * 1_000_000


def inspect_tx(sim):
    """Inspect only the bench pads. A bad check is a completed, rejected copy."""
    assert not any(sim.inp)
    line = sim.line(0)
    assert line == sim.out
    assert len(line) == len(sim.inp) == len(sim.pc) == len(sim.oe) == 11418
    assert sim.oe == [0] * 177 + [1] * (len(line) - 177)
    start = line.index(1)
    assert start == 202
    active = line[start:]
    timing = runs(active)
    assert 2 <= len(timing) <= 2400 and len(timing) % 2 == 0
    assert all(level == 1 - i % 2 and 1 <= width * 25 <= 100000
               for i, (level, width) in enumerate(timing))
    assert all(n in (9, 18) for _, n in timing[:-1])
    assert timing[-1][1] in (2000, 2009)
    assert active[8 * 128 * TX_HALF:] == [0] * 2000
    cells = active[:-2000:TX_HALF]
    assert len(cells) == 1024
    assert active[:-2000] == [v for v in cells for _ in range(TX_HALF)]
    copies = []
    answers = []
    for pos in range(0, len(cells), 128):
        wire = cells[pos:pos + 128]
        assert wire[:16] == [int(c) for c in "1010101010100110"]
        assert all(u != v for u, v in zip(wire[::2], wire[1::2]))
        frame = int("".join(map(str, wire[::2])), 2).to_bytes(8, "big")
        copies.append(frame)
        fd, a, b, y, aa, na, nb, check = frame
        assert fd == 253 and aa == 170 and a + na == b + nb == 255
        if (y + check) % 256 == 254 and not answers:
            channel = (a >> 1) & 63
            data = (a & 1) * 128 + (b >> 1)
            button = (a >> 7) * 2 + (b & 1)
            answers.append(reading(channel * 65536 + data * 256 + y, button))
    assert copies == copies[:1] * 8
    print("TX", copies[0].hex(), len(timing) // 2, "pairs, final us",
          timing[-1][1] * 25, answers)
    return answers, copies[0], active


def test_send():
    for value, hex_bytes in zip(SEEDS, FRAMES):
        expected = [reading(value, 2)]
        frame = bytes.fromhex(hex_bytes)
        for wrong in (False, True):
            result, seen, wave = inspect_tx(driver.send(value, wrong=wrong))
            assert (result == expected) == (not wrong)
            if wrong:
                assert not result
                assert seen == frame[:-1] + bytes([frame[-1] + 1])
            else:
                assert seen == frame
                reference = [v for v in levels(frame) * 8 for _ in range(9)]
                assert wave == reference + [0] * 2000


def samples(cells, width=RX_HALF):
    return bytes(v for v in cells for _ in range(width))


def listen(signal, wrong=False):
    source = iter(())
    sim = Sim(pads=lambda: next(source, 0))
    driver.arm(sim, wrong=wrong)
    setup = len(sim.oe)
    assert setup == 458
    source = iter(signal)
    result = driver.receive(sim, len(signal))
    assert not any(sim.oe) and not any(sim.out)
    assert len(sim.oe) == setup + len(signal) + 256
    print("RX", len(signal), "input clocks,", len(sim.oe), "total,", result)
    return result


def test_receive():
    for value, hex_bytes in zip(SEEDS, FRAMES):
        expected = [reading(value, 2)]
        signal = samples(levels(bytes.fromhex(hex_bytes)) * 8) + bytes(8000)
        for wrong in (False, True):
            result = listen(signal, wrong=wrong)
            assert (result == expected) == (not wrong)
            if wrong:
                assert not result


def test_fields_and_bursts():
    # Nonzero fields span A and B. Test both sides of the small-id boundary,
    # Y=255 wraparound, unequal copies, duplicate bursts and all four commands.
    cases = [(0x2BB6FF, 3), (0x2BB6FF, 3), (63, 0), (64, 1), (0x3FFFFE, 2)]
    signal = bytes(31)
    for i, (identifier, button) in enumerate(cases):
        first = levels(encode(identifier, button))
        other = levels(encode(123456, 0))
        signal += samples(first + other, width=32 + 2 * i) + bytes(240)
    assert listen(signal) == [reading(*pair) for pair in cases]


def test_reject_and_reacquire():
    frame = encode(0x198F20, 3)
    damaged = []
    for index in (0, 4, 5, 6, 7):
        bad = bytearray(frame)
        bad[index] ^= 1
        damaged += levels(bad)
    for pos, value in ((30, 0), (100, 1)):
        bad = levels(frame)
        bad[pos:pos + 2] = [value, value]
        damaged += bad
    # Seven different faults, then one good copy without a gap.
    assert listen(samples(damaged)) == []
    assert listen(samples(damaged + levels(encode(88, 1)))) == [reading(88, 1)]
    # Stretch a double run into a forbidden triple of each polarity.
    cells = levels(frame)
    for v in (0, 1):
        index = next(i for i in range(17, 126) if cells[i] == cells[i+1] == v)
        assert listen(samples(cells[:index] + [v] + cells[index:])) == []
    # A break during the second word must not splice two partial copies.
    assert listen(samples(cells[:91]) + bytes(224) + samples(cells[91:])) == []


def test_edge_tracking():
    # Unsynchronised prefix, then deliberate pulse bias and varying edge errors.
    frame = levels(encode(0x01A79B, 1))
    signal = bytearray(samples([1, 0, 0, 1, 1, 0]))
    for i, (level, count) in enumerate(runs(frame * 2)):
        clocks = 36 * count + (6 if level else -6) + 2 * (i % 5 - 2)
        signal.extend([level] * clocks)
    assert listen(bytes(signal)) == [reading(0x01A79B, 1)]


def test_reset_boundary():
    # Even Y ends high, so the explicit gap is the entire low interval.
    first = samples(levels(encode(40, 2)))
    following = samples(levels(encode(42, 1)))
    for gap in (159, 160, 161):
        expected = [reading(40, 2)]
        if gap >= 160:
            expected.append(reading(42, 1))
        assert listen(first + bytes(gap) + following) == expected


if __name__ == "__main__":
    start = perf_counter()
    for test in (test_profile, test_send, test_receive, test_fields_and_bursts,
                 test_reject_and_reacquire, test_edge_tracking, test_reset_boundary):
        test()
        print("PASS", test.__name__)
    print(f"Elapsed {perf_counter() - start:.3f} s")
