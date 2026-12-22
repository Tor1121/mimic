"""Follow asynchronous reset assertion from the input to each storage cell in a flat SDF."""
import argparse
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re


def decimal_ps(delay):
    return 10 * ((delay + 5) // 10)


def arrivals(netlist, sdf, corner, *, round_cell=decimal_ps):
    """Return Q name, delay in ps, delay with cell rounding and driving cell count."""
    side = {"fast": 0, "slow": 2}[corner]
    if "(TIMESCALE 1ns)" not in sdf:
        raise ValueError("Expected 1 ns units")

    def ps(triplet):
        values = triplet.strip("()").split(":")
        if len(values) != 3 or not re.fullmatch(r"[0-9]+[.][0-9]{3}", values[side]):
            raise ValueError(f"Missing or imprecise delay {triplet}")
        return int(values[side].replace(".", ""))

    def add(table, port, value):
        if port in table:
            raise ValueError(f"Duplicate entry for {port}")
        table[port] = value

    cells, state = {}, []
    for kind, name, text in re.findall(r"^\s*(sg13\w+)\s+(\S+)\s+\(([^;]+)\);", netlist, re.M):
        name = name.lstrip("\\")
        pins = {k: v.strip().lstrip("\\") for k, v in re.findall(r"[.](\w+)\(([^)]+)\)", text)}
        add(cells, name, (kind, pins))
        if "Q" in pins:
            if "RESET_B" not in pins:
                raise ValueError("Storage without reset " + name)
            state.append((name, pins["Q"]))
    if not state or len(state) != netlist.count(".Q("):
        raise ValueError("Missing state")

    wires, arcs = {}, {}
    for line in sdf.splitlines():
        if line.startswith("    (INTERCONNECT "):
            _, src, dst, *delays = line.replace("\\", "").split()
            if dst.endswith((".A", ".RESET_B")):
                if len(delays) not in (1, 2):
                    raise ValueError(f"Unexpected wire delay at {dst}")
                add(wires, dst, (src, delays[-1]))
        elif line.startswith("  (INSTANCE "):
            instance = line.split()[1].rstrip(")").replace("\\", "")
        elif line.startswith("    (IOPATH "):
            parts = line.split()
            if parts[1:3] in (["A", "X"], ["RESET_B", "Q"]):
                add(arcs, instance + "." + parts[2], (parts[1], parts[4]))
    if {k for k in wires if k.endswith(".RESET_B")} != {n + ".RESET_B" for n, _ in state}:
        raise ValueError("SDF reset pins differ from netlist")

    # A falling edge at the pad goes through the synchronizer's asynchronous
    # clear, then through non-inverting buffers and delay cells. Compare the
    # SDF source and destination against the actual net at every hop.
    def visit(name):
        dest = name + ".RESET_B"
        seen = set()
        raw = rounded = depth = 0
        while dest not in seen:
            seen.add(dest)
            inst, pin = dest.rsplit(".", 1)
            net = cells[inst][1][pin]
            signal, flight = wires[dest]
            raw += ps(flight)
            rounded += ps(flight)
            if signal == "rst_n":
                if net != signal:
                    raise ValueError("Wrong reset root")
                return raw, rounded, depth
            source, output = signal.rsplit(".", 1)
            kind, pins = cells[source]
            start, delay = arcs[signal]
            is_buffer = kind.startswith(("sg13cmos5l_buf_", "sg13cmos5l_dlygate"))
            if (net != pins[output] or
                    not (is_buffer and (start, output) == ("A", "X") or
                         kind.startswith("sg13cmos5l_dfrbpq_") and (start, output) == ("RESET_B", "Q"))):
                raise ValueError("Unexpected reset driver " + signal)
            raw += ps(delay)
            rounded += round_cell(ps(delay))
            depth += 1
            dest = source + "." + start
        raise ValueError("Cycle in reset path")

    try:
        return [(q, *visit(n)) for n, q in state]
    except KeyError as missing:
        raise ValueError(f"Missing cell, pin or arc {missing}") from missing


def inspect(netlist, timing, corner):
    def read(f):
        return gzip.decompress(f.read_bytes()) if f.suffix == ".gz" else f.read_bytes()

    nl, sdf = read(netlist), read(timing)
    state = arrivals(nl.decode(), sdf.decode(), corner)
    if len(state) != 5534:
        raise ValueError("Different chip")
    late = [(i, q) for i, (q, _, rounded, _) in enumerate(state) if rounded > 10416]
    groups = Counter()
    for _, q in late:
        word = re.match(r"u_core[.]g_sm\[(\d+)\][.]g_word\[(\d+)\]", q)
        groups[f"machine {word[1]} word {word[2]}" if word else q] += 1
    return dict(corner=corner, nl_sha256=sha256(nl).hexdigest(), sdf_sha256=sha256(sdf).hexdigest(),
                registers=len(state), last_ps=max(raw for _, raw, _, _ in state),
                last_rounded_ps=max(rounded for _, _, rounded, _ in state),
                mrx_ps=max(raw for q, raw, _, _ in state if ".u_mrx." in q),
                max_cells=max(depth for _, _, _, depth in state),
                late_raw=sum(raw > 10416 for _, raw, _, _ in state),
                late_rounded=[i for i, _ in late], late_locations=dict(sorted(groups.items())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("netlist", type=Path)
    parser.add_argument("sdf", type=Path)
    parser.add_argument("corner", choices=("slow", "fast"))
    args = parser.parse_args()
    print(json.dumps(inspect(args.netlist, args.sdf, args.corner), indent=2))
