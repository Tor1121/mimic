"""Match every flagged pin to an unused output in this precise netlist."""
from decimal import Decimal
import re

from corners import unused


def disconnected(report, netlist, constraints):
    """Only the unused wrapper input and the unloaded clock-tree outputs qualify."""
    group = "min capacitance"
    if report.count(group) != 1:
        raise ValueError("Expected exactly one minimum capacitance section")
    prefix, section = report.split(group)
    if "(VIOLATED)" in prefix or "No paths found." not in prefix:
        raise ValueError("Unresolved violations before the capacitance section")
    lines = [s.strip() for s in section.splitlines() if s.strip()]
    if lines[0].split() != ["Pin", "Limit", "Cap", "Slack"] or set(lines[1]) != {"-"}:
        raise ValueError("Unexpected minimum capacitance table")
    names = []
    for line in lines[2:]:
        pin, limit, value, slack, verdict = line.split()
        if (verdict != "(VIOLATED)" or Decimal(limit) != Decimal("0.001")
                or Decimal(value) != 0 or Decimal(slack) != -Decimal(limit)):
            raise ValueError(f"Unexpected load or limit on {pin}")
        names.append(pin)
    if report.count("(VIOLATED)") != len(names):
        raise ValueError("Not all violations are accounted for")
    driver, = re.findall(r"^set_driving_cell .*\[get_ports \{ena\}\]$", constraints, re.M)
    if "-lib_cell sg13cmos5l_buf_4 -pin {X}" not in driver:
        raise ValueError("Unexpected external driver on the unused input")
    return unused(netlist, names)


def minimum_pulse(report):
    """Check the shortest margin reported by the timing tool, in ns."""
    if report.count("Check: sequential_clock_pulse_width") != 1 or "VIOLATED" in report:
        raise ValueError("No unique passing pulse-width check")
    needed, edge = re.findall(r"^\s*([\d.]+)\s+required pulse width \((high|low)\)$", report, re.M)[0]
    actual, = re.findall(r"^\s*([\d.]+)\s+actual pulse width$", report, re.M)
    slack, = re.findall(r"^\s*([\d.]+)\s+slack \(MET\)$", report, re.M)
    if abs(Decimal(actual) - Decimal(needed) - Decimal(slack)) > Decimal("0.00001"):
        raise ValueError("Inconsistent pulse-width report")
    return edge, float(slack)
