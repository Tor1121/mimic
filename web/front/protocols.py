#!/usr/bin/env python3
"""The one list of everything the chip has spoken in simulation.

    python3 web/front/protocols.py    writes docs/everything.md and web/front/protocols.json

The names come from the tables of docs/protocols.md and from the pages of the
blind rounds. This file only adds a few words about each. A protocol that
stands in two tables is counted once, and one that works only in part is not
counted. sw/tests/test_everything.py holds all of it to those pages.
"""
import importlib.util
import json
from pathlib import Path
import re
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "sw/tests"), str(ROOT / "sw")]

import test_protocol_count as wires  # noqa: E402
import test_reserve_counts as parts  # noqa: E402

# Wire families. The words after the bar say how far it got beyond the simulation.
WIRES = {
    "1-Wire": "One wire for data and power, for sensors and keys. As the controller and as a device.",
    "64 kbit/s codirectional": "A telephone network link with three voltage levels.",
    "ADB": "The keyboard and mouse bus of older Apple computers, both ends.",
    "APA102": "LED strips with a clock wire.",
    "Asynchronous parallel FIFO": "Fills a four-bit queue chip and waits when it is full.",
    "BiSS C": "Position encoders in motors. The chip is the encoder.",
    "CAN": "The bus in cars: both kinds of identifier, arbitration and error signals.",
    "CC25xx debug": "The debug port of a Texas Instruments radio chip.",
    "DALI": "Building lighting, as the controller and as a lamp.",
    "DHT sensors": "Humidity sensors DHT11 and DHT22, on both ends of the wire.",
    "DMX512": "Stage lights, sending and receiving.",
    "DShot": "Tells the motors of a drone how fast to turn.",
    "Differential Manchester": "A line code in which every bit has an edge.",
    "EM4100": "An identity card, 125 kHz.",
    "EasyScale": "Sets the brightness of an LED driver over one wire.",
    "EasySet": "Sets the currents of an LED driver over one wire.",
    "Ethernet": "10 Mbit/s, sending and receiving, checksum made by the chip.",
    "GamePad Cobra": "A game controller that changes one of two wires for each bit.",
    "Genesis pad": "A Sega game controller.",
    "Gravis GrIP": "A PC game controller.",
    "HD44780": "The common text display with two lines.",
    "HDB3": "A telephone network code at 2,048 kbit/s.",
    "HDLC": "Frames on the serial ports of routers.",
    "HDQ": "Sets a register of a battery gauge over one wire.",
    "HUB75": "Large LED panels.",
    "HX711": "A scale's load cell converter.",
    "I2C": "The two-wire bus of most sensors, as controller and as target.",
    "I2S": "Digital audio between chips.",
    "I3C SDR": "The successor of I2C, as the controller.",
    "IEEE 1284 compatibility": "The parallel port of old printers.",
    "ISO 7816 T=0": "Chip cards, as the card and as the terminal.",
    "InterAct digital": "A game controller with three data wires.",
    "JTAG": "The test port of chips, on both ends.",
    "LIN": "The small bus in cars, as master and as node.",
    "MDIO": "Settings of network chips.",
    "MIDI": "Music keyboards and synthesizers.",
    "Manchester": "The line code of Ethernet and many radios.",
    "Modbus": "Industrial controllers, on both ends, checksum on the chip.",
    "Multiplexed parallel ADC": "Reads a parallel analogue converter with eight inputs.",
    "N64 Joybus": "The Nintendo 64 controller, both ends.",
    "NEC": "The most common infrared remote control.",
    "NMRA DCC": "Digital model railways.",
    "PDM microphone": "The tiny microphones of phones.",
    "PS/2": "Older keyboards and mice, on both ends.",
    "PWM": "Brightness and speed by pulse width.",
    "Parallel load shift chain": "Reads many switches through shift registers.",
    "Quadrature": "Turning knobs and motor encoders.",
    "RC5": "Philips remote controls, sending and receiving.",
    "S.BUS": "The link in a model aircraft's receiver.",
    "S/PDIF": "Digital audio between hi-fi devices.",
    "SENT": "Sensors in cars.",
    "SPI": "The most common fast bus, as controller and as target.",
    "ST7789": "Small colour displays.",
    "ST7920": "A graphics display with four data wires.",
    "SWD": "The debug port of ARM processors.",
    "Servo PPM sum": "Eight servo positions on one wire.",
    "TI-8x link": "The link cable of Texas Instruments calculators.",
    "TLC5940": "A driver for 16 LEDs.",
    "UART": "The serial port.",
    "USB, full speed": "12 Mbit/s, the speed of most USB devices.",
    "USB, low speed": "1.5 Mbit/s, for keyboards and mice.",
    "Ultrasonic trigger and echo": "Measures distance with an HC-SR04.",
    "WS2812": "LED strips with one wire.",
    "Wiegand": "Door card readers, on both ends.",
}
BOARD = {                       # flow/fpga/de10_standard/README.md, "On the board"
    "UART": "On an FPGA board it met a real Pico.",
    "I2C": "On an FPGA board it met a real Pico.",
    "SPI": "It ran on an FPGA board, against the chip's own other end.",
    "DMX512": "It ran on an FPGA board, against the chip's own other end.",
    "DALI": "It ran on an FPGA board, against the chip's own other end.",
    "USB, low speed": "On an FPGA board a Windows laptop used it.",
    "USB, full speed": "On an FPGA board it was a keyboard for a Windows laptop.",
    "Ethernet": "On an FPGA board it answered a Windows laptop over a cable.",
}
SIGROK = ("UART SPI I2C WS2812 APA102 1-Wire NEC PWM JTAG SWD DMX512 CAN I2S S/PDIF MIDI Modbus LIN DALI MDIO "
          "EM4100 Wiegand RC5").split() + ["USB, low speed", "DHT sensors"]
PARTS = {
    "AD5626": "12-bit digital-to-analogue converter.", "ADE7758": "Energy meter chip.", "ADF4351": "Radio synthesizer.",
    "ADNS-5020": "The sensor of an optical mouse.", "ADXL345": "Acceleration sensor.", "ATSHA204A": "Authentication chip.",
    "AVR ISP": "Programs AVR microcontrollers.", "Amulet ASCII": "Touch display.", "CC1101": "Radio below 1 GHz.",
    "CFP": "Optical module for 100 Gbit/s networks.", "DS1307": "Clock and calendar.", "DS2408": "Eight switches on one wire.",
    "DS2433": "Memory on one wire.", "DS28EA00": "Temperature sensor on one wire.", "EDID": "How a monitor says what it can show.",
    "EJTAG": "Debugging of MIPS processors.", "ENC28J60": "Ethernet controller.", "LM75A": "Temperature sensor.",
    "LTC2607": "Two digital-to-analogue converters.", "M24C02": "Small memory.", "MAX7219": "Display driver for eight digits.",
    "MCP23017": "Sixteen more pins.", "MRF24J40": "Radio for ZigBee networks.", "MXC6225XU": "Tilt sensor.",
    "NES pad": "The controller of the Nintendo Entertainment System.", "Nunchuk": "The Wii's second controller.",
    "PAN1321": "Bluetooth module.", "PCA9571": "Eight more outputs.", "PCF8563": "Clock and calendar.",
    "RFM12": "Radio module.", "ST25R3916": "Reader for contactless cards.", "STM32 JTAG-DP": "Debugging of STM32 processors.",
    "TCA6408A": "Eight more pins.", "W25Q80DV": "Flash memory.", "WS2801": "LED strips with a clock wire.",
    "X2444": "Memory that keeps its content without power.", "XFP": "Optical module for 10 Gbit/s networks.",
    "nRF24L01+": "2.4 GHz radio.", "nRF905": "Radio below 1 GHz.",
}
# The first blind rounds, by the names of docs/img/make_blind.py.
EARLIER = {
    "tdm_audio": "Up to eight channels of audio on one wire.", "mcs48": "The program memory bus of an Intel 8048.",
    "sda2506": "Memory in old television sets.", "t55xx": "A 125 kHz tag, from the reader's side.",
    "maple_bus": "The controllers of the Sega Dreamcast.", "ieee488": "The bus of laboratory instruments.",
    "flexray": "The fast bus of some cars, sending frames.", "dcf77": "The German time signal.",
    "avr_pdi": "Programs newer AVR microcontrollers.", "ac97": "The audio link inside PCs, both ends.",
    "caliper": "The data output of cheap digital calipers.", "cec": "Remote control between television and player, on the HDMI cable.",
    "dsi": "Dims lamps, an ancestor of DALI.", "em4305": "Writes a 125 kHz tag.",
    "ir_rc6": "Philips remote controls, second generation.", "ir_sirc": "Sony remote controls.",
    "microwire": "A three-wire bus, older than SPI.", "miller": "A line code from 1963.",
    "morse": "Morse code from a list of words.", "pjdl": "A network on one wire, both ends.",
    "qi": "What a phone tells its wireless charger.", "rc_encode": "Remote controls of garage doors and sockets.",
    "sae_j1850_vpw": "A bus of older American cars.", "sdq": "Texas Instruments' battery memories, both ends.",
    "seven_segment": "Shows the ten digits.", "sle44xx": "Older chip cards, from the reader's side.",
    "stepper_motor": "Step, direction and step size for a motor driver.", "swim": "The debug wire of STM8 microcontrollers.",
    "tlc5620": "Four digital-to-analogue converters.", "usb_power_delivery": "How USB-C devices agree on power.",
    "Epson": "Epson's remote controls.", "Xiaomi": "Xiaomi's remote controls.", "XMP": "Remote controls of some cable boxes.",
    "Humax 4Phase": "Humax's remote controls.", "iec": "The disk drives of the Commodore 64.",
    "mipi_rffe": "Controls the radio parts of a phone.", "fsi": "Service bus of IBM POWER processors.",
    "pxx1": "The link of FrSky model aircraft radios.",
}
# A later try that did less than the blind round had asked for.
LESS = {
    "caliper": "The chip sends the distances in the form that sigrok, a public decoder, reads. The other form, which the blind round had asked for, is not read right.",
    "seven_segment": "sigrok, a public decoder, reads all ten digits when the 9 has its bottom bar. The blind round had asked for a 9 without it, and that one is read as q.",
}
SAME = {"am230x": "DHT sensors", "em4100": "EM4100"}     # also in the wire table, counted there
FIFTH = {
    "acurite_th": ("Acurite", "Temperature and humidity."), "alectov1": ("Alecto V1", "Weather station."),
    "ambient_weather": ("Ambient Weather", "Temperature and humidity."), "bresser_3ch": ("Bresser", "Temperature and humidity, three channels."),
    "companion_wtr001": ("Companion WTR001", "Temperature."), "cotech_36_7959": ("Cotech 36-7959", "Wind, rain and temperature."),
    "esperanza_ews": ("Esperanza EWS", "Temperature and humidity."), "esun_en2053": ("Esun EN2053", "Two temperature probes."),
    "fineoffset_WH2": ("Fine Offset WH2", "Temperature and humidity."), "funkbus_remote": ("Funkbus", "Remote control for a house."),
    "gt_wt_02": ("GT-WT-02", "Temperature and humidity."), "lacrossetx": ("LaCrosse TX", "Temperature and humidity."),
    "martec_mplcd": ("Martec MPLCD", "Remote control of a ceiling fan."), "maverick_et73x": ("Maverick ET-73x", "Thermometer for a grill."),
    "missil_ml0757": ("Missil ML0757", "Weather station."), "opus_xt300": ("Opus XT300", "Moisture of the soil."),
    "philips_aj3650": ("Philips AJ3650", "Outdoor temperature for a clock radio."), "power_smart": ("PowerSmart", "Remote control of blinds."),
    "prologue": ("Prologue", "Temperature and humidity."), "regency_fan": ("Regency", "Remote control of a ceiling fan."),
    "rubicson": ("Rubicson", "Temperature."), "shenzhen_wale_wl_th6r": ("WL-TH6R", "Temperature and humidity."),
    "springfield": ("Springfield", "Temperature and moisture of the soil."), "tfa_twin_plus_303049": ("TFA Twin Plus", "Temperature and humidity."),
    "thermor": ("Thermor", "Weather station."), "tr_502msv": ("TR-502MSV", "Remote control of sockets."),
    "ts_ft002": ("TS-FT002", "Level of a tank."), "vion_c6500": ("Vion C6500", "Wind."),
    "wssensor": ("Hyundai WS", "Temperature."), "wt1024": ("WT0124", "Thermometer for a pool."),
    "wt450": ("WT450", "Temperature and humidity."),
}
GROUPS = (
    ("wire", "Wire protocols", "Chosen by us. Each has a test that checks the protocol at the pins.", "protocols.md"),
    ("part", "Chips and devices", "Chosen by us. They use a wire of the first list, and sigrok, a public decoder, reads each one.",
     "protocols.md#device-trials-on-december-18"),
    ("earlier", "Earlier blind rounds", "From the lists of public decoders, by our rules and by lot. Only those that work in full are here.", "blind-trials.md"),
    ("fifth", "The last blind round", "Real devices. The chip sends their signals and reads three recordings of each.", "held-out-5.md"),
    ("invented", "Invented for this chip", "Another AI tool made them up. The programs were written without the tests.", "invented.md"),
)


def picture():
    spec = importlib.util.spec_from_file_location("make_blind", ROOT / "docs/img/make_blind.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def wire_families():
    ours, existing, _ = wires.counted()
    more = {row[0] for start, end in (("Seven families added on December 15", "The first 35 families"),
                                      (parts.WIRES, parts.PREVIOUS), ("Wire trials on December 19", parts.TRIALS))
            for row in wires.rows(start, end)[1]}
    return ours | existing | more


def device_protocols():
    return {row[0] for start, end in ((parts.ROLES, "Device protocols on existing buses"), (parts.PREVIOUS, parts.ROLES),
                                      (parts.TRIALS, parts.EXCLUDED)) for row in wires.rows(start, end)[1]}


def earlier_rounds():
    """{short name: (its page, True if a later try and not the blind one worked)}"""
    blind, out = picture(), {}
    for title, page in blind.ROUNDS:
        for name, verdict in blind.verdicts(page):
            if verdict == "Speaks it" or name in blind.LATER:
                out[name] = (page, name in blind.LATER)
    return out


def fifth_round():
    page = (ROOT / "docs/held-out-5.md").read_text().partition("## The blind try")[2].partition("\n## ")[0]
    return re.findall(r"^\| `(\w+)` \|", page, re.M)


def invented():
    rows = [line.split("\t") for line in (ROOT / "verif/invented/results.tsv").read_text().splitlines()]
    sheets = {}
    for name in ("sheets-v3.zip", "sheets-hard2.zip"):
        with zipfile.ZipFile(ROOT / "verif/invented/sealed" / name) as box:
            for sheet in box.namelist():
                if sheet[:2].isdigit():
                    text = " ".join(box.read(sheet).decode().partition("====\n")[2].partition("PINS AND TURNS")[0].split())
                    sheets[sheet[:2]] = text.lstrip("= ")
    return [(r[0], r[1], r[2], r[4] == "alone", sheets[r[0]]) for r in rows if r[3] == "PASS"]


def section(name):
    """The link to the heading of docs/protocols.md under which this name has its row."""
    slug, other = "", {row for table in (wires.OURS, wires.RASPBERRY_PI, wires.OTHERS) for row, family in table.items() if family == name}
    for line in (ROOT / "docs/protocols.md").read_text().splitlines():
        if line.startswith("#"):
            slug = re.sub(r"[^\w\- ]", "", line.lstrip("# ").lower()).replace(" ", "-")
        elif line.startswith("|") and re.sub(r"\[([^]]*)\]\([^)]*\)", r"\1", line.split("|")[1]).strip() in other | {name}:
            return f"docs/protocols.md#{slug}"
    raise LookupError(name)


def everything():
    items = []

    def add(group, name, what, how, link):
        items.append({"group": group, "name": name, "what": what, "how": how, "link": link})

    for name in sorted(wire_families(), key=str.lower):
        reads = "sigrok, a public decoder, reads it" if name in SIGROK else "Our own test checks it at the pins"
        add("wire", name, WIRES[name], reads + "." + (" " + BOARD[name] if name in BOARD else ""), section(name))
    for name in sorted(device_protocols(), key=str.lower):
        add("part", name, PARTS[name], "sigrok, a public decoder, reads it.", section(name))
    names = picture().NAMES
    for name, (page, later) in earlier_rounds().items():
        if name not in SAME:
            judge = {"held-out-4.md": "IrpTransmogrifier", "held-out-4b.md": "DSView"}.get(page, "sigrok")
            add("earlier", names[name], EARLIER[name], LESS[name] + " It was a later try, not the blind one." if name in LESS else f"{judge}, a public decoder, reads it. "
                + ("It worked on a later try, not on the blind one." if later else "It worked on the blind try."), f"docs/{page}#results")
    for name in fifth_round():
        add("fifth", *FIFTH[name], "rtl_433, a public decoder, reads what the chip sends. The chip reads three recordings of the device.",
            "docs/held-out-5.md#results")
    for number, name, level, alone, what in invented():
        add("invented", name, what, f"Level: {level}. 200 of 200 answers right. "
            + ("The chip does everything alone." if alone else "A small processor calculates."), f"verif/invented/programs/{number}")
    return items


def page(items):
    count = {g: sum(i["group"] == g for i in items) for g, *_ in GROUPS}
    out = [f"# Everything the chip has spoken: {len(items)} protocols and devices", "",
           f"**{len(items)} in simulation, on one chip.** They are {count['wire']} wire protocols, {count['part']} chips and devices that use them, "
           f"{count['earlier']} from the earlier blind rounds, {count['fifth']} from the last one and {count['invented']} that were invented to test the chip. "
           "Each name is counted once, and low-speed and full-speed USB are two of them.", "",
           "A row says what it is, who checked it and where the proof is. Many work on one end only, or with the operations that the",
           "proof names. What works only in part is not on this list, and [the blind rounds](blind-trials.md) show it.",
           "The caliper and the 7-segment display do something else than their blind round had asked for, and their rows say what.",
           "An independent AI review [counted again by narrower rules](../verif/review-submission/REPORT.md) and would defend 194 of them.",
           "This page is written by [a script](../web/front/protocols.py) from the tables of the other pages.", ""]
    for g, title, words, link in GROUPS:
        out += [f"## {title}: {count[g]}", "", f"{words} [More]({link})", "", "| Name | What it is | How it was checked |", "| --- | --- | --- |"]
        for i in items:
            if i["group"] == g:
                target = i["link"][5:] if i["link"].startswith("docs/") else "../" + i["link"]
                out.append(f"| [{i['name']}]({target}) | {i['what']} | {i['how']} |")
        out.append("")
    return "\n".join(out)


def data(items):
    return json.dumps({"groups": [[g, title, words] for g, title, words, _ in GROUPS], "items": items}, ensure_ascii=False, indent=0) + "\n"


if __name__ == "__main__":
    all_of_it = everything()
    (ROOT / "docs/everything.md").write_text(page(all_of_it))
    (ROOT / "web/front/protocols.json").write_text(data(all_of_it))
    print(len(all_of_it), "protocols and devices")
