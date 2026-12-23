"""Isolate the third SETUP miss and check the cost of moving the token sample."""
import argparse
import ctypes
from pathlib import Path

from mimic import isa, regs
from mimic.drivers.usb_device import token_word
from random_edges import ADDR, Bus, Cable, Host, trial
from usb_split import exercise


class Intervention(Cable):
    """Override only selected D+ transitions. Still consume every random draw."""
    def __init__(self, probability, seed, edits):
        super().__init__(probability, seed)
        self.edits = edits

    def sample(self, oe, out):
        previous = self.last
        value = super().sample(oe, out)
        if self.peer and self.peer.n in self.edits:
            assert not oe and (previous ^ self.last) & 2
            upper = previous if self.edits.pop(self.peer.n) else self.last
            value = (value & ~8) | ((upper & 2) << 2)
        return value


class Monitor(Bus):
    """Read one debug register during otherwise idle bus slots on each replay."""
    def tick(self, addr=-1, write=False, data=0):
        peer = self.cable.peer
        n = peer.n if peer else -1
        if n in self.cable.watch:
            assert addr == -1
            value = super().tick(self.cable.watch.pop(n))
            self.cable.trace[n] = value
            return value
        return super().tick(addr, write, data)


def diagnose(rtl, keyboard, seed, p, edits, expected):
    # Peer clock index immediately before tick. The keyboard replies two
    # clocks earlier during address assignment, shifting later traffic.
    sample = 6024 if keyboard else 6026
    compare = sample + 45
    wire = Intervention(p, seed, {sample - 1 + offset: late for offset, late in edits.items()})
    wire.trace = {}
    wire.watch = {sample - 4: regs.sm_reg(0, regs.SM_ADDR), sample: regs.PINS,
                  sample + 1: regs.sm_reg(0, regs.SM_DBG_ISR), sample + 2: regs.PINS,
                  compare: regs.sm_reg(0, regs.SM_ADDR), compare + 1: regs.sm_reg(0, regs.SM_DBG_X)}
    try:
        trial(lambda c: Host(Monitor(rtl, c)), wire, True, keyboard, 500, True, False)
    except AssertionError as error:
        if str(error) != "device, two packets no ACK for SETUP":
            raise
        assert wire.peer.misses == [3]
        passed = False
    else:
        passed = True
    assert not wire.watch and not wire.edits
    assert wire.trace[sample - 4] == 20  # preceding IN, four clocks per bit
    assert wire.trace[compare] == 5  # MOV X, ISR
    assert (wire.trace[sample] >> 2 & 3) == (1 if passed else 3)
    assert (wire.trace[sample + 2] >> 2 & 3) == 1
    assert wire.trace[sample + 1] == (0x585b0000 if passed else 0xd85b0000)
    actual = wire.trace[compare + 1]
    assert actual == expected and passed == (expected == token_word("SETUP", ADDR))
    print("keyboard" if keyboard else "control", seed, p, edits, sample,
          f"D+D-={wire.trace[sample] >> 2 & 3:02b}",
          "ISR=%08x X=%08x" % (wire.trace[sample + 1], actual), "P" if passed else "miss")


class LateHost(Host):
    """Experimental SM0 WAIT delay, private to this replay."""
    def load_program(self, program, sm=None, offset=0):
        if sm == 0 and not offset:
            assert program.instructions[19] == isa.encode_wait(0, isa.WAIT_PIN, 0)
            program.instructions[19] = isa.encode_wait(0, isa.WAIT_PIN, 0, 1)
        return super().load_program(program, sm, offset)


def check(chip):
    if not __debug__:
        raise RuntimeError("assertions must be enabled")
    rtl = ctypes.CDLL(str(chip.resolve()))
    good = token_word("SETUP", ADDR)
    for keyboard in (False, True):
        diagnose(rtl, keyboard, 1, 0.02, {}, 0xd0ec2d80)
        diagnose(rtl, keyboard, 1, 0.02, {0: False}, good)
        diagnose(rtl, keyboard, 6, 0.02, {}, 0xd16c2d80)
        diagnose(rtl, keyboard, 6, 0.02, {0: False, 4: False}, good)
        diagnose(rtl, keyboard, 1, 0, {}, good)
        diagnose(rtl, keyboard, 1, 0, {0: True}, 0xd0ec2d80)

        def late(cable):
            return LateHost(Bus(rtl, cable))

        for seed in (1, 6):
            trial(late, Cable(0.02, seed), True, keyboard, 500, True, False)
        failures = []
        for mask in range(16):
            try:
                exercise(late, "keyboard" if keyboard else "enumerate", True, mask, -500, True)
            except AssertionError as error:
                if str(error) != "device, two packets no ACK for SETUP":
                    raise
                failures.append(mask)
        print("One clock later at -500 ppm, failed masks", failures)
        assert failures == list(range(4, 12))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("chip", type=Path)
    check(cli.parse_args().chip)
