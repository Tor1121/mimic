"""Use the exact instruction words and the driver's two configurations."""
from pathlib import Path
from addresses import program, configuration


def write():
    prog = program()
    assert len(prog.instructions) == 10 and (prog.wrap_target, prog.wrap) == (0, 7)
    assert prog.public == {"ready": 1, "full": 8, "excess": 9}
    rom = sum(op << (16 * k) for k, op in enumerate(prog.instructions))
    lines = [f"localparam ROM = 512'h{rom:0128x};"]
    a, b = (vars(configuration(prog, joined)) for joined in (False, True))
    for name in a:
        bits = 24 if name == "wdt_limit" else 32
        v = f"{bits}'h{a[name]:x}"
        if b[name] != a[name]:
            v = f"joined ? {bits}'h{b[name]:x} : " + v
        lines.append(f"wire [{bits-1}:0] {name.upper()} = {v};")
    Path("program.vh").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    write()
