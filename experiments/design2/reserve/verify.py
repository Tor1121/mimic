"""Compare every moved connection and the location of each original logic cell."""
from collections import Counter
from pathlib import Path
import re
import sys

if __package__:
    from .choose import read
else:
    from choose import read

ALLOWED = {"sg13cmos5l_buf_2", "sg13cmos5l_dlygate4sd1_1",
           "sg13cmos5l_dlygate4sd2_1", "sg13cmos5l_dlygate4sd3_1"}
DIODE = "sg13cmos5l_antennanp"


def components(data):
    match = re.search(r"^COMPONENTS (\d+) ;(.*?)^END COMPONENTS", data, re.M | re.S)
    if not match:
        raise ValueError("Missing components")
    placed = {}
    for entry in match[2].split(";"):
        if not entry.strip():
            continue
        tag, name, kind, *_ = entry.split()
        at = re.search(r"\+ (FIXED|PLACED) \( (\d+) (\d+) \) (\S+)", entry)
        if tag != "-" or not at or name in placed:
            raise ValueError(f"Expected one placed component for {name}")
        placed[name] = (kind, *at.groups())
    if len(placed) != int(match[1]):
        raise ValueError("Wrong number of components")
    return {k: v for k, v in placed.items()
            if v[0] != DIODE and not v[0].startswith(("sg13cmos5l_fill_", "sg13cmos5l_decap_"))}


def check_placement(before, after):
    old, new = components(before), components(after)
    for name, location in old.items():
        if location != new.get(name):
            raise ValueError(f"Changed cell or placement at {name}")
    extra = Counter(new[name][0] for name in new.keys() - old.keys())
    if not extra or extra.keys() - ALLOWED:
        raise ValueError("Unexpected layout additions")
    return len(old), extra


def ports(instance, signals):
    for port, net in signals.items():
        net = net.replace("\\", "")
        if net.startswith("{") and net.endswith("}"):
            bits = [name.strip() for name in net[1:-1].split(",")]
            for index, signal in enumerate(reversed(bits)):
                yield f"{instance}/{port}[{index}]", signal
        else:
            yield f"{instance}/{port}", net


def logic(rows):
    result = {}
    for name, kind, pins in rows:
        if kind == DIODE:
            continue
        if kind.startswith(("sg13cmos5l_fill_", "sg13cmos5l_decap_")):
            if pins:
                raise ValueError("Unexpected signal on a filler")
            continue
        key = name.replace(chr(92), "")
        if key in result:
            raise ValueError(f"Ambiguous instance {key}")
        result[key] = (kind, pins)
    return result


def check_pins(before, after, selected):
    # Ignoring a new buffer amounts to replacing its output net by its
    # input. Handle a series pair, and reject loops and dangling branches.
    old, new = logic(before), logic(after)
    links = {}
    added = Counter()
    for name in new.keys() - old.keys():
        kind, signals = new[name]
        if kind not in ALLOWED or set(signals) != {"A", "X"}:
            raise ValueError(f"Unexpected new cell {name}")
        output = signals["X"].replace("\\", "")
        if not output or output in links:
            raise ValueError("Empty or repeated output")
        links[output] = signals["A"].replace("\\", "")
        added[kind] += 1

    used, delayed = set(), set()
    for name, (kind, signals) in old.items():
        if name not in new or new[name][0] != kind:
            raise ValueError(f"Lost or resized {name}")
        want = dict(ports(name, signals))
        got = dict(ports(name, new[name][1]))
        if want.keys() != got.keys():
            raise ValueError(f"Changed ports on {name}")
        for pin, signal in got.items():
            chain = set()
            while signal in links:
                if signal in chain:
                    raise ValueError("Delay loop")
                chain.add(signal)
                signal = links[signal]
            if signal != want[pin]:
                raise ValueError(f"Wrong original net on {pin}")
            if chain:
                used.update(chain)
                delayed.add(pin)
    if set(links) != used or delayed != set(selected):
        raise ValueError("Not every branch is loaded by exactly the selected pins")
    return len(old), added


def verify(work, final, cells):
    selected = dict(line.split() for line in (work / "reserve-pins.txt").read_text().splitlines())

    def text(root, key):
        file, = (root / key).iterdir()
        return read(Path(str(file).removesuffix(".gz"))).decode()

    def views(key):
        return [text(root, key) for root in (work / "inputs", final)]

    placed, extra = check_placement(*views("def"))
    connected, buffers = check_pins(*(cells(data) for data in views("nl")), selected)
    if placed != connected or extra != buffers:
        raise ValueError("DEF and netlist disagree on added cells")
    return dict(positions_checked=placed, original_cells_checked=connected,
                pins_checked=len(selected), added=dict(sorted(extra.items())))


if __name__ == "__main__":
    import json
    root, layout = map(Path, sys.argv[1:])
    sys.path.insert(0, str(root / "verif/layout"))
    from electrical import cells
    print(json.dumps(verify(root, layout / "final", cells), indent=2))
