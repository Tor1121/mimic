"""Protocol checks for device replies to an outside controller."""
from dataclasses import replace

import pytest

import sigrok
from device_pins import RATE, corrupt_payload
from target_pins import I2C, SPI, i2c_exchange, i2c_target, spi_exchange, spi_target
from test_device_protocols import DECODERS, pinned  # noqa: F401

TARGETS = {name: DECODERS.get(name) for name in (*I2C, *SPI)}
TARGETS.update({"PCF8563": "rtc8564", "EDID": "edid", "MRF24J40": "mrf24j40", "AVR ISP": "avr_isp"})


def check_i2c(device, select, written, reply):
    address, pointer = select
    if device == "EDID":
        # VESA E-EDID A2 sections 3.3 to 3.12, base block only.
        assert (address, pointer) == (0xa0, 0) and len(reply) == 128
        assert reply[:8] == bytes([0] + [255]*6 + [0])
        assert int.from_bytes(reply[10:12], "little") == 0x1234
        assert reply[18:20] == bytes([1, 4]) and reply[35] & 32
        timing = reply[54:72]
        assert int.from_bytes(timing[:2], "little") * 10000 == 162000000
        assert [timing[j] + (timing[j+2] >> 4) * 256 for j in (2, 5)] == [1600, 1200]
        assert reply[75:78] == b"\xfc\x00M" and reply[77:86] == b"MIMIC LCD"
        assert reply[126] == 0 and sum(reply) % 256 == 0
        return
    if device == "M24C02":
        # A page write increments the low nibble only. The sequential
        # random read increments the full byte address.
        assert address == 0xa0 and pointer == 0xad
        cells = {(pointer & 0xf0) | ((pointer+i) & 15): v for i, v in enumerate(written)}
        assert cells == {173: 101, 174: 0, 175: 195}
        assert reply == bytes(cells[pointer+i] for i in range(3))
    elif device in ("DS1307", "PCF8563"):
        assert not reply[0] & 128 and not reply[2] & 192  # CH or VL clear, 24 h
        assert all(x >> 4 < 10 and x & 15 < 10 for x in reply)
        fields = [10 * (x >> 4) + (x & 15) for x in reply]
        if device == "DS1307":
            assert (address, pointer) == (0xd0, 0)  # weekday first, Sunday=1
            assert fields == [37, 58, 21, 5, 17, 12, 26]
        else:
            assert (address, pointer) == (0xa2, 2)  # day first, Sunday=0
            assert not reply[5] & 128  # century flag
            assert fields == [37, 58, 21, 17, 4, 12, 26]
    elif device == "TCA6408A":
        assert (address, pointer) == (0x40, 1)  # output latch
        value, = reply
        assert [i for i in range(8) if value >> i & 1] == [0, 3, 4, 6]
    elif device == "MCP23017":
        assert (address, pointer) == (0x40, 0x14)  # BANK=0, OLATA then OLATB
        assert len(reply) == 2 and int.from_bytes(reply, "little") == 0xa635
    else:
        raise AssertionError(device)
    assert reply == written


def check_spi(device, sent, received):
    if device == "AVR ISP":
        enable, low, high, commit, read_l, read_h = sent
        assert enable == b"\xac\x53\x00\x00" and received[0][2] == 0x53
        assert low[:2] == b"\x40\x00" and high[:2] == b"\x48\x00"
        assert commit == b"\x4c\x00\x00\x00"  # page zero
        assert read_l[:2] == b"\x20\x00" and read_h[:2] == b"\x28\x00"
        assert low[2] == high[2] == read_l[2] == read_h[2] == 18
        assert (received[4][3], received[5][3]) == (low[3], high[3]) == (109, 163)
        return
    if device == "W25Q80DV":
        enable, program, read = sent
        assert enable == b"\x06" and program[0] == 2 and read[0] == 3
        assert program[1:4] == read[1:4] and int.from_bytes(read[1:4], "big") == 173
        assert len(program) == len(read) == 7 and read[3] + len(read) - 4 <= 256
        assert received[-1][4:] == program[4:] == bytes([99, 0, 197])
        return
    assert all(len(frame) == 2 for frame in sent)
    if device == "MRF24J40":
        # Short address is bits 6..1. Bit zero selects write.
        assert [p[0] >> 1 for p in sent] == [1, 2, 1, 2]
        assert [p[0] & 1 for p in sent] == [1, 1, 0, 0]
        lo, hi = received[2][1], received[3][1]
        assert (lo, hi) == (sent[0][1], sent[1][1]) and (hi << 8 | lo) == 0x926b
        return
    if device == "ENC28J60":
        assert sent[0] == b"\x5f\x00"  # WCR ECON1 selects bank 0
        sent = sent[1:]
    (write, data), (read, _) = sent
    value = received[-1][1]
    if device == "ADXL345":
        assert write == 0x31 and read == write | 128  # MB=0, DATA_FORMAT
        assert value >> 2 == 2 and 2 << (value & 3) == 16
    elif device == "CC1101":
        assert write == 6 and read == write | 128 and value == 43  # PKTLEN
        assert all(p[0] >> 4 == 0 for p in received)  # ready, idle
    elif device == "nRF24L01+":
        assert read == 5 and write == read | 32 and 2400 + value == 2471
        assert all(p[0] == 0x0e for p in received)
    elif device == "nRF905":
        assert write == 4 and read == write | 16 and value == 17  # TX_PW
    elif device == "ENC28J60":
        assert read == 2 and write == read | 64 and value == 123  # EWRPTL
    elif device == "ST25R3916":
        assert write == 15 and read == write | 64 and value == 101  # mask receive timer
    else:
        raise AssertionError(device)
    assert value == data


def capture(device):
    if device in I2C:
        pins = i2c_target(device)
        check_i2c(device, *i2c_exchange(device, pins))
    else:
        pins = spi_target(device)
        check_spi(device, *spi_exchange(device, pins))
    return pins


def damage(pins):
    if pins.select is None:
        return corrupt_payload(pins, 0)
    changed = corrupt_payload(replace(pins, data=pins.miso), 0)
    return replace(pins, miso=changed.data)


@pytest.mark.parametrize("device", TARGETS)
def test_target_pins(device):
    pins = capture(device)
    exchange, check = (i2c_exchange, check_i2c) if device in I2C else (spi_exchange, check_spi)
    good = exchange(device, pins)
    bad = exchange(device, damage(pins))
    assert good[:-1] == bad[:-1]  # controller commands unchanged
    a, b = good[-1], bad[-1]
    if device in SPI:
        assert a[:-1] == b[:-1]
        a, b = a[-1], b[-1]
    assert b == a[:-1] + bytes([a[-1] ^ 1])
    with pytest.raises(AssertionError):
        check(device, *bad)


# Some decoders print identical text on writes and reads. Require both
# occurrences, then prove the final one depends on the chip's output.
READINGS = {
    "M24C02": ["Sequential random read (addr=AD, 3 bytes): 65 00 C3"],
    "DS1307": ["Read date/time: Thursday, 17.12.2026 21:58:37"],
    "PCF8563": ["Read register 02: 37", "Read date/time: 17.12.26 21:58:37"],
    "TCA6408A": ["Outputs set: 59"] * 2,
    "MCP23017": ["Read OLATA: 35", "Read OLATB: A6"],
    "EDID": ["Product 0x1234", "Version 1", "Revision 4", "Pixel clock: 162.00 MHz",
             "Horizontal active: 1600, blanking: 560", "Vertical active: 1200, blanking: 50",
             "MIMIC LCD", "Checksum: 124 (OK)"],
    "ADXL345": ["DATA_FORMAT", "+/-16 g", "READ REG", "DATA_FORMAT", "+/-16 g"],
    "CC1101": ["Read: PKTLEN (06) = 2B"],
    "nRF24L01+": ['Cmd R_REGISTER "RF_CH"', 'Reg RF_CH = "47"'],
    "nRF905": ["CFG_REG[0x4] -> TX_PW (TX payload width) = 17", "CMD: R_CONFIG (RC)",
               "CFG_REG[0x4] -> TX_PW (TX payload width) = 17"],
    "ENC28J60": ["Reg EWRPTL", "Data 0x7B", "Read Control Register", "Reg EWRPTL", "Data 0x7B"],
    "ST25R3916": ["Read: MSKRXTIM (0F) = 65"],
    "MRF24J40": ["PANIDL: 0x6b", "PANIDH: 0x92"] * 2,
    "W25Q80DV": ["Read data (addr 0x0000ad, 3 bytes): 63 00 c5"],
    "AVR ISP": ["Programming enable", "Write program memory page: 0x00",
                "Read program memory Low: [0x012]: 0x6d", "Read program memory High: [0x012]: 0xa3"],
}


@pytest.mark.parametrize("device", TARGETS)
def test_target_sigrok(device, pinned, monkeypatch):
    monkeypatch.setenv("SIGROKDECODE_DIR", pinned)
    decoder = TARGETS[device]
    pins = capture(device)
    expected = READINGS[device]
    for trace, required in ((pins, expected), (damage(pins), expected[:-1])):
        signals = [trace.clock, trace.data]
        if device in SPI:
            signals.extend([trace.select, trace.miso])
        lines = sigrok.decode(sigrok.pack(*signals), RATE, trace.stack() + "," + decoder,
                              annotations=decoder.split(":")[0], channels=len(signals))
        assert [s.strip() for s in lines if s.strip() in expected] == required, lines
        warnings = [s for s in lines if s.startswith("Warning")]
        assert warnings == (["Warning: Register bank not known yet."] if device == "ENC28J60" else [])


def test_flash_program_consumes_write_enable(monkeypatch):
    # Two enabled programs leave a hole. An intervening program without
    # a fresh WREN must leave that location erased. Read all three in one
    # transfer so an echo of the most recent write cannot pass.
    monkeypatch.setitem(SPI, "W25Q80DV", [
        "06", "02 00 00 38 95", "02 00 00 39 00",
        "06", "02 00 00 3a 52", "03 00 00 38 00 00 00",
    ])
    pins = spi_target("W25Q80DV")
    sent, received = spi_exchange("W25Q80DV", pins)
    assert [frame[0] for frame in sent] == [6, 2, 2, 6, 2, 3]
    assert [int.from_bytes(sent[i][1:4], "big") for i in (1, 2, 4, 5)] == [56, 57, 58, 56]
    assert received[-1][4:] == bytes([sent[1][-1], 255, sent[4][-1]]) == b"\x95\xff\x52"
