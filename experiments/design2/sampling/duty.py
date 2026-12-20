"""Check the routed chip at a different fraction of high time per clock."""
from decimal import Decimal
from pathlib import Path
import re
import sys

import sta


def prepare(final, tech, name, percent, work):
    """Change the falling edge only. Keep the full period and all other constraints."""
    if percent not in (45, 50, 55):
        raise ValueError("Use a duty cycle of 45%, 50% or 55%")
    commands = sta.prepare(final, tech, name)
    sdc, = (final / "sdc").glob("*.sdc")
    text = sdc.read_text()
    clock, = re.findall(r"^create_clock .*", text, re.M)
    original = "create_clock -name clk -period 20.8333"
    if clock != original + " [get_ports {clk}]":
        raise ValueError("Unexpected clock declaration")
    fall = Decimal("20.8333") * percent / 100
    waveform = f" -waveform {{0 {fall}}}"
    trial = work / "trial.sdc"
    with trial.open("x") as out:
        out.write(text.replace(original, original + waveform))
    commands = commands.replace(f"read_sdc {{{sdc}}}", "read_sdc trial.sdc")
    for check in ("min_pulse_width", "min_period", "clock_gating_setup", "clock_gating_hold"):
        commands += f"report_check_types -{check} -verbose -digits 9 > {check}.txt\n"
    commands += "report_check_types -violators -digits 9 > violations.txt\n"
    return commands


if __name__ == "__main__":
    output = prepare(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(),
                     sys.argv[3], int(sys.argv[4]), Path.cwd())
    Path("observe.tcl").write_text(output)
