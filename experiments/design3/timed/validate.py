# SPDX-License-Identifier: Apache-2.0
"""Checks in addition to the archived package and annotation monitors."""
from collections import Counter
from hashlib import file_digest
import re

COUNT = {"c2": 5724, "d2": 5726, "e1": 5742}
LATCHES = 2963
COMMANDS = "a37ea9fe262b9fa8312361808808a18f9f77c35eb08ce3b210ccd195fb2c134a"
RAM = "RM_IHPSG13_1P_1024x16_c2_bm_bist"
COMB = set("""
a21o a21oi a221oi a22oi and2 and3 and4 antennanp buf decap dlygate4sd1
dlygate4sd2 dlygate4sd3 ebufn einvn fill inv mux2 mux4 nand2 nand2b nand3
nand3b nand4 nor2 nor2b nor3 nor4 o21ai or2 or3 or4 tiehi tielo xnor2 xor2
""".split())


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


def workload(path):
    widths = Counter(re.findall(rb"^spi\((\d+),", path.read_bytes(), re.M))
    require(widths == {b"24": 50, b"40": 193}, "Unexpected count or width of SPI commands")
    require(digest(path) == COMMANDS, "Changed commands, masks or frame levels")


def coverage(net, header, count):
    """Count storage independently and check both sides of every monitor tap."""
    selected, gates, memory = [], [], []
    kinds = Counter()
    # prepare.py has already mapped escaped instance identifiers to flat names.
    instances = re.finditer(r"^\s*(\w+)\s+(\w+)\s*\(([^;]*)\);", net, re.M)
    for match in instances:
        kind, name, ports = match.groups()
        if kind == "module":
            continue
        if kind == RAM:
            memory.append(name)
            continue
        cell = re.fullmatch(r"sg13cmos5l_([a-z0-9]+)(?:_\d+)?", kind)
        require(cell, f"Unknown component {kind}")
        family = cell[1]
        if family == "lgcp":
            gates.append(name)
        elif family in ("dfrbpq", "dlhrq"):
            for pin in ("RESET_B", "Q"):
                require(len(re.findall(r"\."+pin+r"\s*\(\s*[^\s)]+", ports)) == 1,
                        f"Missing or repeated {name}.{pin}")
            selected.append(name)
        else:
            require(family in COMB, f"Unclassified cell {kind}")
        kinds[family] += 1
    require(sum(kinds.values()) == len(re.findall(r"^\s*sg13cmos5l_", net, re.M)),
            "Unparsed standard cell")
    require(len(memory) == 1 and len(re.findall(r"^\s*RM_", net, re.M)) == 1, "Expected one SRAM")
    require(len(selected) == len(set(selected)) == count, "Different state count or repeated instance")
    require(kinds["dlhrq"] == LATCHES, "Different latch count")
    require(gates and len(set(selected + gates)) == count + len(gates), "Missing or repeated clock gate")
    for pin, group in [("Q", "saved"), ("RESET_B", "resets")]:
        require(len(re.findall(r"\."+pin+r"\s*\(", net)) == count, f"Extra {pin} pin")
        expected = [f"assign {group}[{i}] = user_project.{n} .{pin};" for i, n in enumerate(selected)]
        actual = [line for line in header.splitlines() if line.startswith("assign " + group)]
        require(header.count(f"wire [{count-1}:0] {group};") == 1 and actual == expected,
                f"Incomplete {group} monitor")
    for pin in ("CLK", "MEN", "REN", "WEN", "ADDR", "DIN", "DOUT"):
        require(header.count(f" = user_project.{memory[0]}.A_{pin};") == 1, f"Missing SRAM {pin}")
    return set(selected + gates)


def warning_plan(path, sequential):
    """The simulator reports unsupported SDF constructs at their opening lines."""
    expected, checked = set(), set()
    current = None
    with path.open() as sdf:
        for number, line in enumerate(sdf, 1):
            stripped = line.lstrip()
            if stripped.startswith("(INSTANCE "):
                current = stripped.split()[1].rstrip(")")
            elif stripped.startswith("(TIMINGCHECK"):
                require(current in sequential and current not in checked, f"Unexpected check at {number}")
                checked.add(current)
                expected.add((number, "TIMINGCHECK"))
            elif stripped.startswith("(COND "):
                expected.add((number, "COND"))
    require(sequential and checked == sequential, "Missing sequential timing checks")
    require(len(expected) > len(checked), "No conditional paths")
    return expected


def diagnostics(path, expected):
    seen = set()
    order = ["AUDIT_DONE", "PROBE", "PROBE", "ARMED", "READOUT", "READOUT",
             "READOUT", "COMPLETE", "DETECTED", "DETECTED", "RECOVERED"]
    events = []
    warning = re.compile(r"SDF WARNING: trial\.sdf:(\d+): (COND|TIMINGCHECK) not supported\.")
    fault = re.compile(r"\b(?:warning|fatal|error)\b", re.I)
    with path.open() as log:
        for line in log:
            if not line.startswith("SDF "):
                tag = line.split(None, 1)
                if tag and tag[0] in order:
                    events.append(tag[0])
            if not fault.search(line):
                continue
            found = warning.fullmatch(line.rstrip())
            require(found, "Unexpected simulator diagnostic " + line[:240])
            key = int(found[1]), found[2]
            require(key in expected and key not in seen, f"Wrong or repeated SDF warning at {key}")
            seen.add(key)
    require(seen == expected, f"Missing {len(expected-seen)} SDF warnings")
    require(events == order, "Unexpected monitor event sequence")


def inspect(work, count, corner, expected, archived):
    import annotation
    import memory

    require((work / "vvp.exit").read_bytes() == b"0\n", "Simulator did not exit normally")
    log = work / "run.log"
    diagnostics(log, expected)
    controls = archived.transcript(log, 8920)
    with log.open() as stream:
        reset = archived.startup(stream)
    require(reset["armed_pins"] == "00000000 00000000 00000000", "Unexpected pin levels before first edge")
    timing = annotation.inspect(work, corner)
    macro = memory.inspect(work, work / "chip.v")
    require(timing["extra_paths"] == 1 and timing["paths_checked"] > count, "Insufficient path readback")
    require(timing["wire_delays"] > timing["zero_wire_delays"], "No nonzero interconnect")
    require(macro["warnings"] == len(expected) ==
            timing["ignored_conditions"] + timing["ignored_check_blocks"], "Warning totals disagree")
    return dict(reset=reset, control_ps=controls, timing=timing, macro=macro, replies=104, commands=243,
                rises=99822, samples=8920, state=count, latches=LATCHES,
                log_sha256=digest(log), paths_sha256=digest(work / "paths.txt"))
