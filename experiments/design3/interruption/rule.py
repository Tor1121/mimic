# SPDX-License-Identifier: Apache-2.0
"""A two-machine model for the interruption experiments. No capture or chip code."""
from dataclasses import dataclass, field

CTRL, FDEBUG, FLEVEL, TX0, RX0 = 0, 8, 12, 16, 32
IRQ, FORCE, OUT, OE, MEM, CLK0 = 48, 52, 60, 64, 72, 200
MASK = 0xffffffff


@dataclass(frozen=True)
class Rule:
    """Switches are for competing hypotheses in the independent checks."""
    read_program: bool = True
    report_child: bool = True
    force_descends: bool = True
    replace_child: bool = True
    retry_every_clock: bool = True
    retire_before_wait: bool = True
    keep_irq: bool = True
    keep_delay: bool = True
    charge_delay_tick: bool = False
    release_poll: bool = True
    restart_loss: int = 1


@dataclass(frozen=True)
class Slot:
    word: int
    forced: bool
    blocked: bool = False


@dataclass
class SM:
    pc: int = 0
    x: int = 0
    y: int = 0
    osr: int = 0
    isr: int = 0
    tx: list = field(default_factory=list)
    rx: list = field(default_factory=list)
    slot: Slot | None = None
    waiting: int = 0
    delay: int = 0
    missed: int = 0
    divider: int = 1
    remaining: int = 0
    mapping: int = 5 << 26
    shiftctrl: int = 0xc0000
    execctrl: int = 31 << 12

    def following(self):
        top = self.execctrl >> 12 & 31
        return self.execctrl >> 7 & 31 if self.pc == top else (self.pc+1) & 31

    def restart(self):
        self.slot = None
        self.isr = self.waiting = self.delay = self.missed = 0


class Bus:
    """PIO0 offsets. One common system clock for both machines and IRQ flags.

    Only the exercised right-shifting, integer-divider, no side-set
    instruction subset is implemented. Unsupported traffic is an error.
    """
    def __init__(self, rule=Rule(), gap=3, pause=64):
        self.rule = rule
        self.gap, self.pause_length = gap, pause
        self.sm = [SM(), SM()]
        self.mem = [0]*32
        self.irq = self.enable = self.out = self.oe = self.clock = self.debug = 0

    def _execute(self, s, word, via_slot, forced):
        op, arg = word >> 13, word & 255
        dest, n = arg >> 5, arg & 31
        child = branch = None
        blocked = False
        if op == 0 and dest in (0, 1, 2):  # JMP, !X, X--
            if (True, s.x == 0, s.x != 0)[dest]:
                branch = n
            if dest == 2:
                s.x = (s.x-1) & MASK
        elif op == 1 and arg & 0xf8 == 0xc0:  # WAIT 1 IRQ
            flag = 1 << (arg & 7)
            blocked = not (self.irq & flag)
            if not blocked:
                self.clear |= flag
        elif op == 3 and dest in (4, 7):  # OUT PINDIRS or EXEC
            width = n or 32
            bits = s.osr & ((1 << width)-1)
            s.osr >>= width
            if dest == 7:
                child = bits & 0xffff
            elif not bits and width == 32:
                self.oe = 0
            else:
                raise ValueError("Only the setup direction clear is modeled")
        elif op == 4 and arg in (0x80, 0xa0, 0):
            if arg == 0:
                if len(s.rx) == 4:
                    raise ValueError("Full RX outside probe")
                s.rx.append(s.isr)
                s.isr = 0
            elif s.tx:
                s.osr = s.tx.pop(0)
            elif arg == 0x80:
                s.osr = s.x
            else:
                blocked = True
        elif op == 5 and arg & 7 in (1, 2, 3, 7) and (arg >> 3 & 3) < 2:
            value = {1:s.x, 2:s.y, 3:0, 7:s.osr}[arg & 7]
            value ^= MASK if arg & 8 else 0
            if dest == 0 and not value:
                self.out = 0
            elif dest == 1:
                s.x = value
            elif dest == 2:
                s.y = value
            elif dest == 4:
                child = value & 0xffff
            elif dest == 5:
                branch = value & 31
            elif dest == 6:
                s.isr = value
            elif dest == 7:
                s.osr = value
            else:
                raise ValueError("Unsupported MOV")
        elif op == 6 and arg & 0xd8 == 0:  # IRQ SET or IRQ WAIT
            flag = 1 << (arg & 7)
            self.raised |= flag
            if arg & 32:
                s.waiting = flag
        elif op == 7 and dest in (0, 1):
            if dest == 1:
                s.x = n
            else:
                base, width = s.mapping >> 5 & 31, s.mapping >> 26 & 7
                mask = ((1 << width)-1) << base
                self.out = (self.out & ~mask) | ((n << base) & mask)
        else:
            raise ValueError(f"Unsupported instruction {word:04x}")

        if blocked:
            if via_slot:
                s.slot = Slot(word, forced, True)
            return
        s.slot = None if child is None else Slot(child, forced and self.rule.force_descends)
        if branch is not None:
            s.pc = branch
        elif not via_slot and (not s.waiting or self.rule.retire_before_wait):
            s.pc = s.following()
        if not forced:
            s.delay = 0 if child is not None else word >> 8 & 31

    def _issue(self, s, enabled, tick, command):
        saved = None
        if command is not None:
            if not self.rule.replace_child and s.slot and not s.slot.forced:
                saved = s.slot
            s.slot = Slot(command, True)
            if not self.rule.keep_irq:
                s.waiting = 0
            if not self.rule.keep_delay:
                s.delay = 0
            elif self.rule.charge_delay_tick and s.delay:
                s.delay -= 1

        slot = s.slot
        forced = bool(slot and slot.forced)
        if forced:
            if command is None and not tick and not self.rule.retry_every_clock:
                return
        else:
            if not (enabled and tick):
                return
            if s.missed:
                s.missed -= 1
                return
            if s.waiting:
                if s.waiting & self.irq:
                    return
                s.waiting = 0
                if not self.rule.retire_before_wait:
                    s.pc = s.following()
                if self.rule.release_poll:
                    return
            if s.delay:
                s.delay -= 1
                return
        self._execute(s, slot.word if slot else self.mem[s.pc], slot is not None, forced)
        if saved and s.slot is None:
            s.slot = saved

    def step(self, ctrl=0, command=(-1, 0)):
        self.raised = self.clear = 0
        for i,s in enumerate(self.sm):
            tick = not s.remaining
            s.remaining = (s.divider if tick else s.remaining)-1
            if ctrl & (0x100 << i):
                s.remaining = 0
            enabled = bool(self.enable & 1 << i)
            if ctrl & (0x10 << i):
                if enabled and tick and self.rule.restart_loss == 0:
                    self._issue(s, True, True, None)
                s.restart()
                if enabled and tick:
                    s.missed = max(0, self.rule.restart_loss-1)
                continue
            self._issue(s, enabled, tick, command[1] if i == command[0] else None)
        self.irq = (self.irq & ~self.clear) | self.raised
        self.clock += 1

    def run(self, clocks):
        for _ in range(clocks):
            self.step()

    def pause(self):
        self.run(self.pause_length)

    def write(self, addr, value):
        i, off = divmod(addr-CLK0, 24)
        self.step(value if addr == CTRL else 0, (i, value) if off == 16 else (-1, 0))
        if addr == CTRL:
            self.enable = value & 3
        elif addr in (TX0, TX0+4):
            s = self.sm[(addr-TX0)//4]
            if len(s.tx) == 4:
                raise ValueError("TX overflow")
            s.tx.append(value)
        elif addr == IRQ:
            self.irq &= ~value
        elif addr == FDEBUG:
            self.debug &= ~value
        elif addr == FORCE:
            self.irq |= value
        elif MEM <= addr < CLK0 and addr % 4 == 0:
            self.mem[(addr-MEM)//4] = value
        elif i in (0, 1):
            s = self.sm[i]
            if off == 0 and not value & 0xffff:
                s.divider = value >> 16 or 65536
            elif off == 4:
                s.execctrl = value
            elif off == 8:
                s.shiftctrl = value
                if value & 0x80000000:
                    s.tx.clear()
                    s.rx.clear()
            elif off == 20:
                s.mapping = value
            elif off != 16:
                raise ValueError(f"Unsupported machine write {addr:x}")
        else:
            raise ValueError(f"Unsupported write {addr:x}")
        self.run(self.gap)

    def read(self, addr):
        i, off = divmod(addr-CLK0, 24)
        if addr == CTRL:
            value = self.enable
        elif addr == FDEBUG:
            value = self.debug
        elif addr == FLEVEL:
            value = sum((len(s.tx) + 16*len(s.rx)) << (8*j) for j,s in enumerate(self.sm))
        elif addr in (RX0, RX0+4):
            value = self.sm[(addr-RX0)//4].rx.pop(0)
        elif addr in (IRQ, OUT, OE):
            value = {IRQ:self.irq, OUT:self.out, OE:self.oe}[addr]
        elif i in (0, 1):
            s = self.sm[i]
            pending = bool(s.slot and s.slot.blocked and (s.slot.forced or self.rule.report_child))
            instruction = self.mem[s.pc] if self.rule.read_program or not s.slot else s.slot.word
            value = {0:s.divider << 16 & MASK, 4:s.execctrl | (int(pending) << 31),
                     8:s.shiftctrl, 12:s.pc, 16:instruction, 20:s.mapping}[off]
        else:
            raise ValueError(f"Unsupported read {addr:x}")
        self.step()
        return value
