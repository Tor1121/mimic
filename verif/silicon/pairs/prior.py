"""Replay measured inputs, deriving hidden steps from model 0x50."""
from steps import ROOT, lock, observer
from unittest.mock import patch
from pathlib import Path
import sys


def replay(name, cache):
    pairs = set()
    model = observer(lock.Mimic, pairs)
    if name in ("machines", "second", "third"):
        measured = lock.first.parse((ROOT / (name+"-2026-12-26.txt")).read_text(), lock.IDS)
        rows = lock.run(("machines", "second", "third").index(name)+1, model=model)
        assert all(v == measured[k, t] for k, v in rows.items() for t in (0, 1))
    elif name == "public":
        import corpus
        import verify
        with patch.object(lock, "Mimic", model):
            rows = verify.run(corpus.assemble(cache))
        raw = (ROOT/"public/readings-2026-12-26.txt").read_text().splitlines()
        assert [int(r.split()[0]) for r in raw if not r.startswith("#")] == [k for k in rows for _ in range(2)]
    else:
        from legacy import replay_old
        replay_old(name, model)
    print(name, len(pairs), flush=True)
    return pairs


if __name__ == "__main__":
    name = sys.argv[1]
    rows = replay(name, Path(sys.argv[2]))
    Path(name+".tsv").write_text("".join(a+"\t"+b+"\n" for a,b in sorted(rows)))
