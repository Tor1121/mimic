"""Make either simulator disagree by reading back a new setting."""
import os
import struct
import subprocess


def clock(flags, data):
    # MRX_CLOCK, all pad inputs low, no pad driven.
    return struct.pack("<HHBBIHBxxx", 0, 0, flags, 0x69, data, 0, 0)


def check():
    for setting, answer, different in ((0, 0, None), (2, 0, "candidate"), (2, 2, "frozen")):
        pair = clock(2, setting) + clock(4 | 8, answer)
        run = subprocess.run([os.environ["REPLAY_SIM"]], input=pair, capture_output=True, timeout=10)
        said = run.stdout.decode().strip()
        if different:
            other = 2 - answer
            witness = (f"clock 1: read of 0x69: the Verilog answers 0x{other:08x}, "
                       f"the model answered 0x{answer:08x}")
            if run.returncode != 1 or not said.startswith(different + " replay failed ") or not said.endswith(witness):
                raise ValueError((different, run.returncode, said, run.stderr))
        elif run.returncode or said != "2 clocks identical":
            raise ValueError((run.returncode, said, run.stderr))
        print(said)


if __name__ == "__main__":
    check()
