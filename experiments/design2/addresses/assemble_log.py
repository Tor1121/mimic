"""Compare instructions, entry points and wrap with a second assembler."""
from pathlib import Path
import re
import subprocess
import sys

from addresses import program


def check(executable):
    source = Path(__file__).with_name("observe.pio")
    header = subprocess.check_output([executable, "-o", "c-sdk", source], text=True)
    words = re.findall(r"^\s*(0x[0-9a-f]+),", header, re.M)
    p = program()
    assert [int(v, 16) for v in words] == list(p.instructions)
    for item in ("wrap", "wrap_target"):
        assert f"#define observe_{item} {getattr(p, item)}\n" in header
    for name, n in p.public.items():
        assert f"#define observe_offset_{name} {n}u\n" in header
    print("Agreed on", len(words), "instructions and", len(p.public), "labels")


if __name__ == "__main__":
    check(sys.argv[1])
