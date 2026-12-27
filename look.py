"""The shortest paths of finished trial layouts in the fast corner, and what the repair did about them. Prints numbers only."""
import pathlib, re, sys
for case in sorted(pathlib.Path(sys.argv[1]).iterdir()):
    print("=" * 20, case.name)
    logs = {p: p.read_text(errors="replace") for p in case.rglob("*.log")}
    split = {}
    for p, t in logs.items():
        for pins in re.findall(r"^Splitting \S+ at .*? for (.*)$", t, re.M):
            for pin in pins.split():
                split.setdefault(pin, []).append(p.parent.name)
        for line in re.findall(r"^No room for a delay cell.*$", t, re.M):
            print("  ", line)
        for q in (r"^Estimated .*$", r"^\[?.*(?:slack after|probe).*$"):
            for line in re.findall(q, t, re.M)[:4]:
                print("  ", p.name, line[:150])
    print("  register inputs given a delay cell:", len(split))
    for p in sorted(case.rglob("*stapostpnr*/nom_fast*/min.rpt")):
        rows = {}
        for x in p.read_text().split("Startpoint:")[1:]:
            sl = re.search(r"(-?[\d.]+)\s+slack", x)
            e = re.search(r"Endpoint:\s*(\S+)", x)[1]
            last = re.findall(r"[v^]\s+(\S+)/(\S+) \((\S+)\)", x.split("data arrival time")[0])
            if sl and float(sl[1]) < .2:
                rows.setdefault(e, (float(sl[1]), x.split()[0], len(last), last[-1] if last else None))
        print("  register inputs below 0.2 ns:", len(rows), " below 0.15:", sum(r[0] < .15 for r in rows.values()))
        for e, r in sorted(rows.items(), key=lambda kv: kv[1])[:28]:
            pin = e + "/" + (r[3][1] if r[3] else "?")
            print("   ", *r[:3], "->", pin, r[3][2] if r[3] else "", "delay cell from " + ",".join(split[pin]) if pin in split else "no delay cell")
