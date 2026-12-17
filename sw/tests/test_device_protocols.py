"""Controller writes and one target reply from the frozen chip."""
import os
import subprocess
from pathlib import Path

import pytest

import sigrok
from device_pins import (RATE, corrupt_payload, edges, i2c_capture, i2c_packets,
                         octet, spi_capture, spi_packets)
from mimic.drivers import devices as dev

DECODERS = {
    "DS1307": "ds1307",
    "LM75A": "lm75",
    "M24C02": "eeprom24xx:chip=st_m24c02",
    "PCA9571": "pca9571",
    "TCA6408A": "tca6408a",
    "MCP23017": "mcp230xx",
    "MAX7219": "max72xx",
    "ADXL345": "adxl345",
    "CC1101": "cc1101",
    "nRF24L01+": "nrf24l01",
    "nRF905": "nrf905",
    "ENC28J60": "enc28j60",
    "ST25R3916": "st25r39xx_spi",
    "W25Q80DV": "spiflash:chip=winbond_w25q80dv",
    "WS2801": "rgb_led_spi",
}


def capture(device):
    return {
        "DS1307": lambda: i2c_capture(0x68, lambda b: dev.set_ds1307(b, 2026, 12, 17, 5, 19, 42, 53)),
        "LM75A": lambda: i2c_capture(0x48, lambda t: dev.queue_lm75a(t, 47), sensor=True),
        "M24C02": lambda: i2c_capture(0x50, lambda b: dev.write_m24c02(b, 0x9d, b"\x13\x00\xba")),
        "PCA9571": lambda: i2c_capture(0x25, lambda b: dev.set_pca9571(b, 0xa6)),
        "TCA6408A": lambda: i2c_capture(0x20, lambda b: dev.set_tca6408a(b, 0x25, 0xc0)),
        "MCP23017": lambda: i2c_capture(0x20, lambda b: dev.set_mcp23017(b, 0xa503, 0x00f0)),
        "MAX7219": lambda: spi_capture(lambda b: dev.show_max7219(b, [7, 4, 2], 9)),
        "ADXL345": lambda: spi_capture(lambda b: dev.measure_adxl345(b, 16), mode=3),
        "CC1101": lambda: spi_capture(lambda b: dev.sync_cc1101(b, 0xab35, 48)),
        "nRF24L01+": lambda: spi_capture(lambda b: dev.configure_nrf24l01(b, 76, 1000, 5)),
        "nRF905": lambda: spi_capture(lambda b: dev.load_nrf905(b, b"\xe7\x91\x52\x24", b"\x53\xfe\x10")),
        "ENC28J60": lambda: spi_capture(lambda b: dev.buffer_enc28j60(b, 0x127c, b"\x00\xa5\x5a")),
        "ST25R3916": lambda: spi_capture(lambda b: dev.load_st25r3916(b, b"\x93\x20"), mode=1),
        "W25Q80DV": lambda: spi_capture(lambda b: dev.program_w25q80dv(b, 0x789ab, b"\x00\x51\xfe")),
        "WS2801": lambda: spi_capture(lambda b: dev.show_ws2801(b, [(18, 52, 86), (171, 0, 255)]), led=True),
    }[device]()


I2C_ADDRESSES = {"DS1307": 0x68, "LM75A": 0x48, "M24C02": 0x50,
                 "PCA9571": 0x25, "TCA6408A": 0x20, "MCP23017": 0x20}


def packets_from_pins(device, pins):
    if device in I2C_ADDRESSES:
        return i2c_packets(pins, I2C_ADDRESSES[device], read=device == "LM75A")
    if device == "WS2801":
        # No select wire. Rising edges count until the >500 us low latch.
        clk = pins.clock
        ticks = edges(clk)
        assert clk[0] == clk[-1] == 0 and len(ticks) == 96
        latch = RATE // 2000
        assert min(ticks[0], len(clk) - ticks[-1]) > latch
        assert all(y - x < latch for x, y in zip(ticks, ticks[1:]))
        assert all(pins.data[i-1] == pins.data[i] == pins.data[i+1] for i in ticks[::2])
        bits = [pins.data[i] for i in ticks[::2]]
        return [bytes(octet(bits[i:i+8]) for i in range(0, 48, 8))]
    return spi_packets(pins, {"ADXL345": 3, "ST25R3916": 1}.get(device, 0))


def check_device(device, packets):
    """Interpret the observed fields per the data sheets in the plan.
    Neither the driver nor the software peer supplies the expected bytes.
    """
    if device == "DS1307":
        (packet,) = packets
        pointer, *fields = packet
        assert pointer == 0 and len(fields) == 7
        assert not fields[0] & 0x80 and not fields[2] & 0xc0  # CH clear, 24 h
        assert all(x % 16 < 10 and x // 16 < 10 for x in fields)
        assert [10 * (x >> 4) + (x & 15) for x in fields] == [53, 42, 19, 5, 17, 12, 26]
    elif device == "LM75A":
        (reply,) = packets
        assert len(reply) == 2 and reply[1] & 127 == 0
        assert (int.from_bytes(reply, "big", signed=True) >> 7) / 2 == 23.5
    elif device == "M24C02":
        (packet,) = packets
        start, payload = packet[0], packet[1:]
        # Only the low four address bits increment within a page write.
        cells = {(start & 0xf0) | ((start + i) & 15): b for i, b in enumerate(payload)}
        assert len(payload) == 3 and cells == {157: 19, 158: 0, 159: 186}
    elif device == "PCA9571":
        (packet,) = packets
        (port,) = packet  # no register pointer
        assert [i for i in range(8) if port >> i & 1] == [1, 2, 5, 7]
    elif device == "TCA6408A":
        latch, config = packets
        assert list(latch) == [1, 0x25] and config[0] == 3 and len(config) == 2
        assert ~config[1] & 255 == 0x3f  # P0..P5 enabled after loading
    elif device == "MCP23017":
        latch, direction = packets
        # Sequential addressing with BANK clear, A then B.
        assert len(latch) == len(direction) == 3
        assert latch[0] == 0x14 and direction[0] == 0
        assert int.from_bytes(latch[1:], "little") == 0xa503
        assert int.from_bytes(direction[1:], "little") == 0xf0
    elif device == "MAX7219":
        writes = packets
        assert all(len(p) == 2 for p in writes)  # LOAD after each 16 bits
        decode, intensity, scan, *digits, run = writes
        assert list(decode) == [9, 7] and list(intensity) == [10, 9]
        assert scan[0] == 11 and scan[1] + 1 == len(digits) == 3
        assert [reg for reg, val in digits] == [1, 2, 3]
        assert [val for reg, val in reversed(digits)] == [2, 4, 7]
        assert list(run) == [12, 1]
    elif device == "ADXL345":
        fmt, power = packets
        assert len(fmt) == 2 and fmt[0] == 0x31  # write, single byte
        assert fmt[1] >> 2 == 2 and 2 << (fmt[1] & 3) == 16  # FULL_RES, range
        assert list(power) == [0x2d, 1 << 3]  # MEASURE
    elif device == "CC1101":
        (packet,) = packets
        assert packet[0] >> 6 == 1 and packet[0] & 63 == 4  # burst write at SYNC1
        assert len(packet) == 4 and int.from_bytes(packet[1:3], "big") == 0xab35
        assert packet[3] == 48  # PKTLEN follows SYNC0
    elif device == "nRF24L01+":
        channel, retry = packets
        assert all(len(p) == 2 and p[0] >> 5 == 1 for p in (channel, retry))
        assert channel[0] & 31 == 5 and 2400 + channel[1] == 2476
        assert retry[0] & 31 == 4 and (1 + (retry[1] >> 4)) * 250 == 1000
        assert retry[1] & 15 == 5
    elif device == "nRF905":
        width, address, payload = packets
        assert list(width) == [4, len(payload) - 1]  # TX_PW
        assert address[0] == 0x22 and address[1:].hex() == "e7915224"
        assert payload[0] == 0x20 and payload[1:].hex() == "53fe10"
    elif device == "ENC28J60":
        bank, low, high, write = packets
        assert list(bank) == [0xbf, 3]  # BFC ECON1.BSEL1:0
        assert (low[0], high[0]) == (0x42, 0x43)
        assert len(low) == len(high) == 2 and high[1] * 256 + low[1] == 0x127c
        assert write[0] == 0x7a and write[1:].hex() == "00a55a"
    elif device == "ST25R3916":
        (load,) = packets
        assert load[0] == 0x80  # FIFO load, no register address
        assert list(load[1:]) == [0x93, 0x20]
    elif device == "W25Q80DV":
        enable, program = packets
        assert list(enable) == [6] and program[0] == 2
        address = int.from_bytes(program[1:4], "big")
        assert address == 0x789ab and program[4:].hex() == "0051fe"
        assert address % 256 + len(program[4:]) <= 256
    elif device == "WS2801":
        (data,) = packets
        assert [int.from_bytes(data[i:i+3], "big") for i in (0, 3)] == [0x123456, 0xab00ff]
    else:
        raise AssertionError(device)


@pytest.mark.parametrize("device", DECODERS)
def test_device_pins(device):
    pins = capture(device)
    packets = packets_from_pins(device, pins)
    check_device(device, packets)
    # Change a meaningful field. On ADXL345 clear MEASURE, on LM75A
    # flip the half-degree bit. Keep the bus timing, framing and ACKs.
    bit = 7 if device in I2C_ADDRESSES else (3 if device == "ADXL345" else 0)
    damaged = packets_from_pins(device, corrupt_payload(pins, bit))
    expected = list(packets)
    expected[-1] = packets[-1][:-1] + bytes([packets[-1][-1] ^ (1 << bit)])
    assert damaged == expected
    with pytest.raises(AssertionError):
        check_device(device, damaged)


# Only annotations of the named upper decoder count. In particular a
# successful SPI/I2C decode or a status byte from MISO is insufficient.
EXPECTED = {
    "DS1307": ["24-hour mode", "Written date/time: Thursday, 17.12.2026 19:42:53"],
    "LM75A": ["Temperature: 23.5 °C"],
    "M24C02": ["Page write (addr=9D, 3 bytes): 13 00 BA"],
    "PCA9571": ["Outputs set: A6"],
    "TCA6408A": ["Output port", "Outputs set: 25", "Configuration register", "Configuration: C0"],
    "MCP23017": ["Write OLATA: 03", "Write OLATB: A5", "Write IODIRA: F0", "Write IODIRB: 00"],
    "MAX7219": ["Decode: 0b00000111", "Intensity: 9", "Scan limit: 3",
                "Digit 1: 07", "Digit 2: 04", "Digit 3: 02", "Shutdown: off"],
    "ADXL345": ["WRITE REG", "DATA_FORMAT", "Full resolution", "+/-16 g",
                "WRITE REG", "POWER_CTL", "Measurement mode"],
    "CC1101": ["Burst write: SYNC1 (04) = AB 35 30"],
    "nRF24L01+": ['Cmd W_REGISTER: RF_CH = "4C"', 'Cmd W_REGISTER: SETUP_RETR = "35"'],
    "nRF905": ["CFG_REG[0x4] -> TX_PW (TX payload width) = 3",
               "Write TX addr: E7 91 52 24", "Write TX payload.: 53 FE 10"],
    # The first command clears both bank bits in the common ECON1.
    # Sigrok only knows the bank after processing this command.
    "ENC28J60": ["Bit Field Clear", "Reg Bank ? Addr 0x1F", "Data 0b00000011",
                 "Write Control Register", "Reg EWRPTL", "Data 0x7C",
                 "Write Control Register", "Reg EWRPTH", "Data 0x12",
                 "Write Buffer Memory: Length 3", "Data 0x00", "Data 0xA5", "Data 0x5A"],
    "ST25R3916": ["FIFOW: 93 20"],
    "W25Q80DV": ["Command: Write enable (WREN)", "Command: Page program (PP)",
                 "Page program (addr 0x0789ab, 3 bytes): 00 51 fe"],
    "WS2801": ["#123456", "#ab00ff"],
}


@pytest.fixture(scope="module")
def pinned():
    directory = os.environ.get("MIMIC_DECODERS")
    if not directory:
        pytest.skip("set MIMIC_DECODERS to the pinned decoders directory (docs/protocols.md)")
    path = Path(directory).resolve()
    git = ["git", "-C", str(path)]
    revision = subprocess.check_output(git + ["rev-parse", "HEAD"], text=True).strip()
    assert revision == "71f451443029322d57376214c330b518efd84f88"
    assert path.name == "decoders"
    subprocess.run(git + ["diff", "--exit-code", "HEAD", "--", "."], check=True)
    return str(path)


@pytest.mark.parametrize("device", DECODERS)
def test_device_sigrok(device, pinned, monkeypatch):
    monkeypatch.setenv("SIGROKDECODE_DIR", pinned)
    pins = capture(device)
    check_device(device, packets_from_pins(device, pins))
    signals = [pins.clock, pins.data]
    stack = pins.stack()
    if device == "WS2801":
        stack = "spi:clk=0:mosi=1"  # the string has no CS or MISO
    elif pins.select is not None:
        signals.extend([pins.select, pins.miso])
    decoder = DECODERS[device]
    lines = sigrok.decode(sigrok.pack(*signals), RATE, stack + "," + decoder,
                          annotations=decoder.split(":")[0], channels=len(signals))
    # Keep the ordered device fields, ignoring incidental bit annotations.
    expected = EXPECTED[device]
    assert [s.strip() for s in lines if s.strip() in expected] == expected, lines
    warnings = [s for s in lines if s.startswith("Warning")]
    assert warnings == (["Warning: Register bank not known yet."] if device == "ENC28J60" else [])
