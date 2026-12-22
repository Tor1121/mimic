"""Clock-by-clock pad checks and native DSView evidence for the FSI write."""
import hashlib
import os
from pathlib import Path
import subprocess

import pytest
from mimic.sim import Sim

import driver

SLAVE = 0
ADDRESS = 0x12345
WAIT = 2
RATE = 40_000_000


def cases():
    values = []
    i = 0
    while len(values) < 3:
        digest = hashlib.sha256(f"4b:fsi:{i}".encode()).digest()
        byte = int.from_bytes(digest, "big") % 256
        if byte not in values:
            values.append(byte)
        i += 1
    return values


def checked(bits):
    """Append the remainder of polynomial long division, including start."""
    dividend = int(bits, 2) << 4
    while dividend.bit_length() > 4:
        dividend ^= 0b10111 << (dividend.bit_length() - 5)
    return bits + f"{dividend:04b}"


HEADER = f"1{SLAVE:02b}1000{ADDRESS:021b}0"
ACK = checked(f"1{SLAVE:02b}00")


def command(data):
    return checked(HEADER + f"{data:08b}")


def master(data, source=driver.SOURCE, reply=ACK, spi=False):
    # Observe completed clock edges. Only answer a properly addressed
    # byte write with correct CRC, independently of its payload value.
    request = ""
    rises = 0
    ownership = []

    def pads():
        nonlocal request, rises
        level = 3
        driving = False
        if len(sim.out) >= 2:
            prev, clk = ((sim.out[j] if sim.oe[j] & 2 else sim.inp[j]) & 2
                         for j in (-2, -1))
            if prev and not clk and len(request) < 41:
                assert sim.oe[-1] == 3
                request += str(1 ^ (sim.out[-1] & 1))
            if not prev and clk:
                rises += 1
            i = rises - (41 + 16 + WAIT)
            if 0 <= i < len(reply) and request.startswith(HEADER) and checked(request[:37]) == request:
                driving = True
                level ^= int(reply[i])
        ownership.append(driving)
        return level

    sim = Sim(pads=pads, spi=spi)
    driver.write_byte(sim.host, SLAVE, ADDRESS, data, source)
    sim.run(360)
    return sim, ownership


def samples(sim):
    assert (sim.model.n_sm, sim.model.imem_size, len(sim.model.mem)) == (4, 32, 1024)
    return bytes(d | c << 1 for d, c in zip(sim.line(0), sim.line(1)))


def check_master(sim, ownership, data, reply=ACK):
    d, c = sim.line(0), sim.line(1)
    falls = [i for i in range(1, len(c)) if c[i-1] and not c[i]]
    bits = command(data) + "0" * (16 + WAIT) + reply + "0" * 16
    first = falls[0]
    assert falls == list(range(first, first + 4 * len(bits), 4))
    assert all(d[:first-1]) and all(c[:first])
    assert all(d[falls[-1]+3:]) and all(c[falls[-1]+2:])
    for k, (f, bit) in enumerate(zip(falls, bits)):
        assert c[f-1:f+3] == [1, 0, 0, 1]
        assert d[f-1:f+3] == [1 ^ int(bit)] * 4
        chip_oe = 3 if k < 57 or k >= 57 + WAIT + 9 else 2
        assert sim.oe[f-1:f+3] == [chip_oe] * 4
        assert ownership[f-1:f+3] == [57 + WAIT <= k < 57 + WAIT + 9] * 4
    assert not any(en & 1 and peer for en, peer in zip(sim.oe, ownership))
    assert not any(ownership[:first-1] + ownership[falls[-1]+3:])
    assert sim.host.rx_level(1) == 1
    return first


def decode(name, raw, rate):
    directory = Path(os.environ["CAPTURE_DIR"])
    capture = directory / name
    capture.mkdir(exist_ok=True)
    (capture / "samples.bin").write_bytes(raw)
    with (
        (capture / "samples.bin").open("rb") as inp,
        (capture / "judge.tsv").open("wb") as out,
        (capture / "judge.err").open("wb") as err,
    ):
        subprocess.run([directory / "capture4", os.environ["DECODERS"], "fsi", "fsi", str(rate)],
                       stdin=inp, stdout=out, stderr=err, check=True)
    return [line.split("\t") for line in (capture / "judge.tsv").read_text().splitlines()]


def reverse(data, corrupt=False):
    sim = Sim()
    sim.pads_in = 3
    driver.listen(sim.host, SLAVE, ADDRESS)
    sim.run(20)
    start = len(sim.out)
    request = command(data)
    if corrupt:
        request = request[:-1] + str(1 ^ int(request[-1]))
    # Peer supplies clock and write, and releases DATA across poll and ACK.
    for bit in request + "0" * (16 + WAIT + 9 + 16):
        sim.run(6)  # after the prior rising edge
        sim.pads_in = 3 ^ int(bit)
        sim.run(2)
        sim.pads_in &= 1
        sim.run(8)
        sim.pads_in |= 2
    sim.run(24)
    return sim, start


def check_reverse(sim, start, data):
    d, c = sim.line(0), sim.line(1)
    bits = command(data) + "0" * (16 + WAIT) + ACK + "0" * 16
    assert all(d[:start]) and all(c[:start])
    for k, bit in enumerate(bits):
        t = start + k * 16
        assert c[t:t+16] == [1] * 8 + [0] * 8
        assert d[t+6:t+17] == [1 ^ int(bit)] * 11
    reply_start = start + (57 + WAIT) * 16
    assert sim.oe == ([0] * (reply_start + 5) + [1] * (9 * 16 - 2)
                      + [0] * (len(d) - reply_start - 9 * 16 - 3))
    assert all(d[start+len(bits)*16:]) and all(c[start+len(bits)*16:])
    assert sim.host.get(0) == int(HEADER, 2)
    assert sim.host.get(0) == int(command(data)[29:], 2)


def check_decoder(rows, first, period, expected):
    # Bind each annotation to this request's rising edges, and the ACK
    # to its own falling edges. Check the data field independently of CRC.
    r = first + period // 2
    a = first + (57 + WAIT) * period

    def field(edge, lo, hi, klass):
        matches = [row[3:] for row in rows if row[:3] == [
            str(edge + period * lo), str(edge + period * hi), str(klass)]]
        assert len(matches) == 1
        return matches[0][0]

    assert field(r, 0, 1, 1) == "START"
    assert field(r, 1, 3, 5) == "Slave ID: 0x0"
    assert field(r, 3, 6, 6) == "Command: ABS_ADR (0x04/3)"
    assert field(r, 6, 7, 3) == "Direction: Write"
    assert field(r, 7, 28, 5) == "Address: 0x012345"
    assert field(r, 28, 29, 3) == "Data Size: BYTE"
    actual = field(r, 29, 37, 5)
    assert actual == f"Data: 0x{expected:02x}", f"wrong write byte: {actual}"
    assert field(r, 37, 41, 7) == f"CRC: 0x{int(command(expected)[-4:], 2):x} (GOOD)"
    assert field(a, 0, 1, 1) == "START"
    assert field(a, 1, 3, 5) == "Slave ID: 0x0"
    assert field(a, 3, 5, 6) == "Response: ACK (0x00/2)"
    assert field(a, 5, 9, 7) == "CRC: 0x2 (GOOD)"


@pytest.mark.parametrize("rate", [RATE, 48_000_000])
@pytest.mark.parametrize("data", cases())
def test_write(rate, data):
    sim, oe = master(data)
    rows = decode(f"m{rate//10**6}-{data:02x}", samples(sim), rate)
    first = check_master(sim, oe, data)
    check_decoder(rows, first, 4, data)
    assert driver.acknowledged(sim.host, SLAVE)


@pytest.mark.parametrize("data", cases())
@pytest.mark.parametrize("rate", [RATE, 48_000_000])
def test_mutation(data, rate):
    assert driver.SOURCE.count("out null, 24") == 1
    wrong = driver.SOURCE.replace("out null, 24", "out null, 23")
    sim, oe = master(data, wrong)
    prefix = "bad" if rate == RATE else "bad48"
    rows = decode(f"{prefix}-{data:02x}", samples(sim), rate)
    first = check_master(sim, oe, data >> 1)
    # A successful decode of an otherwise valid, different write is mandatory.
    check_decoder(rows, first, 4, data >> 1)
    with pytest.raises(AssertionError, match="wrong write byte:"):
        check_decoder(rows, first, 4, data)
    assert driver.acknowledged(sim.host, SLAVE)


@pytest.mark.parametrize("data", cases())
def test_slave(data):
    sim, start = reverse(data)
    rows = decode(f"s40-{data:02x}", samples(sim), RATE)
    check_reverse(sim, start, data)
    check_decoder(rows, start + 8, 16, data)


@pytest.mark.parametrize("reply", [ACK[:-1] + "1", checked("10001"), checked("10100")])
def test_not_an_ack_from_target(reply):
    sim, oe = master(51, reply=reply)
    check_master(sim, oe, 51, reply)
    assert not driver.acknowledged(sim.host, SLAVE)


def test_spi_setup_and_readback():
    sim, oe = master(51, spi=True)
    first = check_master(sim, oe, 51)
    assert driver.acknowledged(sim.host, SLAVE)
    assert first > 360  # setup alone costs more than the complete exchange


def test_slave_ignores_corrupt_command():
    sim, _ = reverse(51, corrupt=True)
    assert not any(sim.oe)
