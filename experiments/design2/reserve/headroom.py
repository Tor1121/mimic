"""Count the endpoints just above the limits and follow the two short, late data paths."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

if __package__:
    from . import choose, decision
else:
    import choose
    import decision

HOLD = (.300, .310, .330)
SETUP = (.500, 1.000)


def compare(early, late, after, setup, chosen):
    cells = {}
    for paths in (early, late, after, setup):
        for p, (_, kind) in paths.items():
            if cells.setdefault(p, kind) != kind:
                raise ValueError(f"Different cells on {p}")

    def value(paths, pin):
        return paths[pin][0] if pin in paths else None

    def worst(paths, other):
        p = min(paths, key=lambda key: paths[key][0])
        return dict(pin=p, delay=chosen.get(p), slack_ns=value(paths, p),
                    same_pin_other_route_ns=value(other, p))

    def profile(a, b, other_a, other_b):
        return dict(hold_below=[sum(t < limit for t, _ in a.values()) for limit in HOLD],
                    setup_below=[sum(t < limit for t, _ in b.values()) for limit in SETUP],
                    delayed_below_guard=sum(p in chosen and t < HOLD[-1] for p, (t, _) in a.items()),
                    worst_hold=worst(a, other_a), worst_setup=worst(b, other_b))

    both = []
    for p in sorted(early.keys() & late.keys()):
        if early[p][0] < .275 and late[p][0] < 1.200:
            if chosen.get(p) != "medium" or not p.endswith("/D"):
                raise ValueError(f"Missing paired delay on {p}")
            both.append(dict(pin=p, before_ns=[value(early, p), value(late, p)],
                             after_ns=[value(after, p), value(setup, p)]))
    return dict(before=profile(early, late, after, setup), after=profile(after, setup, early, late),
                both_limits=both)


def reports(sta, reference):
    state = json.loads(choose.read(sta / "state_out.json"))
    net = sta.parent / "final/nl" / Path(state["nl"]).name
    if sha256(choose.read(net)).hexdigest() != reference["nl_sha256"]:
        raise ValueError("Wrong post-route netlist")
    sets, hashes = [], []
    for field, corner, name in (("hold", choose.FAST, "min"), ("setup", choose.SLOW, "max")):
        key = f"timing__{field}__ws__corner:{corner}"
        if state["metrics"][key] != reference[field + "_ns"]:
            raise ValueError(f"Wrong {field} slack")
        raw = choose.read(sta / corner / (name + ".rpt"))
        paths = choose.times(raw.decode(), reference[field + "_ns"])
        if len(paths) != 2000:
            raise ValueError(f"Expected 2000 {field} endpoints")
        sets.append(paths)
        hashes.append(sha256(raw).hexdigest())
    return sets, hashes


def inspect(q, first, second):
    base = decision.baseline(q)
    changed = decision.read(decision.HERE / f"combined/joined-{q}.json")
    decision.verify(changed)
    (early, late), old = reports(first, base)
    (after, setup), new = reports(second, changed)
    plan, = (r for r in decision.read(decision.HERE / "paired.json") if r["request"] == q)
    chosen = choose.select(early, late, .330, .400, paired=True)
    selection = "".join(f"{pin} {chosen[pin]}\n" for pin in sorted(chosen))
    if old != plan["report_hashes"] or sha256(selection.encode()).hexdigest() != plan["selection_sha256"]:
        raise ValueError("The first reports or the selection differ")
    result = compare(early, late, after, setup, chosen)
    for where, layout, hashes in (("before", base, old), ("after", changed, new)):
        result[where].update(nl_sha256=layout["nl_sha256"], report_hashes=hashes)
    return dict(request=q, hold_limits_ns=HOLD, setup_limits_ns=SETUP, **result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", type=int, choices=[40, 47, 48])
    parser.add_argument("ordinary", type=Path, help="original post-route timing step")
    parser.add_argument("extra", type=Path, help="post-route timing step with extra hold margin")
    args = parser.parse_args()
    print(json.dumps(inspect(args.request, args.ordinary, args.extra), indent=2))
