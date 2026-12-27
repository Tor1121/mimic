"""Which signals did the repair step of a trial layout choose, and why? Prints logs only."""
import pathlib, re, sys
root = pathlib.Path(sys.argv[1])
for case in sorted(root.iterdir()):
    print("=" * 20, case.name)
    text = (case / "flow.log").read_text(errors="replace")
    for m in re.finditer(r"[^\n]*(?:uio_oe|^  slew|^  cap|^  fanout|diodes)[^\n]*", text, re.M):
        print("flow", m.group()[:260])
    at = text.rfind("RepairRouting")
    print(text[text.find("Project.RepairRouting"):][:200])
    for p in sorted(case.rglob("*probe-09*/**/*")):
        if p.is_file(): print(p.relative_to(case), p.stat().st_size)
    for p in sorted(case.rglob("*probe-09*/**/*.rpt")):
        for m in re.finditer(r"[^\n]*uio_oe\[3\][^\n]*", p.read_text(errors="replace")):
            print(p.name, p.parent.name, m.group()[:200])
