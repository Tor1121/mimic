# SPDX-License-Identifier: Apache-2.0
"""The laptop's side: words go out on Ethernet and come back on USB.

    py two_networks.py
    py two_networks.py --ip 169.254.41.37      name the adapter's address

Needs pyusb (py -m pip install pyusb libusb-package). README.md says when to
start it. It sets the chip up together with the Pico, then takes lines:

    any text     goes out on Ethernet, seven letters at a time
    /500         500 random messages and a count

Do not close it before the end: only the Pico can set the USB side up. Every message is eight bytes: a number and seven letters.
The next one goes out only when this one is back. If it is not back in time,
the same message is sent again, and the summary counts that."""
import argparse
import os
import queue
import socket
import sys
import threading
import time

VENDOR, PRODUCT, GO = 0x1209, 0x0002, 3
MARK = b"MIMIC-RX\x01\x08"          # pico/resident.py checks these ten bytes
SOURCE, PORT = 48000, 47000
HELLO = b"\x00hello  "
LOAD = 4.0                          # seconds for the Pico to load the chip after "go"


class Ether:
    """UDP from one address of this computer to everybody on that cable."""
    def __init__(self, ip):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        self.sock.bind((ip, SOURCE))
        self.to = ".".join(ip.split(".")[:2]) + ".255.255"

    def send(self, report, mark=MARK, port=PORT):
        if len(report) != 8 or len(mark) != 10:
            raise ValueError("a message is eight bytes")
        self.sock.sendto(mark + report, (self.to, port))


class Usb:
    """The device's endpoint 1. Everything that needs endpoint 0 happens in
    __init__ and go(): afterwards nobody answers there."""
    def __init__(self):
        self.dev = find()
        if self.dev is None:
            raise LookupError("no USB device yet")
        import usb.core
        import usb.util
        try:
            self.dev.get_active_configuration()
            usb.util.claim_interface(self.dev, 0)
        except (NotImplementedError, usb.core.USBError) as e:
            raise LookupError("Windows has not given it a driver yet: %s" % e)

    def go(self):
        self.dev.ctrl_transfer(0x40, GO, 0, 0, None, timeout=3000)

    def read(self):
        """One report. Waits as long as it takes."""
        while True:
            data = bytes(self.dev.read(0x81, 8, timeout=0))
            if data:
                return data


def find():
    try:
        import usb.core
    except ImportError:
        raise SystemExit("pyusb is not installed: py -m pip install pyusb libusb-package")
    try:
        import libusb_package
        return libusb_package.find(idVendor=VENDOR, idProduct=PRODUCT)
    except ImportError:
        return usb.core.find(idVendor=VENDOR, idProduct=PRODUCT)


def addresses():
    """This computer's link-local addresses (an adapter with nobody to give it one)."""
    found = {i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    return sorted(a for a in found if a.startswith("169.254."))


class Loop:
    """Send on one side, wait on the other."""
    def __init__(self, ether, usb, timeout=0.25, tries=8, clock=time.perf_counter):
        self.ether, self.timeout, self.tries, self.clock = ether, timeout, tries, clock
        self.number, self.sent, self.again, self.strange = 0, 0, 0, 0
        self.back = queue.Queue()
        threading.Thread(target=self._listen, args=(usb,), daemon=True).start()

    def _listen(self, usb):
        try:
            while True:
                self.back.put(usb.read())
        except Exception as e:              # the reader is a thread: hand the reason to the main one
            self.back.put(e)

    def _wait(self, want, until):
        while True:
            left = until - self.clock()
            try:
                got = self.back.get(timeout=max(left, 0.001))
            except queue.Empty:
                return None
            if isinstance(got, Exception):
                raise SystemExit("the USB side stopped: %s" % got)
            if got == want:
                return self.clock()
            if got[0] != want[0]:
                continue                    # a second copy of an earlier message
            self.strange += 1               # our number with other letters: never expected
            return None

    def message(self, seven):
        """Seconds from Ethernet to USB, or None if it never came back."""
        self.number = self.number % 255 + 1
        report = bytes([self.number]) + seven
        self.sent += 1
        for attempt in range(self.tries):
            self.again += attempt > 0
            start = self.clock()
            self.ether.send(report)
            end = self._wait(report, start + self.timeout)
            if end is not None:
                return end - start
        return None

    def refused(self):
        """Two packets the chip must not pass on, then one it must."""
        bad = bytes([255]) + b"WRONG!!"
        self.ether.send(bad, mark=b"MIMIC-TX\x01\x08")
        time.sleep(0.05)
        self.ether.send(bad, port=PORT + 1)
        time.sleep(0.3)
        silent = self.back.empty()
        return silent and self.message(b"right  ") is not None


class Tally:
    """What happened since it was made."""
    def __init__(self, loop):
        self.loop, self.before, self.times = loop, (loop.sent, loop.again, loop.strange), []

    def message(self, seven):
        t = self.loop.message(seven)
        if t is not None:
            self.times.append(t)
        return t

    def tell(self, say):
        """The summary. True if every message came back as it was."""
        sent, again, strange = (now - was for now, was in
                                zip((self.loop.sent, self.loop.again, self.loop.strange), self.before))
        back = len(self.times)
        say("%d messages: %d came back on USB with the same bytes, %d never did" % (sent, back, sent - back))
        say("sent again: %d. Wrong bytes: %d" % (again, strange))
        if back:
            times = sorted(self.times)
            say("Ethernet to USB: %.1f ms typical, %.1f ms at most" % (1000 * times[back // 2], 1000 * times[-1]))
        return sent == back and strange == 0


def count(loop, n, say=print, letters=os.urandom):
    tally = Tally(loop)
    for i in range(n):
        if tally.message(letters(7)) is None:
            say("message %d never came back" % (i + 1))
        if (i + 1) % 100 == 0:
            say("%d of %d" % (i + 1, n))
    return tally.tell(say)


def talk(loop, lines, say=print):
    tally = Tally(loop)
    for line in lines:
        text = line.rstrip("\r\n").encode("ascii", "replace")
        if text[:1] == b"/" and text[1:].isdigit():
            count(loop, int(text[1:]), say)
            continue
        for i in range(0, max(len(text), 1), 7):
            piece = text[i:i + 7].ljust(7)
            t = tally.message(piece)
            say("   Ethernet > %-7s   USB < %s" % (piece.decode(), "nothing came back" if t is None else
                                                  "%-7s  %.1f ms" % (piece.decode(), 1000 * t)))


def prepare(ether, connect, say=print, sleep=time.sleep):
    """Greet on Ethernet until the USB device is there, then say go."""
    say("sending greetings on Ethernet and waiting for the USB device")
    while True:
        ether.send(HELLO)
        try:
            usb = connect()
            break
        except LookupError:
            sleep(0.5)
    say("USB device found. Telling the Pico to load the chip")
    usb.go()
    sleep(LOAD)
    return usb


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ip")
    args = parser.parse_args(argv)
    ip = args.ip
    if ip is None:
        mine = addresses()
        if len(mine) != 1:
            raise SystemExit("name the Ethernet adapter's address with --ip. Candidates: %s"
                             % (", ".join(mine) or "none yet. Is the cable in? It takes Windows a minute"))
        ip = mine[0]
    print("Ethernet from", ip)
    ether = Ether(ip)
    loop = Loop(ether, prepare(ether, Usb))
    print("The Pico should say: 3 of 3. Put SW8 up and unplug the Pico.")
    input("Then press Enter here. ")
    if not loop.refused():
        raise SystemExit("the chip passed on a packet it should refuse, or passed nothing")
    print("Two packets with a wrong mark and a wrong port were refused. A right one came back.")
    print("Type a line and press Enter, or /500 for a count. Ctrl-Z and Enter ends.")
    talk(loop, sys.stdin)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
