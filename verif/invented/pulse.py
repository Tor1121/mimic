"""Candidate for test_bench.py only: after each low pulse on A, pull B low for ten clocks."""
from mimic.asm import assemble_one
from mimic.host import SMConfig

PULSE = """.program pulse
.wrap_target
    wait 0 gpio 0
    wait 1 gpio 0
    set pindirs, 1 [9]
    set pindirs, 0
.wrap
"""


def setup(desk):
    host, program = desk.host, assemble_one(PULSE)
    host.load_program(program, 0)
    host.sm_init(0, SMConfig.for_program(program).set_set_pins(1, 1))
    host.set_enabled(1)


def serve(desk):
    pass
