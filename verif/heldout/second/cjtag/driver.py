"""Non-blind second attempt. Configure selection before loading the probe."""
from pathlib import Path


def source(diagnostic=False):
    # The article requires seven. Only the decoder diagnostic uses six.
    probe = Path(__file__).with_name("cjtag.pio").read_text()
    if diagnostic:
        probe = probe.replace(".define SELECT_LAST 6", ".define SELECT_LAST 5")
    original = Path(__file__).resolve().parents[2] / "runs3/cjtag/cjtag.pio"
    marker = ".program cjtag_target"
    target = original.read_text().split(marker)[1]
    return f"{probe}\n{marker}{target}"
