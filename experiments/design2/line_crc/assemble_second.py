"""Check both programs and the watchdog vector with a second assembler."""
from pathlib import Path
import re
import subprocess
import sys

from mimic.asm import assemble


def check(executable):
    src = Path(__file__).with_name("second.pio")
    code = subprocess.check_output([executable, "-o", "c-sdk", src], text=True)
    programs = assemble(src.read_text())
    assert set(programs) == {"second_crc", "second_bytes"}
    for name, prog in programs.items():
        table = code.split(name + "_program_instructions[] = {")[1].split("};")[0]
        words = [int(x, 16) for x in re.findall(r"^\s*(0x[0-9a-f]+),", table, re.M)]
        assert words == list(prog.instructions)
        for key in ("wrap_target", "wrap"):
            assert f"#define {name}_{key} {getattr(prog, key)}\n" in code
        for label, pos in prog.public.items():
            assert f"#define {name}_offset_{label} {pos}u\n" in code
        print(name, len(words), "words", prog.wrap_target, prog.wrap, prog.public)


if __name__ == "__main__":
    check(sys.argv[1])
