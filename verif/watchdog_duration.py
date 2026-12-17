"""Longest exact timeout. From sw after building verif/replay, run

    PYTHONPATH=../verif/replay:. python3 -m pytest -q -p recorder ../verif/watchdog_duration.py

Both machines reach the end of the 24-bit counter together. One
input arrives on that very tick. Only the other machine times out.
"""
from mimic import regs as R
from mimic.asm import assemble_one
from mimic.host import SMConfig
from mimic.sim import Sim


def check_timeout(ticks):
    prog = assemble_one("""
.program last_tick
    wait 1 pin 0
public ready:
    set pins, 1
    jmp stop
public late:
    set pins, 2
stop:
    jmp stop
""")
    chip = Sim()
    host = chip.host
    chip.bus.write(R.INPUT_SYNC_BYPASS, 3)
    host.load_program(prog, [0, 1])
    for sm in (0, 1):
        cfg = SMConfig.for_program(prog).set_in_pins(sm).set_set_pins(8 + 2 * sm, 2)
        cfg.set_watchdog_ticks(prog.public["late"], ticks)
        host.sm_init(sm, cfg)
    host.set_enabled(3)

    # Step directly to keep the replay, without retaining a 16M-sample trace.
    step = chip.model.step
    a, b = chip.model.sm[:2]
    for tick in range(1, ticks):
        step(0)
        assert a.wdt_cnt == b.wdt_cnt == tick
    step(2)
    assert (a.pc, b.pc) == (prog.public["late"], prog.public["ready"])
    assert a.wdt_cnt == b.wdt_cnt == 0
    step(0)
    assert (chip.model.pads_out >> 8) & 15 == (2 | (1 << 2))
    assert (chip.bus.read(R.INTR) >> 12) & 3 == 1


def test_last_tick():
    check_timeout(1 << 24)
