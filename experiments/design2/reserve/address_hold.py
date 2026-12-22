"""Explain why a delay can reduce hold slack at a memory address input."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

if __package__:
    from . import choose
else:
    import choose


def table(lib):
    """Read only the rising hold arc for address inputs in the specified SRAM."""
    text = lib.decode()
    template = text.split("lu_table_template(SIG2SRAM_constraint_template) {")[1].split("}")[0]
    if re.findall(r"variable_\d+\s*:\s*(\w+)", template) != [
            "related_pin_transition", "constrained_pin_transition"]:
        raise ValueError("Wrong hold axes")
    bus = text.split("bus(A_ADDR) {")[1].split("\n}")[0]
    _, arc = re.split(r"timing_type\s*:\s*hold_rising;", bus)
    if not re.search(r'related_pin\s*:\s*"A_CLK"', arc):
        raise ValueError("Unexpected related pin")
    spec = arc.split('rise_constraint("SIG2SRAM_constraint_template") {')[1].split("}")[0]
    x, y, *values = ([float(v) for v in row.split(",")] for row in re.findall(r'"([^"]+)"', spec))
    if (len(x) != len(values) or any(len(row) != len(y) for row in values)
            or x != sorted(set(x)) or y != sorted(set(y))):
        raise ValueError("Bad address hold table")
    return x, y, values


def interpolate(data, clock, signal):
    x, y, values = data

    def interval(points, t):
        for i, (left, right) in enumerate(zip(points, points[1:])):
            if left <= t <= right:
                return i, (t - left) / (right - left)
        raise ValueError("Would need to extrapolate beyond the library")

    i, w = interval(x, clock)
    j, v = interval(y, signal)

    def row(k):
        return (1 - v) * values[k][j] + v * values[k][j + 1]

    return (1 - w) * row(i) + w * row(i + 1)


def path(report, pin):
    block, = (s for s in report.split("Startpoint: ")[1:]
              if " " + pin + " (" in s.partition("data arrival time")[0])
    if "Path Type: min" not in block:
        raise ValueError("Need a hold path")
    lines = [s.split() for s in block.splitlines()]

    def at(name):
        row, = (r for r in lines if len(r) >= 6 and r[-2] == name)
        if row[-3] != "^":
            raise ValueError(f"Expected a rising edge on {name}")
        return float(row[-6]), float(row[-4])

    def field(suffix):
        return [list(map(float, r[:-len(suffix.split())])) for r in lines
                if r and " ".join(r).endswith(suffix)]

    clk_slew, clk = at(pin.rsplit("/", 1)[0] + "/A_CLK")
    data_slew, data = at(pin)
    [margin, _], = field("clock uncertainty")
    [correction, _], = field("clock reconvergence pessimism")
    [hold, total], = field("library hold time")
    [required], [repeated] = field("data required time")
    [arrival], [negative] = field("data arrival time")
    [slack], = field("slack (MET)")
    if (max(abs(required - total), abs(required - repeated), abs(data - arrival), abs(data + negative),
            abs(clk + margin + correction + hold - required), abs(arrival - required - slack)) > .000003):
        raise ValueError("Slack does not follow from the source report")
    return dict(source=block.split()[0], data_slew_ns=data_slew, clock_slew_ns=clk_slew,
                arrival_ns=arrival, clock_ns=clk, uncertainty_ns=margin, correction_ns=correction,
                library_hold_ns=hold, required_ns=required, slack_ns=slack)


def check(data, row):
    hold = interpolate(data, row["clock_slew_ns"], row["data_slew_ns"])
    if abs(hold - row["library_hold_ns"]) > .000003:
        raise ValueError("Interpolated memory hold disagrees with the timing report")
    return round(hold, 9)


def inspect(first, second, liberty):
    saved = json.loads(Path(__file__).with_name("paths-48.json").read_bytes())
    pin = saved["after"]["worst_hold"]["pin"]
    if not pin.endswith("/A_ADDR[6]"):
        raise ValueError("Different limiting pin")
    lib = liberty.read_bytes()
    data = table(lib)
    result = dict(pin=pin, library_sha256=sha256(lib).hexdigest())
    for key, sta in (("before", first), ("after", second)):
        report = choose.read(sta / choose.FAST / "min.rpt")
        if sha256(report).hexdigest() != saved[key]["report_hashes"][0]:
            raise ValueError("Different timing report")
        row = path(report.decode(), pin)
        row["interpolated_ns"] = check(data, row)
        result[key] = row
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ordinary", type=Path)
    parser.add_argument("extra", type=Path)
    parser.add_argument("liberty", type=Path, help="fast SRAM library")
    args = parser.parse_args()
    print(json.dumps(inspect(args.ordinary, args.extra, args.liberty), indent=2))
