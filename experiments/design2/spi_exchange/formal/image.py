"""Read the installed program. Generate the independent step description."""
from pathlib import Path

from burst import program, configuration
from steps import generate


def write():
    prog = program()
    assert len(prog.instructions) == 27
    assert prog.public == {"check": 16, "overflow": 23, "finished": 24}
    body = sum(op << (16 * k) for k, op in enumerate(prog.instructions))
    lines = [f"localparam ROM = 512'h{body:0128x};"]
    cfg = configuration(prog, 0, 3)
    for name, val in vars(cfg).items():
        width = 24 if name == "wdt_limit" else 32
        lines.append(f"localparam {name.upper()} = {width}'h{val:x};")
    Path("program.vh").write_text("\n".join(lines) + "\n")
    Path("steps.vh").write_text(generate())


if __name__ == "__main__":
    write()
