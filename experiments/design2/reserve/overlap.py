"""Can the extra hold rule used on the frozen chip run unchanged on this layout?"""
import argparse
import hashlib
import json
from pathlib import Path

if __package__:
    from . import choose
else:
    import choose


def check(early, late):
    cases = []
    for reset in (None, 0.400):
        risks = []
        for pin, (hold, cell) in early.items():
            limit = reset if reset and pin.endswith("/RESET_B") else 0.330
            if hold >= limit or hold >= 0.275 or pin not in late:
                continue
            setup, other = late[pin]
            if cell != other:
                raise ValueError("Cell type changed between corners")
            if setup < 1.2:
                risks.append(dict(pin=pin, hold_ns=hold, setup_ns=setup))
        try:
            pins = choose.select(early, late, 0.330, reset)
        except ValueError as exc:
            if str(exc) not in {"Short and late at " + item["pin"] for item in risks}:
                raise
            pins = None
        if (pins is None) != bool(risks):
            raise AssertionError("Delay selector and independent scan disagree")
        cases.append(dict(reset_guard_ns=reset, rejected=risks,
                          selected=None if pins is None else len(pins)))
    return cases


def inspect(sta, reference):
    state = json.loads(choose.read(sta / "state_out.json"))
    netlist = sta.parent / "final" / "nl" / Path(state["nl"]).name
    digest = hashlib.sha256(choose.read(netlist)).hexdigest()
    if digest != reference["nl_sha256"]:
        raise ValueError("Not the routed netlist for this density")

    def timing(corner, filename, field):
        data = choose.read(sta / corner / filename)
        paths = choose.times(data.decode(), reference[field])
        return paths, hashlib.sha256(data).hexdigest()

    early, fast = timing(choose.FAST, "min.rpt", "hold_ns")
    late, slow = timing(choose.SLOW, "max.rpt", "setup_ns")
    return dict(request=reference["request"], src=reference["src"],
                nl_sha256=digest, fast_report_sha256=fast,
                slow_report_sha256=slow, hold_paths=len(early), setup_paths=len(late),
                below_target=sum(t < 0.300 for t, _ in early.values()), cases=check(early, late))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sta", type=Path, nargs=3, help="final post-route timing directories at 40, 47, 48")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1] / "results"
    records = []
    for directory, q in zip(args.sta, (40, 47, 48), strict=True):
        route = json.loads((root / f"routed-{q}.json").read_bytes())
        records.append(inspect(directory, route))
    print(json.dumps(records, indent=2))
