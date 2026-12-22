"""Check every instruction, wrap address and exported label using pioasm."""
from pathlib import Path
import re
import subprocess
import sys

from mimic.asm import assemble


def verify(src, assembler):
    code = subprocess.check_output([assembler, "-o", "c-sdk", src], text=True)
    for name, prog in assemble(src.read_text()).items():
        table = code.split(name + "_program_instructions[] = {")[1].split("};")[0]
        encoded = [int(x, 16) for x in re.findall(r"^\s*(0x[0-9a-f]+),", table, re.M)]
        assert encoded == list(prog.instructions)
        for key in ("wrap_target", "wrap"):
            assert f"#define {name}_{key} {getattr(prog, key)}\n" in code
        for label, pos in prog.public.items():
            assert f"#define {name}_offset_{label} {pos}u\n" in code
        print(name, len(encoded), prog.wrap_target, prog.wrap, prog.public)


if __name__ == "__main__":
    for source in ("relay.pio", "repeat.pio", "periodic.pio", "sof.pio", "retransmit.pio"):
        verify(Path(__file__).with_name(source), sys.argv[1])
