"""Setup slack before and after routing, and the slowest paths, of finished trial layouts. Prints numbers only."""
import collections, json, pathlib, re, sys
for case in sorted(pathlib.Path(sys.argv[1]).iterdir()):
    print("=" * 20, case.name)
    for p in sorted(case.rglob("state_out.json"), key=lambda p: int(re.match(r"\d+", p.parent.name)[0]) if re.match(r"\d+", p.parent.name) else 0):
        m = json.loads(p.read_text())["metrics"]
        k = "timing__%s__ws__corner:nom_%s"
        s, h = m.get(k % ("setup", "slow_1p08V_125C")), m.get(k % ("hold", "fast_1p32V_m40C"))
        if s is not None:
            print("  %-45s setup %8.3f hold %8.3f" % (p.parent.name[:45], s, h))
    for d in sorted(case.rglob("*stapostpnr*")):
        if not d.is_dir():
            continue
        for p in sorted(d.rglob("nom_slow*/max.rpt")):
            t = p.read_text()
            paths = t.split("Startpoint:")[1:]
            print("  ", p.name, len(paths), "paths")
            ends = collections.Counter()
            for x in paths:
                sl = re.search(r"(-?[\d.]+)\s+slack", x)
                a = re.search(r"\((\S+?)\)|^\s*(\S+)", x)
                e = re.search(r"Endpoint:\s*(\S+)", x)
                if sl and float(sl[1]) < 0.3:
                    ends[(x.split()[0], e[1] if e else "?")] += 1
            for (a, b), n in list(ends.items())[:12]:
                print("     ", a, "->", b, n)
            if paths:
                print("Startpoint:" + paths[0][:9500])
