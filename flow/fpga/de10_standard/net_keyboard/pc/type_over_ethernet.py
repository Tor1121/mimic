# SPDX-License-Identifier: Apache-2.0
"""The laptop's side: text goes out on Ethernet, the chip types it.

    py type_over_ethernet.py                       then follow what it says
    py type_over_ethernet.py --ip 169.254.41.37    name the adapter's address

It needs nothing but Python. After the start it takes lines:

    any text     five seconds to click into another window, then the chip types it there
    /count 10    the chip types ten lines of digits into this window, and they are compared
    /quit

The chip presses keys, not letters: text needs the English (US) keyboard
layout. Digits are the same keys on most layouts, which is why /count uses them."""
import argparse
import random
import socket
import sys
import threading
import time

MARK = b"MIMIC-RX\x01\x08"          # pico/resident.py checks these ten bytes
SOURCE, PORT = 48000, 47000
UP = bytes(8)                       # the report of a keyboard with no key down
SHIFT, ENTER = 2, 0x28
INTERVAL = 0.032                    # the computer asks the keyboard this often (pico/net_keyboard.py)
STATE = 0.040                       # so a new state of the keys may follow after this
SECOND = 0.003                      # every state is sent twice. The copy follows after this

# The US layout as the USB HID usage tables number the keys: letters from 4,
# digits from 30. Each pair is the key alone and the key with shift.
KEYS = {}
for _i, _c in enumerate("abcdefghijklmnopqrstuvwxyz"):
    KEYS[_c], KEYS[_c.upper()] = (0, 4 + _i), (SHIFT, 4 + _i)
for _i, (_a, _b) in enumerate(zip("1234567890", "!@#$%^&*()")):
    KEYS[_a], KEYS[_b] = (0, 30 + _i), (SHIFT, 30 + _i)
for _i, (_a, _b) in enumerate(zip(" -=[]\\", " _+{}|")):
    KEYS[_b], KEYS[_a] = (SHIFT, 44 + _i), (0, 44 + _i)
for _i, (_a, _b) in enumerate(zip(";'`,./", ":\"~<>?")):
    KEYS[_a], KEYS[_b] = (0, 51 + _i), (SHIFT, 51 + _i)
KEYS["\n"], KEYS["\t"] = (0, ENTER), (0, 43)


def report(shift, key):
    return bytes([shift, 0, key, 0, 0, 0, 0, 0])


def strokes(text):
    """The states of the keyboard that type this text, first to last. A key
    goes down as the one before it comes up. Between two equal keys, and
    where shift changes, there is a state with no key down."""
    out, last = [], (0, 0)
    for c in text:
        if c not in KEYS:
            raise ValueError("there is no key for %r on this layout" % c)
        now = KEYS[c]
        if last[1] and (now[1] == last[1] or now[0] != last[0]) or now[0] and not last[0]:
            out.append(report(now[0], 0))
        out.append(report(*now))
        last = now
    out.append(UP)
    return out


class Ether:
    """UDP from one address of this computer to everybody on that cable."""
    def __init__(self, ip):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        self.sock.bind((ip, SOURCE))
        self.to = ".".join(ip.split(".")[:2]) + ".255.255"

    def send(self, keys, mark=MARK, port=PORT):
        if len(keys) != 8 or len(mark) != 10:
            raise ValueError("a keyboard's report is eight bytes")
        self.sock.sendto(mark + keys, (self.to, port))


def wait_until(when):
    """time.sleep() may be 15 ms late on Windows. The last bit is counted."""
    while True:
        left = when - time.perf_counter()
        if left <= 0:
            return
        if left > 0.02:
            time.sleep(left - 0.02)


def play(ether, states, wait=wait_until, clock=time.perf_counter):
    """Send each state twice. A state says which keys are down, so receiving
    it twice types nothing twice, and one lost packet loses nothing. The last
    one goes out as a state of its own once more: a key that stays down
    repeats itself for ever."""
    start, states = clock(), states + states[-1:]
    try:
        for i, keys in enumerate(states):
            wait(start + i * STATE)
            ether.send(keys)
            wait(start + i * STATE + SECOND)
            ether.send(keys)
        wait(start + len(states) * STATE)
    except BaseException:
        ether.send(UP)                      # whatever happens, no key stays down
        raise


def addresses():
    """This computer's link-local addresses (an adapter with nobody to give it one)."""
    found = {i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)}
    return sorted(a for a in found if a.startswith("169.254."))


def count(ether, lines, say=print, read=input, digits=random.choices, send=play):
    """The chip types into this window. Packets it must refuse come first."""
    nine = strokes("9")[0]
    for wrong in ({"mark": b"MIMIC-TX\x01\x08"}, {"port": PORT + 1}):
        ether.send(nine, **wrong)
        time.sleep(0.2)
        ether.send(UP, **wrong)
        time.sleep(0.2)
    right = keys = 0
    for i in range(lines):
        want = "".join(digits("0123456789", k=50))
        keys += len(want)
        typist = threading.Thread(target=send, args=(ether, strokes(want + "\n")), daemon=True)
        typist.start()
        got = read()
        typist.join()
        right += got == want
        if got != want:
            say("line %d differs: sent %s" % (i + 1, want))
    say("%d lines of 50 digits: %d right, %d not" % (lines, right, lines - right))
    if right == lines:
        say("%d keys went out on Ethernet and came in from the USB keyboard, none lost, none twice" % keys)
    return right == lines


def greet(ether, stop):
    """An empty report twice a second: the Pico learns the packet's header
    from one, and to the keyboard they say that no key is down."""
    while not stop.wait(0.5):
        ether.send(UP)


def talk(ether, lines, say=print, sleep=time.sleep, send=play, count=count):
    for line in lines:
        text = line.rstrip("\r\n")
        if text == "/quit":
            break
        if text.split(" ")[0] == "/count":
            n = text[6:].strip()
            count(ether, int(n) if n.isdigit() else 10)
            continue
        try:
            states = strokes(text)
        except ValueError as e:
            say(str(e))
            continue
        if not text:
            continue
        say("Click where it should type. Five seconds.")
        sleep(5)
        send(ether, states)
        say("typed %d characters" % len(text))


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
    ether, stop = Ether(ip), threading.Event()
    greeter = threading.Thread(target=greet, args=(ether, stop), daemon=True)
    greeter.start()
    print("Sending an empty keyboard report twice a second. Start the Pico's side now.")
    input("When the Pico says 3 of 3, press Enter here. ")
    stop.set()
    greeter.join()
    print("Type a line and press Enter, or /count 10, or /quit.")
    talk(ether, iter(sys.stdin.readline, ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
