"""Round five transport only. One active-high, pulled-low wire on pad 0."""
from itertools import groupby, repeat
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory


def nearest(num, den):
    return (2 * num + den) // (2 * den)


def send(path, out, oe, hz):
    """Write all pad-0 pulses from Sim.out and Sim.oe, one sample per clock."""
    if type(hz) is not int or not 1 <= hz <= 48_000_000 or len(out) != len(oe):
        raise ValueError("bad clock or unequal traces")
    levels = ((o & e & 1) for o, e in zip(out, oe))
    tick = edge = 0
    durations = []
    for level, run in groupby(levels):
        tick += sum(1 for _ in run)
        end = nearest(tick * 1_000_000, hz)
        if durations or level:
            if not 1 <= end - edge <= 100_000:
                raise ValueError("run outside .ook resolution or judge limits")
            durations.append(end - edge)
        edge = end
    if not durations or len(durations) % 2 or len(durations) > 2400:
        raise ValueError("need 1..1200 complete mark/space pairs including final low")
    pairs = zip(durations[::2], durations[1::2])
    path.write_text(";pulse data\n;version 1\n;timescale 1us\n" +
                    "".join(f"{mark} {space}\n" for mark, space in pairs) + ";end\n")


def receive(binary, recording, hz):
    """Yield one pad word per clock from the judge's AM detector, decoders off."""
    if type(hz) is not int or not 1 <= hz <= 48_000_000 or recording.suffix not in (".cu8", ".cs8", ".cs16"):
        raise ValueError("expected clock within 1..48000000 Hz and raw IQ")
    with TemporaryDirectory() as directory:
        vcd = Path(directory) / "input.vcd"
        pulses = Path(directory) / "input.ook"
        subprocess.run([binary, "-c", "0", "-R", "0", "-F", "null", "-w", vcd,
                        "-w", pulses, "-r", recording], check=True)
        rates = set(re.findall(r"^;samplerate (\d+) Hz$", pulses.read_text(), re.M))
        rate, = map(int, rates)
        edges = vcd.read_text().splitlines()

    # The pinned VCD exporter multiplies sample positions by an integer
    # quotient. Undo that factor before mapping positions to chip clocks.
    scale = (1_000_000 if rate <= 500_000 else 10_000_000) // rate
    if not scale or "$var wire 1 ' AM $end" not in edges:
        raise ValueError("unsupported VCD")
    level = tick = 0
    for line in edges:
        if not line.startswith("#") or "'" not in line or line.startswith("#0 0/"):
            continue
        stamp, *changes = line.split()
        transition, = (c for c in changes if c.endswith("'"))
        sample, remainder = divmod(int(stamp[1:]), scale)
        end = nearest(sample * hz, rate)
        if remainder or transition != f"{1-level}'" or end < tick or (end == tick and tick):
            raise ValueError("invalid or unresolved AM edge")
        yield from repeat(level, end - tick)
        tick = end
        level ^= 1
    samples, partial = divmod(recording.stat().st_size, 4 if recording.suffix == ".cs16" else 2)
    end = nearest(samples * hz, rate)
    if partial or not tick or level or end < tick:
        raise ValueError("incomplete AM recording")
    yield from repeat(0, end - tick)
