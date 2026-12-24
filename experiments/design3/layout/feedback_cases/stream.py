# SPDX-License-Identifier: Apache-2.0
"""Cross-check one finished chip against the SRAM and its own Magic feedback."""
from argparse import ArgumentParser
from decimal import Decimal
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

import klayout.db as k

from cases import (GEOMETRY, HERE, ROOT, clearance, feedback, historical, projection)
sys.path.insert(0, str(HERE.parent))
from dev4 import GDS, GDS_HASH, PDK, RAM, digest, dump, load, require  # noqa: E402
from macro_feedback import METRIC, inspect  # noqa: E402

# Geometry at the fixed FS position. The physical SRAM extends 225 nm past
# its boundary, so the cell's overall bounding box is not the LEF outline.
OUTLINE = k.Box(3360, 3780, 240160, 340240)
TRANSFORM = k.Trans(k.Trans.M0, 3360, 340240)


def read(gds):
    layout = k.Layout()
    layout.read(str(gds))
    require(layout.dbu == 0.001 and len(layout.top_cells()) == 1, "Unexpected GDS units or top")
    return layout


def geometry(cell, layer):
    return k.Region(cell.begin_shapes_rec(layer)).merged()


def coords(box):
    return box.left, box.bottom, box.right, box.top


def columns(design):
    reduced = projection(design)
    require(reduced == GEOMETRY.read_text(), "Different placement or stripes")
    return [k.Box(x - 1405, OUTLINE.bottom, x + 1405, OUTLINE.top)
            for x in sorted(map(int, re.findall(r"STRIPE \( (\d+) ", reduced)))]


def verify_view(placement, boundary, original, actual, drawn, expected):
    require(placement == TRANSFORM, "Different SRAM transform")
    require(boundary == OUTLINE, "Different SRAM boundary")
    require((original ^ actual).is_empty(), "Different SRAM Metal4")
    require((drawn ^ expected).is_empty(), "Different top-level stripes")


def verify_boxes(boxes, stripes, metal):
    pieces = [coords(poly.bbox()) for poly in metal.each()]
    require(len(pieces) == 56 and all(p.is_box() for p in metal.each()), "Changed SRAM shapes")
    gaps = []
    for box in boxes:
        marker = k.Region(k.Box(*(5 * v for v in box)))
        require(marker.area() > 0 and (marker - stripes).is_empty(), "Missing stripe at marker")
        # Integer edges. Touching metal is a rejection even at zero intersection area.
        space = clearance(box, pieces)
        require(space > 0, "Marker touches SRAM Metal4")
        gaps.append(space)
    return min(gaps, default=None)


def rejected(error, function, *args):
    try:
        function(*args)
    except ValueError as e:
        require(str(e) == error, str(e))
        return error
    raise ValueError("Undetected error " + error)


def controls(placement, boundary, original, actual, drawn, expected, stripes):
    old = historical()
    require(verify_boxes(old, drawn, actual) == 260, "Unexpected clearance")
    x, y, _, _ = old[0]
    hole = k.Region(k.Box(5*x, 5*y, 5*x+1, 5*y+1))
    args = placement, boundary, original, actual, drawn, expected
    results = {}
    for label, i, replacement, error in (
            ("mirror", 0, k.Trans(3360, 3780), "Different SRAM transform"),
            ("boundary", 1, boundary.moved(1, 0), "Different SRAM boundary"),
            ("shift", 3, actual.moved(0, 1), "Different SRAM Metal4"),
            ("hole", 4, drawn - hole, "Different top-level stripes")):
        results[label] = rejected(error, verify_view, *args[:i], replacement, *args[i+1:])
    results["missing"] = rejected("Missing stripe at marker", verify_boxes, old,
                                  drawn - hole, actual)
    results["contact"] = rejected("Marker touches SRAM Metal4", verify_boxes, old,
                                  drawn, actual.moved(0, 260))
    require(verify_boxes(old, drawn, actual.moved(0, 259)) == 1, "Lost 1 nm clearance")

    # Probe one box spanning the band on each of the 22 power stripes.
    # Independently ask the frozen CLI where it finds metal and compare the
    # complete list of failing coordinates, including their order.
    trials = [(b.left // 5, old[0][1], b.right // 5, old[0][3]) for b in stripes]
    hits = []
    for box in trials:
        if not (k.Region(k.Box(*(v*5 for v in box))) & actual).is_empty():
            hits.append(box)
        else:
            require(verify_boxes([box], drawn, actual) == 260, "Unexpected gap")
    require(len(trials) == 22 and len(hits) == 13, "Different metal crossings")
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/"test.txt"
        path.write_text(feedback(*trials))
        try:
            inspect(ROOT/"verif/layout", GEOMETRY, path, len(trials))
        except ValueError as e:
            lines = str(e).splitlines()
            require(lines[0] == "macro_supply.py overlaps failed" and
                    lines[1].startswith("22 overlap entries, on 9 stretches") and
                    len(lines[2:]) == len(hits), str(e))
            for line, box in zip(lines[2:], hits):
                label = "(%.3f, %.3f) to (%.3f, %.3f)" % tuple(v/200 for v in box)
                require(line.startswith("FAIL:") and label in line and
                        "on a real shape of the macro" in line, line)
        else:
            raise ValueError("Metal crossings accepted")
    return dict(synthetic_rejections=results, historic_entries=len(old), clearance_nm=260,
                metal_stripes_nm=[(b[0]+b[2])*5//2 for b in hits],
                clear_stripes_nm=[(b[0]+b[2])*5//2 for b in trials if b not in hits])


def verify(pdk, physical, extraction, record):
    views = load(record)["reported_views"]
    gds, = (physical/"gds").glob("*.gds")
    design, = (physical/"def").glob("*.def")
    require(digest(design) == views["def"] and digest(gds) == views["gds"], "Different route")
    foundry = pdk/PDK/GDS
    require(digest(foundry) == GDS_HASH, "Different SRAM GDS")
    state = load(extraction/"state_out.json")
    count = state["metrics"][METRIC]
    markers = extraction/"feedback.txt"
    scale = extraction/"cif_scale.txt"
    if scale.exists():
        require(Decimal(scale.read_text()) == Decimal("0.005"), "Different scale")
    else:
        require(count == 0 and markers.read_bytes() == b"" and
                record.name == "c2-40.json" and
                record.resolve() == HERE.parent/"evidence/c2-40.json", "No scale")
    checked = inspect(ROOT/"verif/layout", design, markers, count)
    boxes = [tuple(map(int, s.split()[1:])) for s in markers.read_text().splitlines()
             if s.strip().startswith("box ")]
    require(len(boxes) == count, "Unread marker")
    stripes = columns(design)
    expected = k.Region()
    for b in stripes:
        expected.insert(b)
    layout, kit = read(gds), read(foundry)
    top, macro, source = layout.top_cell(), layout.cell(RAM), kit.top_cell()
    require(source.name == RAM and macro and top.name == design.stem and
            macro.parent_cells() == 1 and len(list(macro.each_parent_inst())) == 1,
            "Different GDS hierarchy")
    instance, = (i for i in top.each_inst() if i.cell_index == macro.cell_index())
    require(not instance.is_regular_array() and not instance.cplx_trans.is_complex(),
            "Array or complex SRAM placement")
    transform = instance.trans
    boundary = macro.bbox(layout.layer(189, 4)).transformed(transform)
    layer = layout.layer(50, 0)
    original = geometry(source, kit.layer(50, 0)).transformed(TRANSFORM)
    actual = geometry(macro, layer).transformed(transform)
    # Check all top metal under the footprint. Ignore vias and other layers.
    drawn = (k.Region(top.shapes(layer)) & k.Region(OUTLINE)).merged()
    verify_view(transform, boundary, original, actual, drawn, expected)
    require(not any(i.cell_index != macro.cell_index() and i.bbox().overlaps(OUTLINE)
                    and not i.cell.bbox(layer).empty() for i in top.each_inst()),
            "Other cell with Metal4 in SRAM footprint")
    margin = verify_boxes(boxes, drawn, actual)
    return dict(klayout=k.__version__, gds=views["gds"], sram=GDS_HASH,
                outline_nm=coords(boundary), metal4_shapes=actual.count(),
                metal4_area_nm2=actual.area(), stripes=drawn.count(),
                stripe_area_nm2=drawn.area(), extraction=checked, clearance_nm=margin,
                controls=controls(transform, boundary, original, actual, drawn, expected, stripes))


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for name in ("pdk", "physical", "extraction", "record", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    result = verify(args.pdk, args.physical, args.extraction, args.record)
    dump(args.out, result)
    print(json.dumps(result, indent=2))
