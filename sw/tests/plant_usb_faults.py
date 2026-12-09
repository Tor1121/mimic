#!/usr/bin/env python3
"""Plant faults in the USB device driver and in its four programs, one at a
time, and see whether the tests notice. Run from sw/:
python3 tests/plant_usb_faults.py

A fault the tests do not notice is either a hole in the tests or a change no
host can see; the two known ones of the second kind are marked. Exit code 0
when every other fault makes a test fail. The files are restored
afterwards."""
import pathlib
import subprocess
import sys

SW = pathlib.Path(__file__).resolve().parent.parent
DRIVER = SW / "mimic" / "drivers" / "usb_device.py"
PROGRAMS = SW / "examples" / "usb_device.pio"
TESTS = ("enumerates or address_is_changed or new_address or leaves_the_address or ends_early or holds_back or stall_ends or any_clock or any_bits or reset or three_looks"
         " or moment_of_decision"
         )   # (enumerates: also on bad lines and with a slow driver)

FAULTS = [   # (what, text in the driver, what it becomes, a host can see it)
    ("machine 2 is set up to start at its first instruction, the sending part (it is sent to `start` again when it gets its address)",
     "        host.sm_init(self.IN, c, initial_pc=self._listening)", "        host.sm_init(self.IN, c)", False),
    ("machine 2 is sent to its first instruction, the sending part, when it gets its address",
     "        self._exec(self.IN, isa.encode_jmp(isa.JMP_ALWAYS, self._listening))         # jmp start",
     "        self._exec(self.IN, isa.encode_jmp(isa.JMP_ALWAYS, 0))", True),
    ("the number of words that must wait is set before the words are written",
     "        self._in_cfg.set_mov_status(False, 15)\n", "        self._in_cfg.set_mov_status(False, len(words))\n", True),
    ("the sending part is taken for listening", ">= self._listening)\n        if gone and", "< self._listening)\n        if gone and", True),
    ("the packet that ends a SET_ADDRESS names the old address for IN",
     'self._tx = [("DATA1", b"", value & 0x7F)]', 'self._tx = [("DATA1", b"")]', True),
    ("the address for IN is changed by the driver when it sees the packet gone, as until December 8 (too late for a real computer)",
     "        if dev.sent() and self._tx:\n            dev.queue(*self._tx.pop(0))",
     "        if dev.sent() and self._tx:\n            t = self._tx.pop(0)\n            dev.queue(*t[:2])\n"
     "            self._late = t[2] if len(t) > 2 else None\n"
     "        elif dev.sent() and getattr(self, '_late', None) is not None:\n"
     "            dev.set_tx_address(self._late)\n            self._late = None", True),
    ("the address for SETUP is not changed",
     "                dev.set_rx_address(value & 0x7F)        # SETUP and OUT: now; IN: the chip, when the status stage is over\n", "", True),
    ("every packet names address 0 for IN afterwards",
     "        self._next_addr = self.addr if then_addr is None else then_addr\n", "        self._next_addr = then_addr or 0\n", True),
    ("a packet is queued without its last word, the token",
     '        words.append(token_word("IN", self._next_addr))\n', "", True),
    ("the fifth word of a packet is written before the first has left the FIFO",
     "        self.host.bus.idle(self._bit)        # the FIFO holds four: the first has to be in the OSR before the fifth comes\n", "", True),
    ("a packet that is taken back still changes the address the driver believes in",
     "            self._next_addr = None                               # its token word goes with it: the address stays\n", "", True),
    ("no empty packet after a full last one", "if not parts or (len(data) < length and len(parts[-1]) == self.packet):", "if not parts:", True),
    ("an empty packet after every full last one (dropped at the next SETUP)",
     "(len(data) < length and len(parts[-1]) == self.packet)", "len(parts[-1]) == self.packet", False),
    ("a bus reset is ignored", "        if dev.reset_seen():", "        if False:", True),
    ("the reset test does not ask whether a packet ended between its two looks",
     " and not (bus.read(R.IRQ) >> self.PACKET) & 1", "", True),
    ("the reset test does not wait between its two looks", "        bus.idle(5 * self._bit)\n", "", True),
    ("the data stage starts with DATA0", '("DATA0" if i % 2 else "DATA1", part)', '("DATA1" if i % 2 else "DATA0", part)', True),
    ("machine 0 runs while its address is replaced",
     "        bit = 1 << self.TOKEN\n        on = self.host._enable & bit\n        self.host.set_enabled(bit, False)\n",
     "        bit = 1 << self.TOKEN\n        on = self.host._enable & bit\n", True),
    ("machine 0 does not start again at its first instruction after the new address",
     "        self._exec(self.TOKEN, isa.encode(isa.OP_JMP, 0, 0))                         # jmp start\n", "", True),
    ("a queued packet is kept when the next request is read",
     "                self.cancel()\n                self.host.bus.write(R.IRQ, 1 << self.HOLD)",
     "                self.host.bus.write(R.IRQ, 1 << self.HOLD)", True),
    ("a queued packet is kept at a reset (dropped when the next request is read)",
     "            dev.cancel()\n            if dev.addr", "            if dev.addr", False),
    ("the hold flag is never lowered", "                self.host.bus.write(R.IRQ, 1 << self.HOLD)\n", "", True),
    ("machine 2 does not look at the hold flag",
     "        c.set_status_irq(self.HOLD)                              # \"no packet ready\" also while a new transfer has not been looked at\n", "", True),
    ("cancel() leaves the first word in the OSR",
     "                self._exec(self.IN, isa.encode(isa.OP_OUT, (3 << 5) | 0, 0))        # out null, 32\n        if not held:",
     "                pass\n        if not held:", True),
    ("no STALL for a standard request the device does not know",
     "            else:\n                dev.stall()", "            else:\n                pass", True),
    # (the STALL for a vendor request nobody knows: tests/plant_panel_faults.py, whose tests have such requests)
    ("the handshake machine does not look at the stall flag", ".set_status_irq(self.STALLED)", "", True),
    # in the programs
    ("machine 0 does not wait for the second bit to get in step",
     "    in pins, 1              ; its first bit\n    wait 0 pin 0            ; the second begins; a quarter of a bit in\nbits:\n    in pins, 1              ; three quarters into each bit\n    jmp pin bits            ; until both lines are low\n    mov x, isr\n    jmp x!=y second",
     "bits:\n    in pins, 1              ; three quarters into each bit\n    jmp pin bits            ; until both lines are low\n    mov x, isr\n    jmp x!=y second", True),
    ("machine 2 does not wait for the second bit to get in step",
     "    in pins, 1          side 0          ; its first bit\n    wait 0 pin 0        side 0          ; the second begins; a quarter of a bit in\n", "", True),
    ("machine 1 asks for an answer without saying ACK", "    irq set 1               ; an ACK ...\n", "", True),
    ("machine 1 does not say when a packet has ended", '    irq set 4               ; "a packet has ended"\n', "", True),
    ("machine 1 also says so each time its watchdog fires",
     'ended:\n    irq set 4               ; "a packet has ended"\npublic idle:\n',
     'ended:\npublic idle:\n    irq set 4               ; "a packet has ended"\n', True),
    ("machine 2 does not drop what is left of a packet's last stream word",
     "    out null, 32        side 0          ; what is left of the last stream word: the token word is next\n",
     "    mov y, y            side 0\n", True),
    ("machine 2 takes its token back from the ISR and leaves the token word in the FIFO",
     "    out y, 32           side 0          ; the IN token to answer from now on (the OSR is empty again)\n",
     "    mov y, isr          side 0\n", True),
    ("machine 2 sends without looking whether the whole packet is there", "    jmp !x send         side 0 ", "    jmp send            side 0 ", True),
    ("the check is switched on a bit late", "    set y, 16           side 0b101      ; CRC16 on (set B) for what follows", "    set y, 16           side 0     ", True),
    ("a stuff bit due after the last payload bit takes a turn of the check (the jump there does not count)",
     "    set y, 16           side 0b101      ; CRC16 on (set B) for what follows\npayload:\n    out pins, 1         side 0b101      ; all but the last payload bit\n    jmp x-- payload     side 0b101\n    out pins, 1         side 0b101      ; the last\n    jmp y-- crc         side 0b111 ",
     "    set y, 15           side 0b101      ; CRC16 on (set B) for what follows\npayload:\n    out pins, 1         side 0b101      ; all but the last payload bit\n    jmp x-- payload     side 0b101\n    out pins, 1         side 0b101      ; the last\n    jmp crc             side 0b111 ", True),
]


def main():
    keep = {f: f.read_text() for f in (DRIVER, PROGRAMS)}
    bad = 0
    try:
        for what, old, new, visible in FAULTS:
            where = [f for f in keep if keep[f].count(old) == 1]
            assert len(where) == 1, "the driver or the programs have changed: " + what
            for f in keep:
                f.write_text(keep[f].replace(old, new) if f is where[0] else keep[f])
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "tests/test_usb_device.py", "-k", TESTS],
                               cwd=DRIVER.parent.parent.parent, capture_output=True, text=True, timeout=600)
            caught = r.returncode != 0
            ok = caught == visible
            bad += not ok
            print("%-8s %-10s %s" % ("caught" if caught else "passes", "" if ok else "UNEXPECTED", what), flush=True)
    finally:
        for f in keep:
            f.write_text(keep[f])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
