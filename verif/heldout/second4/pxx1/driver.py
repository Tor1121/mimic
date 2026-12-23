"""One normal eight-channel pxx1 pulse frame."""
import hashlib
from pathlib import Path
import re

from mimic import regs
from mimic.host import SMConfig

RATE = 40_000_000
HEADER_HASH = "4c2d71be4cc63a0fd9560270c896afa166eb188289b49dce9dd0cfe62917829a"


def load_table(path):
    data = Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != HEADER_HASH:
        raise ValueError("wrong CRC header")
    definition = data.split(b"crc16tab_1189[256] = {", 1)[1].split(b"}", 1)[0]
    table = [int(entry, 16) for entry in re.findall(rb"0x[0-9a-fA-F]+", definition)]
    if len(table) != 256:
        raise ValueError("incomplete CRC table")
    return table


def checksum(data, table):
    value = 0
    for byte in data:
        value = ((value & 255) << 8) ^ table[(value >> 8) ^ byte]
    return value


def words(model_id, table):
    if not 1 <= model_id <= 63:
        raise ValueError("invalid model ID")
    pair = (1024 | (1024 << 12)).to_bytes(3, "little")
    body = bytes([model_id, 0, 0]) + pair * 4 + bytes([0])
    body += checksum(body, table).to_bytes(2, "big")
    # A stuffed zero resets the run, including across byte boundaries.
    bits = "".join(f"{byte:08b}" for byte in body).replace("11111", "111110")
    stream = f"{len(bits) - 1:08b}" + bits
    return [int(stream[i:i+32].ljust(32, "0"), 2) for i in range(0, len(stream), 32)]


def start(host, programs, payload):
    program = programs["pxx1"]
    cfg = SMConfig.for_program(program).set_set_pins(0, 1)
    cfg.set_clkdiv(RATE // 1_000_000).set_out_shift(False, True, 32)
    cfg.set_fifo_join("tx")
    host.load_program(program, 0)
    host.sm_init(0, cfg)
    for word in payload:
        host.put(0, word)

    rx = programs["pxx1_rx"]
    host.bus.write(regs.SYSCFG, 1)
    cfg = SMConfig.for_program(rx).set_in_pins(0).set_clkdiv(RATE // 1_000_000)
    cfg.set_in_shift(False, True, 32).set_fifo_join("rx")
    cfg.set_watchdog(rx.public["timeout"], 6)
    host.load_program(rx, 1)
    host.sm_init(1, cfg)
    host.enable_in_sync(3)


def receive_bits(host):
    data = [host.get(1) for _ in range(host.rx_level(1))]
    count = data.pop()
    partial = data.pop()
    if len(data) != count // 32:
        raise ValueError("missing samples")
    levels = "".join(f"{word:032b}" for word in data)
    if count % 32:
        levels += format(partial, f"0{count % 32}b")
    # The wire is still low at the sample point only for a one.
    return "".join("1" if level == "0" else "0" for level in levels)
