"""How many cells the repair strengthened, and which cells still delay the slow paths most. Prints numbers only."""
import collections, pathlib, re, sys
for case in sorted(pathlib.Path(sys.argv[1]).iterdir()):
    print("=" * 20, case.name)
    for p in sorted(case.rglob("*.log")):
        t = p.read_text(errors="replace")
        n = re.findall(r"^Strengthening (\S+) from (\S+) to (\S+)", t, re.M)
        if n and "apply" in str(p):
            s = re.findall(r"^Splitting (\S+) at .*? for (.*)$", t, re.M)
            print("  strengthened", len(n), "split", len(s), p.name)
            print("   ", collections.Counter(re.sub(r"\d+", "", a) for a, _, _ in n))
            print("    split loads", collections.Counter("D" if x.split()[0].endswith("/D") else "other" for _, x in s))
    for p in sorted(case.rglob("*stapostpnr*/nom_slow*/max.rpt")):
        worst = collections.defaultdict(float)
        for x in p.read_text().split("Startpoint:")[1:200]:
            body = x.split("data arrival time")[0]
            for cap, d, n, c in re.findall(r"\s([\d.]+)\s+[\d.]+\s+([\d.]+)\s+[\d.]+\s+[v^]\s+(\S+)/[XY]\s+\((\S+)\)", body):
                worst[n, c.replace("sg13cmos5l_", ""), cap] = max(worst[n, c.replace("sg13cmos5l_", ""), cap], float(d))
        for (n, c, cap), d in sorted(worst.items(), key=lambda kv: -kv[1])[:12]:
            print("   ", n, c, cap, "pF", d, "ns")
