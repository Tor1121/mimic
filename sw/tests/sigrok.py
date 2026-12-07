"""Run sigrok's protocol decoders over waveforms from the model.

sigrok (https://sigrok.org) is the open-source logic analyser software; its
decoders (libsigrokdecode) were written by other people, for real captures
from real hardware, with no knowledge of this chip. `sigrok-cli` must be
installed (Debian and Ubuntu: `apt install sigrok-cli`); the tests that use
this module are skipped without it."""
import os
import shutil
import subprocess
import tempfile

HAVE = shutil.which("sigrok-cli") is not None


def pack(*waves):
    """Several waves (lists of 0/1, one sample a clock) as one list of
    numbers: wave k is sigrok channel k."""
    return [sum(w[i] << k for k, w in enumerate(waves)) for i in range(min(map(len, waves)))]


def decode(samples, rate, decoders, annotations=None, channels=None, idle=0, lead=0, repeat=1):
    """Give `samples` (channel k = bit k, at most eight channels) to
    sigrok-cli at `rate` samples a second, with `-P decoders` and
    `-A annotations`, and return the text after "name: " of every line it
    prints. `idle` is the level of every channel before the recording
    began; `lead` samples of it are put in front (some decoders want to see
    a line at rest first). `repeat`: every sample is given that many times
    and the rate multiplied, as an instrument sampling faster than the
    chip's clock would see it (a few decoders need more than four samples a
    bit)."""
    n = channels or max(1, max(samples).bit_length())
    with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f:
        f.write(bytes(v for x in [idle] * lead + list(samples) for v in [x] * repeat))
        name = f.name
    cmd = ["sigrok-cli", "-I", "binary:numchannels=%d:samplerate=%d" % (n, rate * repeat), "-i", name, "-P", decoders]
    if annotations:
        cmd += ["-A", annotations]
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}   # sigrok embeds its own Python
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=300)
    finally:
        os.unlink(name)
    assert r.returncode == 0 and "Traceback" not in r.stderr, r.stderr[-2000:]
    return [line.split(": ", 1)[1] for line in r.stdout.splitlines() if ": " in line]
