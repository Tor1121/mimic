"""Host-assisted TAP targets. Only the selected instruction and data
registers are implemented. Service once per clock high time, including
the store access at capture/update. Inputs TDI, TMS, TCK. Output TDO.
"""
from ..asm import assemble_one
from ..host import SMConfig

PROGRAM = """
.program tap
    wait 1 pin 2
    in pins, 2
    push
    pull
    wait 0 pin 2
    out pins, 1
    out pindirs, 1
"""

# Next state with TMS low, then TMS high.
PATH = {
    "reset": ("idle", "reset"), "idle": ("idle", "selectDR"),
    "selectDR": ("captureDR", "selectIR"), "selectIR": ("captureIR", "reset"),
}
for reg in ("IR", "DR"):
    PATH.update({
        "capture"+reg: ("shift"+reg, "exit1"+reg),
        "shift"+reg: ("shift"+reg, "exit1"+reg),
        "exit1"+reg: ("pause"+reg, "update"+reg),
        "pause"+reg: ("pause"+reg, "exit2"+reg),
        "exit2"+reg: ("shift"+reg, "update"+reg),
        "update"+reg: ("idle", "selectDR"),
    })


class ScanTarget:
    def __init__(self, host, name):
        self.host = host
        self.dual = name == "STM32 JTAG-DP"
        self.state, self.instruction = "reset", None
        # Simulated IDCODE, or one writable EJTAG CONTROL field.
        host.store_write(0, [0x3ba00477 if self.dual else 0], wide=True)
        p = assemble_one(PROGRAM)
        host.load_program(p, 0)
        c = SMConfig.for_program(p)
        c.set_in_pins(0).set_out_pins(3, 1)
        c.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
        host.sm_init(0, c)
        host.set_enabled(1)

    def poll(self):
        if self.host.rx_empty(0):
            return
        pins = self.host.get(0)
        state = self.state
        if state == "captureIR":
            self.shift, self.width = (0x11, 9) if self.dual else (1, 5)
        elif state == "captureDR":
            if self.instruction == (0x1fe if self.dual else 10):
                self.shift, = self.host.store_read(0, 1, wide=True)
                self.width = 33 if self.dual else 32
            else:
                self.shift, self.width = 0, 2 if self.dual else 1
        elif state.startswith("shift"):
            self.shift = self.shift >> 1 | (pins & 1) << (self.width-1)
        elif state == "updateIR":
            self.instruction = self.shift
        elif state == "updateDR" and not self.dual and self.instruction == 10:
            self.host.store_write(0, [self.shift & (1 << 15)], wide=True)
        self.state = PATH[state][pins >> 1]
        if self.state == "reset":
            self.instruction = None
        self.host.put(0, 2 | (self.shift & 1) if self.state.startswith("shift") else 0)
