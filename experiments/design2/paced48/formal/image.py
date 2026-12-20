"""Assemble the program and use the driver's real register values in the proof."""
from pathlib import Path

from mimic.sim import Sim
from paced import Paced48


def generate():
    host = Sim().host
    init, load = host.sm_init, host.load_program
    cfg, programs = {}, {}

    def configuration(index, value, *args):
        cfg[index] = vars(value)
        init(index, value, *args)

    def program(value, index):
        programs[index] = value
        load(value, index)

    host.sm_init, host.load_program = configuration, program
    Paced48(host, 4, pulse_ticks=None)
    assert set(cfg) == set(programs) == {1, 3}
    lines = []
    for index, name in [(1, "MARK"), (3, "TX")]:
        words = programs[index].instructions
        image = sum(word << (16 * k) for k, word in enumerate(words))
        lines.append(f"localparam {name}_ROM = 512'h{image:0128x};")
        for field, value in cfg[index].items():
            width = 24 if field == "wdt_limit" else 32
            lines.append(f"localparam {name}_{field.upper()} = {width}'h{value:x};")
    Path("image.vh").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    generate()
