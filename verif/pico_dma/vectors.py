"""Build the peer's wire images using the existing independent protocol peers."""

import sys
import zlib
from pathlib import Path

SW = Path(__file__).resolve().parents[2] / "sw"
sys.path[:0] = list(map(str, (SW, SW / "board", SW / "no_host")))
import demo
import eth_ping
from mimic import peers_can as can
from mimic import peers_usb as usb

PEER = bytes.fromhex("020001020304")
SOURCE = bytes([169, 254, 77, 1])
PING = demo.requests(eth_ping.MAC, eth_ping.IP, PEER, SOURCE)[1]
REPLY = eth_ping.answer(PING)
FRAME = PEER + eth_ping.MAC + b"\x88\xb5" + bytes(i % 256 for i in range(986))
DATA = bytes.fromhex("8006000100000800")
CAN = bytes.fromhex("00ff1055aa703100")
ID = 0x123
TOKEN = usb.token("SETUP", 0, 0)


def wire(frame):
    return b"\x55" * 7 + b"\xd5" + frame + zlib.crc32(frame).to_bytes(4, "little")


def packet(bits):
    return [a + 2 * b for a, b in usb.symbols(bits)]


def images():
    yield "ping", wire(PING)
    yield "reply", wire(REPLY)
    yield "ether", wire(FRAME)
    yield "can_good", can.frame(ID, CAN)
    yield "can_raw", can.unstuff(can.frame(ID, CAN)[:-10])
    yield "can_bad", can.frame_bad_crc(ID, CAN)
    yield "setup", packet(TOKEN)
    yield "ack", packet(usb.handshake("ACK"))
    for i, data in enumerate([DATA, bytes.fromhex("0005090000000000")]):
        levels = packet(usb.data("DATA0", data))
        if len(levels) != 99:
            raise ValueError("choose vectors without inserted bits")
        yield f"data{i}", levels


if __name__ == "__main__":
    with open(sys.argv[1], "w") as f:
        f.writelines(
            f"static const uint8_t {name}[] __attribute__((aligned(4))) = "
            + "{"
            + ",".join(map(str, values))
            + "};\n"
            for name, values in images()
        )
