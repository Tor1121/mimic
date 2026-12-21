"""Check the four startup transcripts against a particular routed netlist."""
import argparse
import hashlib
import json
from pathlib import Path
import re


def edges(pad):
    value = "x" if pad == "z" else pad
    for i in (1, 2, *range(96, 103)):
        for level in (1, 0):
            half = i * 2 - level
            n0 = value if half >= 196 else "0"
            n1 = value if i >= 99 else "0"
            prev = value if i >= 100 else "0"
            yield (f"edge {i} {level} {half * 10417} pad={pad} line={value} "
                   f"rst={int(i >= 98)} n0={n0} n1={n1} prev={prev} seen={prev} frame=0")


def audit(text, layout):
    lines = text.splitlines()
    nets = [s for s in lines if s.startswith("Netlist ")]
    if nets != ["Netlist " + layout["nl_sha256"]]:
        raise ValueError("Different netlist")
    expected = [s for pad in "z001" for s in edges(pad)]
    if [s for s in lines if s.startswith("edge ")] != expected:
        raise ValueError("Unexpected state during reset release")
    bad = [s for s in lines if s.startswith("FATAL:")]
    lost = re.findall(r"^unknown state bit (\d+)$", text, re.M)
    if (len(bad) != 1 or not bad[0].endswith("state at rise 150 clock 1")
            or len(lost) != 1 or lines.count("CONTROL floating") != 1
            or text.count("cell " + lost[0] + " (") != 1):
        raise ValueError("Missing or extra negative control")
    good = [s for s in lines if s.startswith("PASS ")]
    if good != [f"PASS 48 MHz store reception, pad0={k}, 56422 rises, 5534 bits" for k in (0, 1)]:
        raise ValueError("Expected two complete runs with opposite input levels")
    if not lines.index("CONTROL floating") < lines.index(bad[0]) < lines.index(good[0]):
        raise ValueError("Controls did not run first")
    return dict(request=layout["request"], nl_sha256=layout["nl_sha256"],
                sampled_edges_sha256=hashlib.sha256(("\n".join(expected) + "\n").encode()).hexdigest(),
                rises=[56422, 56422], stored_bits=5534, forced_unknown_at=150)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("layout", type=Path)
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.log.read_text(), json.loads(args.layout.read_bytes())), indent=2))
