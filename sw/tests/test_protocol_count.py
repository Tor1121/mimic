"""The number of protocol families on the front pages is counted, not typed.

docs/protocols.md has three tables of protocols. This file says which rows
belong to which family (two rows for the two roles of one protocol are one
family; a sensor and its sister are one), counts them, and holds the counts
in the page's own summary, in docs/in-depth.md and in docs/status-in-detail.md to that.

A row whose name is not listed here fails the count: somebody has added a
protocol to the page and has to say what family it is, and then the three
numbers that people read have to follow."""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
PAGE = (ROOT / "docs" / "protocols.md").read_text()

NOT_A_PROTOCOL = None

OURS = {                                                # "Written for this project"
    "UART": "UART", "SPI, mode 0": "SPI", "I2C": "I2C", "MIDI": "MIDI",
    "Modbus RTU": "Modbus", "Modbus RTU (industrial controllers)": "Modbus",
    "Infrared remote control (RC5, Philips)": "RC5",
    "HDLC on a clocked line (router serial ports, SDLC)": "HDLC",
    "LIN": "LIN", "LIN (car body bus)": "LIN",
    "DALI": "DALI", "DALI (building lighting)": "DALI",
    "MDIO (IEEE 802.3 Clause 22)": "MDIO",
    "AM2302 (DHT22)": "DHT sensors", "DHT11 (humidity and temperature)": "DHT sensors",
    "EM4100": "EM4100", "Wiegand (card readers)": "Wiegand", "JTAG": "JTAG", "PS/2": "PS/2",
    "1-Wire": "1-Wire", "HX711 (load cell converter)": "HX711",
    "ST7920 (four-bit parallel LCD)": "ST7920",
    "DMX512": "DMX512", "DMX512 (stage lighting)": "DMX512",
    "USB, low speed": "USB, low speed", "10 Mbit Ethernet": "Ethernet",
    "USB, our device at full speed": "USB, low speed",  # the same programs, so not counted again
    "CAN, 11-bit identifiers": "CAN", "Classical CAN, 11 and 29 bits together": "CAN",
    "Classical CAN, error signalling": "CAN",
    "DMX512 to WS2812 bridge": NOT_A_PROTOCOL,          # two protocols joined, both counted in their own rows
    "A checksum on any stream": NOT_A_PROTOCOL,
    "Words from one machine to the next": NOT_A_PROTOCOL,
    "Not a protocol: a logic analyser": NOT_A_PROTOCOL,
}
RASPBERRY_PI = {                                        # "Raspberry Pi's own examples, unchanged"
    "UART": "UART", "SPI, all four modes, with and without chip select": "SPI", "I2C": "I2C",
    "1-Wire": "1-Wire", "WS2812 LED strips": "WS2812", "APA102 LED strips": "APA102",
    "Infrared remote control (NEC)": "NEC", "Manchester": "Manchester",
    "Differential Manchester": "Differential Manchester", "Quadrature encoders": "Quadrature",
    "HUB75 LED panels": "HUB75", "ST7789 display": "ST7789", "PWM": "PWM",
    "Square waves, a pin clocked in, addition, hello, blink": NOT_A_PROTOCOL,
}
OTHERS = {                                              # "Programs by other people"
    "Serial Wire Debug (SWD)": "SWD", "USB, full speed": "USB, full speed", "I2S audio": "I2S",
    "S/PDIF audio": "S/PDIF", "PWM audio": "PWM audio", "SD card, bus mode": "SD card",
    "VGA video timing and scanlines": "VGA",
}
WORDS = {"One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5, "Six": 6, "Seven": 7}


def rows(heading, until):
    part = PAGE.partition("\n## " + heading)[2].partition("\n## " + until)[0]
    table = [[c.strip() for c in line.split("|")[1:-1]]
             for line in part.splitlines() if line.startswith("|") and not line.startswith("| ---")]
    return table[0], table[1:]


def families(table, names):
    out = set()
    for row in table:
        assert row[0] in names, "a row of docs/protocols.md that nobody has counted: " + row[0]
        if names[row[0]] is not NOT_A_PROTOCOL:
            out.add(names[row[0]])
    return out


def counted():
    _, ours = rows("Written for this project", "Raspberry Pi's own examples")
    _, rpi = rows("Raspberry Pi's own examples", "Programs by other people")
    head, others = rows("Programs by other people", "Read by a decoder")
    model = head.index("Model")
    assert head[0] == "Protocol" and head[-1] == "Emulator"
    ours = families(ours, OURS)
    rpi = families(rpi, RASPBERRY_PI)
    tested = families([r for r in others if r[model]], OTHERS)             # a test that knows the protocol
    emulator_only = families([r for r in others if not r[model]], OTHERS)  # compared with the emulator, no more
    assert all(r[-1].startswith("yes") for r in others)
    return ours, (rpi | tested) - ours, emulator_only


def test_the_page_s_summary_is_the_count_of_its_tables():
    ours, theirs, emulator_only = counted()
    summary = " ".join(PAGE.partition("> **In short.**")[2].partition("\n\n")[0].replace(">", " ").split())
    total, own = re.search(r"^(\d+) protocol families have a test that checks the protocol itself: "
                           r"(\d+) of them with programs written for this project", summary).groups()
    assert (len(ours | theirs), len(ours)) == (int(total), int(own))
    more = re.search(r"(\w+) more families run as other people's programs", summary).group(1)
    assert WORDS[more] == len(emulator_only)
    assert not emulator_only & (ours | theirs)


def test_the_front_pages_give_the_same_number():
    ours, theirs, _ = counted()
    n = len(ours | theirs)
    phrase = r"(\d+) protocol families tested against the protocol itself"
    readme = re.findall(phrase, (ROOT / "docs/in-depth.md").read_text())
    status = re.findall(phrase, (ROOT / "docs/status-in-detail.md").read_text())
    assert readme == [str(n)] * 2 and status == [str(n)]
    guide = (ROOT / "docs/check-it-yourself.md").read_text()
    assert re.findall(r"(\d+) \[protocol families\]\(protocols.md\)", guide) == [str(n)]


def test_every_name_listed_here_is_still_on_the_page():
    """The other direction: a row that has left the page leaves this file."""
    for heading, until, names in (("Written for this project", "Raspberry Pi's own examples", OURS),
                                  ("Raspberry Pi's own examples", "Programs by other people", RASPBERRY_PI),
                                  ("Programs by other people", "Read by a decoder", OTHERS)):
        assert {r[0] for r in rows(heading, until)[1]} == set(names)
