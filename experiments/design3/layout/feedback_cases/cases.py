"""Exercise the frozen CLI on real geometry, old boxes and new controls."""
import argparse
import ast
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
MASTER = "RM_IHPSG13_1P_1024x16_c2_bm_bist"
TOOL_SHA = "6263d2e7339184acb7c69e887998dc829fde099df40fefed62f636009056e26f"
MAP_SHA = "8d644d1cfb7d741ed275dfdbe2d829e9b8fda87b09f1daef857ea626c1bb37b9"
KIND = "Illegal overlap between obsm4 and metal4 (types do not connect)"
GEOMETRY = HERE / "geometry.def"


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(path):
    with path.open("rb") as stream:
        sha = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            sha.update(chunk)
        return sha.hexdigest()


def projection(def_path):
    """Keep the real macro and its vertical M4 stripes. Specific to these two DEFs."""
    data = def_path.read_bytes()
    prefix = data[:data.index(b"END COMPONENTS")].decode()
    special = data[data.index(b"SPECIALNETS"):data.index(b"END SPECIALNETS")].decode()
    units = "UNITS DISTANCE MICRONS 1000 ;"
    component = f"- u_core.u_store.u_sram {MASTER} + FIXED ( 3360 3780 ) FS ;"
    require(units in prefix and component in prefix and prefix.count(MASTER) == 1, def_path)
    lines = ["VERSION 5.8 ;", units, "COMPONENTS 1 ;", component,
             "END COMPONENTS", "SPECIALNETS 2 ;"]
    for net in ("VGND", "VPWR"):
        block = special.split("- " + net + " ", 1)[1].split(";", 1)[0]
        stripes = []
        for w, x, y, end, top in re.findall(
                r"(?:ROUTED|NEW) Metal4 (\d+) \+ SHAPE STRIPE "
                r"\( (\d+) (\d+) \) \( (\d+|\*) (\d+) \)", block):
            if int(x) - int(w) // 2 >= 240160:
                continue
            require(end in (x, "*") and (w, y, top) == ("2810", "3780", "706860"), net)
            stripes.append(int(x))
        require(len(set(stripes)) == len(stripes) == 11, net)
        lines.append(f"- {net} ( PIN {net} )")
        for i, x in enumerate(sorted(stripes)):
            start = "+ ROUTED" if not i else "  NEW"
            lines.append(f"  {start} Metal4 2810 + SHAPE STRIPE ( {x} 3780 ) ( * 706860 )")
        lines[-1] += " ;"
    return "\n".join(lines + ["END SPECIALNETS", "END DESIGN", ""])


def historical():
    """Read only literal coordinate lists from the existing test fixture."""
    tree = ast.parse((ROOT / "sw/tests/test_macro_supply.py").read_text())
    values = {n.targets[0].id: ast.literal_eval(n.value) for n in tree.body
              if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
              and n.targets[0].id in ("BAND", "ENTRIES", "VPWR", "VGND")}
    text = GEOMETRY.read_text()
    for net in ("VGND", "VPWR"):
        block = text.split("- " + net + " ", 1)[1].split(";", 1)[0]
        expected = [round(v * 1000) for v in values[net]]
        require([int(x) for x in re.findall(r"STRIPE \( (\d+) ", block)] == expected, net)
    lo, hi = values["BAND"]
    return [(x, lo, end, hi) for x, end in values["ENTRIES"]]


def placed(rect):
    """Fixture-specific FS mirror and placement, exact integer nanometres."""
    nm = [Decimal(str(v)) * 1000 for v in rect]
    require(all(v == int(v) for v in nm), rect)
    x, y, end, top = map(int, nm)
    return 3360 + x, 340240 - top, 3360 + end, 340240 - y


def contains(rect, b):
    return rect[0] <= b[0] < b[2] <= rect[2] and rect[1] <= b[1] < b[3] <= rect[3]


def clearance(box, metal):
    x, y, end, top = [v * 5 for v in box]
    # Largest separating axis, positive for disjoint boxes. These gaps are vertical.
    return min(max(x - c, a - end, y - d, b - top) for a, b, c, d in metal)


def evidence_boxes(lef, boxes):
    obs = lef.read_text().split("\n  OBS", 1)[1].split("LAYER Metal4 ", 1)[1]
    obs = obs.split("LAYER ", 1)[0].split("\n  END", 1)[0]
    rects = [placed(r.split()) for r in re.findall(r"RECT ([\d. ]+) ;", obs)]
    for box in boxes:
        require(any(contains(rect, [v * 5 for v in box]) for rect in rects), box)
    return len(boxes)


def feedback(*boxes, kind=KIND):
    return "".join("box %d %d %d %d\n" % box + f'feedback add "{kind}" medium\n'
                   for box in boxes)


def invoke(tool, *args, expected=0):
    cmd = [sys.executable, "-BS" if sys.flags.no_site else "-B", tool, *args]
    result = subprocess.run(cmd, capture_output=True, text=True)
    require(result.returncode == expected and not result.stderr, (args, result))
    return result.stdout.splitlines()


def overlaps(tool, layout, source, supply, entries, stretches, errors=()):
    lines = invoke(tool, "overlaps", layout, source, supply, expected=int(bool(errors)))
    prefix = f"{entries} overlap entries, on {stretches} stretches "
    require(len(lines) == 1 + len(errors) and lines[0].startswith(prefix), (source, lines))
    for err, line in zip(errors, lines[1:]):
        require(line.startswith("FAIL:") and err in line, (source, err, line))


def corpus(tool, supply, metal, tmp):
    lines = invoke(tool, "check", GEOMETRY, supply)
    require(len(lines) == 1 and "22 supply stripes" in lines[0] and "9 stretches" in lines[0], lines)
    receipt = {}

    def run(label, data, entries, stretches, *errors, layout=GEOMETRY):
        source = tmp / (label + ".txt")
        source.write_text(data)
        overlaps(tool, layout, source, supply, entries, stretches, errors)
        receipt[label] = [int(bool(errors)), entries, stretches, len(errors)]

    old = historical()
    a, b = (1600, 59500, 1800, 59600), (6100, 59500, 6250, 59600)
    lower, upper = (1600, 58955, 1800, 59600), (1600, 59500, 1800, 60283)
    penetrate = (1600, 58954, 1800, 59600)
    require(all(clearance(box, metal) == 260 for box in old), "historic clearance")
    require([clearance(box, metal) for box in (lower, upper, penetrate)] == [0, 0, -5],
            "edge controls")
    run("empty", "", 0, 0)
    run("historic", feedback(*old), 14, 9)
    run("good", feedback(a), 1, 1)
    run("separate", feedback(a, b), 2, 2)
    run("duplicate", feedback(a, a), 2, 1)
    real = "on a real shape of the macro"
    off = "not inside one supply stripe"
    outside = "outside every macro"
    bad = [
        ("kind", feedback(a, kind=KIND.replace("obsm4", "obsm3")), "another kind"),
        ("outside", feedback((1600, 69000, 1800, 69200)), outside),
        ("off", feedback((2200, 59500, 2400, 59600)), off),
        ("metal", feedback((1600, 40000, 1800, 41000)), real),
    ]
    for label, data, error in bad:
        run(label, data, 1, 0, error)
        run(label + "_between", feedback(a) + data + feedback(b), 3, 2, error)
    run("all_four", feedback(*old) + "".join(d for _, d, _ in bad), 18, 9,
        *(e for _, _, e in bad))
    run("outline_cross", feedback((1600, 68047, 1800, 68049)), 1, 0, outside)
    run("stripe_cross", feedback((1523, 59500, 1600, 59600)), 1, 0, off)
    run("penetration_5nm", feedback(penetrate), 1, 0, real)
    run("touch_upper", feedback(upper), 1, 0, real)
    run("unboxed", feedback(a) + f'feedback add "{KIND}" medium\n', 1, 1,
        "2 entries in the feedback file, 1 of them read")
    wrong = tmp / "not-mirrored.def"
    wrong.write_text(GEOMETRY.read_text().replace(") FS ;", ") N ;"))
    run("wrong_orientation", feedback(a), 1, 0, real, layout=wrong)
    # Characterise these two limitations explicitly. They are unsuitable inputs for signoff.
    run("witness_touch_lower", feedback(lower), 1, 1)
    run("witness_orphan", "box 1600 59500 1800 59600\n", 0, 0)
    return receipt, old + [a, b]


def archived(tool, supply, incoming):
    pairs = {}
    for label in ("c2-40", "d2-50"):
        layout, = (incoming / f"d3-{label}-physical/def").glob("*.def")
        source, = (incoming / label / "evidence").glob("*-magic-spiceextraction/feedback.txt")
        metadata = json.loads((HERE.parent / f"evidence/{label}.json").read_text())
        state = json.loads((source.parent / "state_out.json").read_text())
        fingerprint = digest(layout)
        require(fingerprint == metadata["reported_views"]["def"], label)
        require(projection(layout) == GEOMETRY.read_text(), "projection differs: " + label)
        require(state["metrics"]["magic__illegal_overlap__count"] == 0, label)
        require(source.read_bytes() == b"", "expected the archived empty file")
        overlaps(tool, layout, source, supply, 0, 0)
        pairs[label] = dict(def_sha256=fingerprint, feedback_sha256=digest(source),
                            bytes=0, reported=0, entries=0, stretches=0, exit=0)
    return pairs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chip", type=Path, default=ROOT, help="checkout with frozen tool and map")
    parser.add_argument("--incoming", type=Path, help="also replay both archived DEF/feedback pairs")
    parser.add_argument("--sram", type=Path, help="dev4 SRAM directory containing lef/ and gds/")
    parser.add_argument("--verify-map", action="store_true", help="recompute using KLayout")
    args = parser.parse_args()
    d = args.chip / "verif/layout"
    tool = d / "macro_supply.py"
    supply = d / (MASTER + ".supply.json")
    require(digest(tool) == TOOL_SHA and digest(supply) == MAP_SHA, "unexpected checker or map")
    info = json.loads(supply.read_text())
    require(info["size"] == [236.8, 336.46] and info["layer"] == "Metal4", "macro geometry")
    metal = [placed(r) for r in info["shapes"]]
    report = dict(tool_sha256=TOOL_SHA, map_sha256=MAP_SHA,
                  geometry_sha256=digest(GEOMETRY), metal4_rectangles=len(metal))
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        report["cases"], boxes = corpus(tool, supply, metal, Path(tmp))
    if args.verify_map and not args.sram:
        parser.error("--verify-map requires --sram")
    if args.sram:
        lef, gds = [args.sram / ext / (MASTER + "." + ext) for ext in ("lef", "gds")]
        for path in (lef, gds):
            key = path.suffix[1:] + "_sha256"
            report[key] = digest(path)
            require(report[key] == info[key], path)
        report["in_lef_obstructions"] = evidence_boxes(lef, boxes)
        if args.verify_map:
            lines = invoke(tool, "map", "--verify", lef, gds, supply)
            require(len(lines) == 1 and lines[0].startswith("the map is what"), lines)
            report["recomputed_map"] = "equal"
    if args.incoming:
        report["archives"] = archived(tool, supply, args.incoming)
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
