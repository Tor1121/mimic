"""Check the resolved data wire from setup through the entire frame and idle."""
import hashlib
from itertools import accumulate, groupby
import os
from pathlib import Path
import subprocess

import pytest

from mimic.asm import assemble
from mimic.sim import Sim
from .driver import RATE, checksum, load_table, receive_bits, start, words

SOURCE = Path(__file__).with_name("pxx1.pio").read_text()


def transmit(payload, wrong):
    source = SOURCE.replace("jmp !x high", "jmp high") if wrong else SOURCE
    programs = assemble(source)
    sim = Sim(spi=True)
    sim.pads_in = 1  # pull-up before output enable
    start(sim.host, programs, payload)
    sim.run(RATE * 9 // 1000)
    received = receive_bits(sim.host)
    samples = bytes(sim.line(0))
    assert len(samples) == len(sim.oe) == sim.model.cycle
    enable = sim.oe.index(1)
    assert not any(sim.oe[:enable]) and all(v == 1 for v in sim.oe[enable:])
    assert enable < samples.index(0)
    print("instructions", [len(p.instructions) for p in programs.values()], "samples", len(samples),
          "hash", hashlib.sha256(samples).hexdigest())
    return samples, received


def decode(samples, path):
    path.mkdir()
    (path / "samples.bin").write_bytes(samples)
    cmd = [Path(os.environ["CAPTURE_DIR"]) / "capture4", os.environ["DECODERS"],
           "pxx1", "pxx1", str(RATE)]
    result = subprocess.run(cmd, input=samples, capture_output=True, timeout=30)
    (path / "annotations.tsv").write_bytes(result.stdout)
    (path / "stderr.txt").write_bytes(result.stderr)
    result.check_returncode()
    print(result.stdout.decode(), repr(result.stderr))
    return result.stdout.decode().splitlines()


def inspect(samples):
    runs = [sum(1 for _ in group) for _, group in groupby(samples)]
    assert samples[0] == samples[-1] == 1
    assert runs[0] >= 320 and runs[-1] > 320
    assert set(runs[2:-1:2]) == {320}
    assert set(runs[1::2]) == {320, 640}
    bits = "".join("1" if width == 640 else "0" for width in runs[1::2])
    assert bits[:8] == bits[-8:] == "01111110"
    falls = list(accumulate(runs[:-1]))[::2]
    assert len(falls) == len(bits)
    return bits, falls


def check_body(bits, model_id, table):
    data = ""
    ones = 0
    for bit in bits[8:-8]:
        if ones == 5:
            assert bit == "0"
            ones = 0
        else:
            data += bit
            ones = ones + 1 if bit == "1" else 0
    assert ones < 5 and len(data) == 144
    body = int(data, 2).to_bytes(18, "big")
    assert body[:3] == bytes([model_id, 0, 0]) and body[15] == 0
    assert body[3:15] == bytes.fromhex("00 04 40") * 4
    crc = int.from_bytes(body[16:], "big")
    assert crc == checksum(body[:16], table)
    assert crc == {55: 0xBCA9, 22: 0x2578, 62: 0xBDDF}[model_id]
    return crc


def annotation(rows, kind):
    matches = []
    for row in rows:
        start, end, code, text = row.split("\t", 3)
        if int(code) == kind:
            matches.append((int(start), int(end), text))
    assert len(matches) == 1, matches
    return matches[0]


def read_model(rows, falls, bits):
    # A single ID immediately after the sync, including any stuffed zero.
    assert rows.count(f"{falls[0]}\t{falls[8]}\t3\tStart Header") == 1
    start, end, label = annotation(rows, 4)
    # Only the low six bits can be set. A run of five before bit 8
    # therefore adds one physical symbol inside the ID annotation.
    width = 8 + bits[8:15].count("11111")
    assert (start, end) == (falls[8], falls[8 + width])
    assert label.startswith("Model ID: ")
    return int(label.removeprefix("Model ID: "))


@pytest.mark.parametrize("i, model_id", enumerate((55, 22, 62)))
def test_frame(i, model_id, tmp_path):
    digest = hashlib.sha256(f"4b:pxx1:{i}".encode()).digest()
    assert 1 + int.from_bytes(digest, "big") % 63 == model_id
    table = load_table(os.environ["PXX1_CRC_HEADER"])
    payload = words(model_id, table)
    original_size = None
    for wrong in (False, True):
        samples, received = transmit(payload, wrong)
        rows = decode(samples, tmp_path / ("bad" if wrong else "good"))
        bits, falls = inspect(samples)
        assert received == bits
        decoded = read_model(rows, falls, bits)
        print("ID", decoded, "wire bits", len(bits), "falls", falls[0], falls[-1])
        if wrong:
            assert decoded != model_id and decoded == 0
            assert len(bits) == original_size and set(bits[8:-8]) == {"0"}
        else:
            original_size = len(bits)
            assert decoded == model_id
            crc = check_body(bits, model_id, table)
            channels = " ".join(["1024"] * 8)
            assert annotation(rows, 11)[2] == f"Channels (1-8): [{channels}]"
            _, crc_end, label = annotation(rows, 19)
            assert label == f"CRC: 0x{crc:04X}"
            # The pinned decoder treats a stuffed zero after the last CRC
            # bit as the first bit of a new header. Locate that diagnostic
            # exactly and independently require the full raw flag above.
            errors = [row for row in rows if "error" in row.lower()]
            if model_id == 62:
                assert bits[-14:] == "11111001111110"
                assert crc_end == falls[-9]
                assert errors == [f"{crc_end}\t{falls[-1]}\t3\tHeader error"]
            else:
                assert crc_end == falls[-8] and not errors
