"""Compare the current model with both saved Pico repeats, no hardware.
Run with python3 verif/review-submission/pico.py CACHE on Python 3.12.
The public corpus helper downloads pinned PIO files into CACHE and checks hashes.
"""
import contextlib
import io
from pathlib import Path
import subprocess
import sys
import types
from unittest.mock import patch

base = Path(__file__).resolve().parents[1] / "silicon"
cache = Path(sys.argv[1]).resolve()


def read(name):
    rows = {}
    for line in (base/name).read_text().splitlines():
        if line and not line.startswith("#"):
            n, t, fields = line.split(" ", 2)
            rows[int(n), int(t)] = fields
    return rows


def compare(name, model):
    actual = read(name)
    assert len(actual) == 2 * len(model)
    bad = [k for k,v in model.items() if any(actual[k,t] != v for t in (0,1))]
    print(name, len(model), "different", len(bad), bad[:5], flush=True)
    assert not bad


if len(sys.argv) == 2:
    for group in ("public","changed","pairs","refill","random"):
        subprocess.run([sys.executable,"-B",__file__,str(cache),group],check=True)
    sys.exit()

group = sys.argv[2]
sys.path[:0] = [str(base/group), str(base)]
if group == "public":
    import verify
    observed = read("public/readings-2026-12-26.txt")
    programs = verify.corpus.assemble(cache)
    result = verify.run(programs)
    # Freeze the original scoring masks even if the new model settles differently.
    eligible = {int(s.split()[0]) for s in (base/"public/expected.txt").read_text().splitlines()
                if "|" in s and not s.startswith("#")}
    bad, raw = [], []
    for k, (_, lines) in result.items():
        for t, line in enumerate(lines):
            measured = f"{k} {t} {observed[k,t]}"
            if measured.split() != line.split():
                raw.append(k)
            if verify.scored(k,measured,k in eligible) != verify.scored(k,line,k in eligible):
                bad.append(k)
    print(len(result),"public, raw differences",len(set(raw)), "scored differences",sorted(set(bad)))
    assert len(result)*2 == len(observed) and not bad
elif group == "changed":
    import check
    values = check.replay(("model",check.generate(cache),None))
    compare("changed/readings-2026-12-27.txt",dict(enumerate(values)))
elif group == "pairs":
    import check
    bus = check.Bus(group,None,check.lock.Mimic)
    env = check.load(bus)
    compare("pairs/readings-2026-12-26.txt",{k:env["trial"](k) for k in range(env["COUNT"])})
elif group == "refill":
    import third_check as lock
    import refill_rules
    fake = types.SimpleNamespace(mem32=lock.Bus(group,None,lock.Mimic),
                                 disable_irq=lambda:0, enable_irq=lambda key:None)
    env = {"__name__":"offline"}
    out = io.StringIO()
    with patch.dict(sys.modules,machine=fake),contextlib.redirect_stdout(out):
        exec((base/"pio_refill.py").read_text(),env)
        env["main"]()
    generated = refill_rules.parse(out.getvalue())
    assert all(a==b for a,b in generated.values())
    compare("pio_refill-2026-12-26.txt",{k:v[0] for k,v in generated.items()})
elif group == "random":
    import third_check as lock
    for suite,name in enumerate(("machines","second","third"),1):
        rows = lock.run(suite)
        measured = lock.first.parse((base/(name+"-2026-12-26.txt")).read_text(),lock.IDS)
        bad = [k for k in rows if any(measured[k,t]!=rows[k] for t in (0,1))]
        print(name, len(rows)-1,"plus control, different",bad[:5],flush=True)
        assert not bad
