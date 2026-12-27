"""Routing errors, antennas and timing of two trial layouts before their repair. Prints numbers only."""
import json, pathlib, sys
for case in sorted(pathlib.Path(sys.argv[1]).iterdir()):
    print("=" * 20, case.name)
    for p in sorted(case.rglob("*46-project-repairrouting/*/state_out.json")):
        m = json.loads(p.read_text())["metrics"]
        print(p.parent.name)
        for k in sorted(m):
            if k.startswith(("timing__setup__ws", "timing__hold__ws", "timing__setup_vio__count", "timing__hold_vio__count", "route__drc_errors", "route__antenna_violation", "antenna__violating", "design__max_")) and "iter" not in k:
                print("  ", k, m[k])
