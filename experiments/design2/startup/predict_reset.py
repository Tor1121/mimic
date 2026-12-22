"""Check the cold-start observations using the netlist and its actual annotated paths."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path

if __package__:
    from . import reset_edge, reset_paths, two_resets
else:
    import reset_edge
    import reset_paths
    import two_resets


HERE = Path(__file__).resolve().parent


def calculate(netlist, sdf, corner):
    # Roll up both predictions over exactly the same paths. The first
    # wire is already low when the simulator installs the annotation.
    pin, flight = reset_edge.source(sdf, corner)
    ordinary = reset_paths.arrivals(netlist, sdf, corner)
    simulated = reset_paths.arrivals(netlist, sdf, corner, round_cell=two_resets.cell_ps)
    adjusted = sum(x[2] != y[2] for x, y in zip(ordinary, simulated, strict=True))
    result = dict(nl_sha256=sha256(netlist.encode()).hexdigest(), sdf_sha256=sha256(sdf.encode()).hexdigest(),
                  corner=corner, pin=pin, wire_ps=flight, rounded_differently=adjusted)
    for name, start, first in [("initial", 0, 0), ("later", 200000, flight)]:
        delays = [s[2] - flight + first for s in simulated]
        late = [i for i, t in enumerate(delays) if t > 10416]
        expected = [f"INPUT {start} {first}"] + [f"SINK {i} {t}" for i, t in enumerate(delays)]
        expected.append(f"ALL {len(delays)}")
        result[name] = dict(start_ps=start, first_ps=first, last_ps=max(delays),
                            late=len(late), sinks=len(delays),
                            trace_sha256=sha256(("\n".join(expected) + "\n").encode()).hexdigest())
        if name == "initial":
            result["first_late"] = late[:12]
    return result


def compare(record, timed, repeated=None):
    for k in ("nl_sha256", "sdf_sha256"):
        if record[k] != timed[k]:
            raise ValueError("Different physical build")
    early = record["initial"]
    observed = timed["reset"]
    if (record["corner"] != timed["timing"]["corner"] or early["sinks"] != timed["state"]
            or observed["late"] != early["late"] or early["late"] != observed["unknown"]
            or early["last_ps"] != observed["reset_ps"] or record["first_late"] != observed["early_bits"]):
        raise ValueError("Different reset observation in the packet test")
    if repeated is not None:
        for k, value in record.items():
            if k != "first_late" and repeated[k] != value:
                raise ValueError("Different assertion trace for " + k)


def read(path):
    return (gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()).decode()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("netlist", type=Path)
    p.add_argument("sdf", type=Path)
    p.add_argument("corner", choices=["fast", "slow"])
    args = p.parse_args()
    result = calculate(read(args.netlist), read(args.sdf), args.corner)
    packets = json.loads((HERE / "timed-receipts.json").read_bytes())
    pair = json.loads((HERE / "two-resets.json").read_bytes())
    chosen, = [entry for entry in packets if entry["sdf_sha256"] == result["sdf_sha256"]]
    second = pair[args.corner]
    compare(result, chosen, second if second["nl_sha256"] == result["nl_sha256"] else None)
    print(json.dumps(result, sort_keys=True, indent=2))
