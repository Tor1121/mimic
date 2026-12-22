"""Emit a small module for the Pico. Run from sw with PYTHONPATH=."""
from pathlib import Path
from mimic.asm import assemble
from mimic.drivers.i2c_memory import programs

HERE = Path(__file__).resolve().parent


def assemble_demo():
    code = programs()
    code.update(assemble((HERE / "answer.pio").read_text()))
    for name, file in (("i2c_watch", "i2c_target"), ("i2c_listen", "i2c_clone")):
        code[name] = assemble((HERE.parent / "examples" / (file + ".pio")).read_text())[name]
    return code


if __name__ == "__main__":
    with open("demo_code.py", "w", encoding="ascii") as out:
        print("from mimic.program import Program\ncode = {", file=out)
        for name, program in assemble_demo().items():
            print("    %r: %s," % (name, program.to_source()), file=out)
        print("}", file=out)
