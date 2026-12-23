"""One receive transaction per profile. Time unit is 1/3 ps for exact 24 and 48 MHz."""
from functools import lru_cache
from pathlib import Path

from mimic import peers_can, peers_eth, peers_usb
from mimic.asm import assemble
from mimic.drivers.can import CanNode
from mimic.drivers.ethernet import Ethernet
from mimic.drivers.usb_device import UsbDevice

REQUEST = bytes.fromhex("80 06 00 01 00 00 12 00")
FRAME = bytes(range(60))
CAN_ID = 0x1fffffff
CAN = peers_can.frame29(CAN_ID, bytes(8))
ACK = [a | b << 1 for a, b in peers_usb.symbols(peers_usb.handshake("ACK"))]
USB = peers_usb.symbols(peers_usb.token("SETUP", 0x5a, 0))
USB += [(0, 1)] * 3 + peers_usb.symbols(peers_usb.data("DATA0", REQUEST))


@lru_cache(None)
def programs(name):
    return assemble((Path(__file__).resolve().parents[2] / "sw/examples" / (name + ".pio")).read_text())


class Packet:
    def __init__(self, kind, ppm=0, base=2):
        self.kind, self.ppm, self.base = kind, ppm, base
        self.period = {"ls": 125000, "fs": 62500, "can": 125000,
                       "eth40": 75000, "eth48": 62500}[kind]
        self.events = []
        self.usb = kind in ("ls", "fs")
        if self.usb:
            self.idle = 2 << base
            self.cpb = 16 if kind == "ls" else 4
            self.bit = self.cpb * self.period * (1000000 + ppm) // 1000000
            last = 2
            for i, (a, b) in enumerate(USB):
                value = a | b << 1
                for j in range(2):
                    if (last ^ value) >> j & 1:
                        self.events.append((i*self.bit, base+j, value >> j & 1))
                last = value
            self.dm = base + (kind == "ls")
            self.retry = 192 * self.bit
        elif kind == "can":
            self.idle = 0x30
            self.bit = 3 * (1000000 + ppm)
            self.slot = len(CAN) - 9
            self.sample = (4*self.slot + 3) * self.bit // 4
            # ACK error, active error flag, delimiter and intermission.
            self.retry = (self.slot + 1 + 6 + 8 + 3) * self.bit
            self.events = [(i*self.bit, 5, v) for i, v in enumerate(CAN) if v != CAN[i-1]]
        else:
            self.idle = self.retry = 0
            cable = peers_eth.Cable()
            cable.t = 0
            cable.send(FRAME, gap=0)
            first = cable.edges[0][0]
            self.events = [(round((t-first)*3_000), 6, level) for t, level in cable.edges]

    def setup(self, host):
        if self.usb:
            return UsbDevice(host, programs("usb_device"), self.base + (self.kind == "fs"),
                             clk_hz=24e6 if self.kind == "ls" else 48e6,
                             full_speed=self.kind == "fs", addr=0x5a)
        if self.kind == "can":
            return CanNode(host, programs("can"), 4, 5, clk_hz=24e6, bitrate=1e6, mixed=True)
        if self.kind == "eth48":
            host.bus.write(0x69, 2)  # candidate-A tracking receiver, before listen
            assert host.bus.read(0x69) == 2
        port = Ethernet(host, programs("ethernet_tx"), programs("ethernet_rx"), td=4, rd=6)
        port.listen()
        return port

    def delivered(self, port):
        if self.usb:
            return port.request() == ("SETUP", REQUEST)
        if self.kind == "can":
            return port.poll() == [(CAN_ID, bytes(8), False, True)] and not port.rx.bad
        return port.poll() == (FRAME, True)

    def handshake(self, outputs):
        """One sample per clock after settling. Require every driven ACK symbol."""
        if self.usb:
            active = [((v >> (8+self.base)) & 3, (v >> self.base) & 3)
                      for v in outputs if v >> (8+self.base) & 3]
            while active and active[0] == (3, 2):
                active.pop(0)
            return active == [(3, value) for value in ACK for _ in range(self.cpb)]
        raise ValueError(self.kind)
