"""The converter for second tries: what a clock of the chip samples from a recording.

pads5.receive refuses a recording when two edges fall on the same clock, a
spike of noise shorter than one clock. A real pin that is sampled once a clock
does not see such a spike, so it is left out here. All other edges are the same.
"""
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory


def receive(binary, recording, hz):
    with TemporaryDirectory() as directory:
        vcd, pulses = Path(directory) / "input.vcd", Path(directory) / "input.ook"
        subprocess.run([binary, "-c", "0", "-R", "0", "-F", "null", "-w", vcd, "-w", pulses, "-r", recording],
                       check=True, capture_output=True)
        rate = int(re.search(r"^;samplerate (\d+) Hz$", pulses.read_text(), re.M)[1])
        lines = vcd.read_text().splitlines()
    scale = (1_000_000 if rate <= 500_000 else 10_000_000) // rate
    levels, level = bytearray(), 0

    def hold(sample):
        levels.extend(bytes([level]) * ((2 * sample * hz + rate) // (2 * rate) - len(levels)))
    for line in lines:
        if line.startswith("#") and "'" in line and not line.startswith("#0 0/"):
            hold(int(line.split()[0][1:]) // scale)
            level ^= 1
    hold(recording.stat().st_size // (4 if recording.suffix == ".cs16" else 2))
    return bytes(levels)
