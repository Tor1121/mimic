"""The two programs and settings passed to sm_init at 32 clocks per bit."""
from pathlib import Path
from twolines import programs, settings


def write():
    lines = []
    for index, key in enumerate(["second_crc", "second_bytes"]):
        prog = programs()[key]
        selected = settings(prog, 5, 1, capture=index == 1)
        n = "BYTE" if index else "SUM"
        assert prog.public == {"start": 3, "end": 0}
        image = sum(w << (16 * k) for k, w in enumerate(prog.instructions))
        lines.append(f"localparam {n}_ROM = 512'h{image:0128x};")
        for k, val in vars(selected).items():
            width = 24 if k == "wdt_limit" else 32
            lines.append(f"localparam {n}_{k.upper()} = {width}'h{val:x};")
    Path("line.vh").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    write()
