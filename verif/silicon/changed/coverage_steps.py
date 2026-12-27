"""Count executed steps in the stopped-clock window, including retries."""
from collections import Counter
import sys
from itertools import pairwise

from check import HERE, Path, generate, lock, replay

sys.path.insert(0, str(HERE.parent/"pairs"))
from steps import observer


def previous():
    folder = HERE.parent/"pairs"
    pairs = set()
    for filename in ("prior.tsv", "fast-extra.tsv"):
        for line in (folder/filename).read_text().splitlines():
            a, b, *_ = line.split("\t")
            pairs.add((a, b))
    for line in (folder/"expected.tsv").read_text().splitlines()[2:]:
        pairs.update(pairwise(line.split("\t")[-1].split()))
    return pairs


def report(cases):
    counts = Counter()
    seen = set()
    pairs = set()
    observed = observer(lock.Mimic, pairs, True)

    class Count(observed):
        def step(self, *args):
            answer = super().step(*args)
            if len(self.trace) == 28:
                for t, label in enumerate(self.trace):
                    op, arg, _, _, _, flags = label.split("/")
                    if op == "mov" and arg.endswith(".status"):
                        seen.add("STATUS")
                    if arg.endswith(".if"):
                        seen.add(op + ".if")
                    if op == "out" and arg == "exec" and "E" in flags and "S" not in flags:
                        seen.add("nested EXEC")
                    if t and "S" in self.trace[t-1].split("/")[-1] and "S" not in flags:
                        seen.add("stall ended")
                counts.update(seen)
                seen.clear()
                self.trace.clear()
            return answer

    stepped = [(label, c) for label, c in cases if not c[2]]
    replay(("model", stepped, None), model=Count)
    print(len(stepped), "stepped cases", counts)
    print(len(pairs), "distinct pairs,", len(pairs - previous()), "absent from earlier tables")


if __name__ == "__main__":
    report(generate(Path(sys.argv[1])))
