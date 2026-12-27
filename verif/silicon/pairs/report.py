"""Combine model replays. Never overwrite different frozen data."""
from collections import defaultdict
import hashlib
from pathlib import Path
import sys

from steps import HERE, observer, lock
import refill_rules
from check import Bus, load

SUITES = ("machines second third public pico_random corner_cases in_stall inject_delay "
          "input_age irq_release reserved restart_edge txstall").split()


def save(name, lines):
    path = HERE/name
    text = "".join(line+"\n" for line in lines)
    if path.exists():
        if path.read_text() != text:
            raise ValueError("different frozen output "+name)
    else:
        with path.open("x") as out:
            out.write(text)


def history(folder):
    seen = defaultdict(list)
    for name in SUITES:
        for row in (folder/(name+".tsv")).read_text().splitlines():
            a, b = row.split("\t")
            seen[a, b].append(name)
    save("prior.tsv", ("\t".join((a, b, ",".join(seen[a,b]))) for a,b in sorted(seen)))


def combine(folder):
    old = {tuple(row.split("\t")[:2]) for row in (HERE/"prior.tsv").read_text().splitlines()}
    rules = list(refill_rules.RULES)
    by_rule = {}
    count = load(None)["COUNT"]
    for name in rules:
        data = [r.split() for r in (folder/(name+".rows")).read_text().splitlines()]
        assert [int(r[0]) for r in data] == list(range(count))
        by_rule[name] = data
    digest = hashlib.sha256((HERE/"board.py").read_text().encode()).hexdigest()
    lines = ["# board "+digest, "\t".join(["case", "split"]+rules+["steps"])]
    pairs = {}
    for k, row in enumerate(by_rule["model"]):
        trace = row[5:]
        assert len(trace) == 9
        for i, pair in enumerate(zip(trace, trace[1:])):
            pairs.setdefault(pair, (k, i+1))
        readings = [" ".join(by_rule[r][k][1:5]) for r in rules]
        split = "*" if len(set(readings)) > 1 else "-"
        lines.append("\t".join([str(k), split]+readings+[" ".join(trace)]))
    all_pairs = {tuple(x.split("\t")) for x in (folder/"reachable.tsv").read_text().splitlines()}
    assert pairs.keys() <= all_pairs
    # Full-speed paths and the deadline probe counted separately.
    missing = pairs.keys()-old
    save("missing.tsv", ("\t".join((a, b, *map(str, pairs[a,b]))) for a,b in sorted(missing)))
    extra = all_pairs-pairs.keys()
    witnesses = {}
    hits = set()
    env = load(Bus("fast", None, observer(lock.Mimic, hits)))
    for k in range(0, count, 5):
        hits.clear()
        assert env["trial"](k).split() == by_rule["model"][k][1:5]
        for pair in hits & extra:
            witnesses.setdefault(pair, k)
    assert witnesses.keys() == extra
    save("fast-extra.tsv", ("\t".join((*pair, str(witnesses[pair]), "old" if pair in old else "missing"))
                            for pair in sorted(extra)))
    save("expected.tsv", lines)
    print(len(old), "prior", len(pairs), "stepped", len(missing), "stepped gaps",
          len(extra-old), "additional fast gaps", len(all_pairs-old), "total gaps",
          len(all_pairs-old-pairs.keys()-witnesses.keys()), "without witness")


if __name__ == "__main__":
    if sys.argv[1] == "history":
        history(Path(sys.argv[2]))
    elif sys.argv[1] == "combine":
        combine(Path(sys.argv[2]))
    else:
        raise SystemExit("use history or combine and an input directory")
