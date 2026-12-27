"""What the repair did in the finished trial layouts, and what the slow paths are made of. Prints numbers only."""
import json, pathlib, re, sys
for case in sorted(pathlib.Path(sys.argv[1]).iterdir()):
    print("=" * 20, case.name)
    for p in case.rglob("repairs.json"):
        r = json.loads(p.read_text())
        for k, v in r.items():
            print("  repair", k, len(v) if hasattr(v, "__len__") else v)
    print("  files", sorted({p.suffix for p in case.rglob("*") if p.is_file()}))
    for p in sorted(case.rglob("*stapostpnr*/nom_slow*/max.rpt")):
        rows = []
        for x in p.read_text().split("Startpoint:")[1:]:
            sl = re.search(r"(-?[\d.]+)\s+slack", x)
            if not sl or float(sl[1]) >= .5:
                continue
            body = x.split("data arrival time")[0]
            cells = re.findall(r"\s([\d.]+)\s+[\d.]+\s+[v^]\s+(\S+)/[XYQ]\s+\((\S+)\)", body)
            hold = sum(float(d) for d, n, c in cells if "dlygate" in c)
            inp = sum(float(d) for d, n, c in cells if n.startswith("input"))
            rows.append((float(sl[1]), x.split()[0], re.search(r"Endpoint:\s*(\S+)", x)[1], round(hold, 2), round(inp, 2), len(cells)))
        print("  paths below 0.5 ns:", len(rows), " without any delay cell:", sum(r[3] == 0 for r in rows))
        # slack if every delay cell of the path took 0.35 ns less and an input buffer half as long
        print("  start points:", {s: sum(r[1] == s for r in rows) for s in sorted({r[1] for r in rows})})
        for r in rows[:4] + rows[-2:]:
            print("   ", *r)
        nohold = [r for r in rows if r[3] == 0]
        print("  worst path without a delay cell:", nohold[0] if nohold else None)
