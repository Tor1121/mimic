"""Use the driver's exact assembly and configuration in the pin timing proof."""
from pathlib import Path

from lanes import program, config, PADS


def write():
    prog = program()
    assert prog.public == {"idle": 1} and len(prog.instructions) == 14
    image = sum(word << (k * 16) for k, word in enumerate(prog.instructions))
    result = [f"localparam ROM = 512'h{image:0128x};"]
    cfg = config(prog, PADS, 4)
    assert cfg.pinctrl == (16 << 20) and cfg.clkdiv == 0x10000
    for key, value in vars(cfg).items():
        width = 24 if key == "wdt_limit" else 32
        result.append(f"localparam {key.upper()} = {width}'h{value:x};")
    Path("program.vh").write_text("\n".join(result) + "\n")


if __name__ == "__main__":
    write()
