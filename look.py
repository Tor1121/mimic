"""Why did a trial layout stop in the repair step? Prints logs only."""
import pathlib, re, sys
root = pathlib.Path(sys.argv[1])
for case in sorted(root.iterdir()):
    print("=" * 20, case.name)
    logs = sorted(p for p in case.rglob("*") if p.is_file() and "repairrouting" in str(p))
    for p in logs:
        print(p.relative_to(case), p.stat().st_size)
    for p in logs:
        text = p.read_text(errors="replace")
        if p.name == "mimic-splitlongnets.log":
            print("----", p.relative_to(case)); print(text[-3500:])
        elif p.suffix == ".log" and "detailedrouting" in p.name:
            got = re.findall(r"(?:Number of violations|Completing 100% with) *=? *\d+[^\n]*", text)
            print("----", p.relative_to(case), "last counts", got[-6:])
    for p in case.rglob("*detailedrouting*.log"):
        got = re.findall(r"(?:Number of violations|Completing 100% with) *=? *\d+[^\n]*", p.read_text(errors="replace"))
        print("route", p.relative_to(case), got[-4:])
    flow = (case / "flow.log")
    if flow.is_file():
        text = flow.read_text(errors="replace")
        at = text.find("RepairRouting")
        for m in re.finditer(r"[^\n]*(?:One buffer|too long|slack|Hold|hold|DRC errors|antenna viol)[^\n]*", text):
            if m.start() > at: print("flow", m.group()[:200])
