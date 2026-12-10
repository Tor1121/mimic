"""flow/macro_stripes.py: the build step that runs the tile's power stripes
over the memory macro's own supply columns. The planning is plain Python and
is tested here; the part that reads and writes OpenROAD's database runs in
the build, where verif/layout/macro_supply.py checks its result.

The first scene is the chip's: the macro's supply pins as its abstract gives
them and the twelve stripes pdngen cuts at the macro (gds run 48336460043).
The others are small scenes with one fault each."""
import importlib.util
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("macro_stripes", ROOT / "flow" / "macro_stripes.py")
ms = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ms)

MAP = json.loads((ROOT / "verif" / "layout" / "RM_IHPSG13_1P_1024x16_c2_bm_bist.supply.json").read_text())
NET = {"VDD!": "VPWR", "VDDARRAY!": "VPWR", "VSS!": "VGND"}
BOTTOM, TOP = 3560, 707080            # the tile's uncut stripes
CUT = 340720                          # where pdngen cuts a stripe above the macro
SPACING, REACH = 240, 16800


def sram(ox=3360, oy=3780):
    """The 1,024-word macro as it is placed in the chip (turned over: FS)."""
    w, h = [round(v * 1000) for v in MAP["size"]]
    pins = []
    for name, rects in MAP["pins"].items():
        for r in rects:
            x1, y1, x2, y2 = [round(v * 1000) for v in r]
            pins.append(ms.Pin(name, NET[name], ox + x1, oy + h - y2, ox + x2, oy + h - y1))
    return ms.Macro("u_sram", ox, oy, ox + w, oy + h, pins)


def rails(first=343980, x1=2880, x2=1721280):
    out = []
    for k in range(96):
        y = first + 3780 * k
        out.append(ms.Rail("VGND" if k % 2 == 0 else "VPWR", x1, y - 220, x2, y + 220))
    return out


def grid(macro_right=240160):
    """pdngen's grid: a VPWR and a VGND stripe every 44.96 um, cut over the macro."""
    stripes, vias = [], []
    for k in range(38):
        for net, x in (("VPWR", 9030 + 44960 * k), ("VGND", 14650 + 44960 * k)):
            cut = x - 1050 < macro_right
            s = ms.Stripe(net, x - 1050, CUT if cut else BOTTOM, x + 1050, TOP)
            stripes.append(s)
            for r in rails():
                if r.net == net and s.y1 <= (r.y1 + r.y2) // 2 <= s.y2:
                    for name in ("via1", "via2", "via3"):
                        vias.append(ms.Via(net, name, x, (r.y1 + r.y2) // 2, 2100))
    return stripes, vias


def centres(plan, net):
    return sorted((s.x1 + s.x2) // 2 for s in plan.add if s.net == net)


def test_the_chips_twelve_cut_stripes_go_to_the_nearest_columns():
    stripes, vias = grid()
    p = ms.plan(stripes, vias, rails(), [sram()], SPACING, REACH)
    assert centres(p, "VPWR") == [9025, 53985, 108885, 134635, 189535, 234495]
    assert centres(p, "VGND") == [14645, 59605, 103735, 150195, 195155, 228875]
    assert len(p.remove) == 12 and {(s.y1, s.y2) for s in p.remove} == {(CUT, TOP)}
    assert {(s.y1, s.y2, s.x2 - s.x1) for s in p.add} == {(BOTTOM, TOP, 2810)}       # full height, the column's width


MORE = [("VPWR", x) for x in (31505, 76465, 155815, 178295, 200775)] + \
       [("VGND", x) for x in (37125, 82085, 139785, 183915, 206395)]


def test_ten_more_stripes_by_name_give_the_twenty_two_of_the_build_that_passed():
    """gds run 48336460043 had 22 stripes over the macro; the build with the
    twelve alone kept less margin. The ten others are asked for by name."""
    stripes, vias = grid()
    p = ms.plan(stripes, vias, rails(), [sram()], SPACING, REACH, MORE)
    assert centres(p, "VPWR") == [9025, 31505, 53985, 76465, 108885, 134635, 155815, 178295, 189535, 200775, 234495]
    assert centres(p, "VGND") == [14645, 37125, 59605, 82085, 103735, 139785, 150195, 183915, 195155, 206395, 228875]
    assert {(s.y1, s.y2, s.x2 - s.x1) for s in p.add} == {(BOTTOM, TOP, 2810)}
    per_stripe = {}
    for v, nx in p.moved_vias:
        per_stripe.setdefault((v.net, nx), set()).add((v.name, v.y))
    assert len(per_stripe) == 22 and {len(rows) for rows in per_stripe.values()} == {48 * 3}
    assert len({frozenset(rows) for (net, nx), rows in per_stripe.items() if net == "VPWR"}) == 1     # the same rails for all


@pytest.mark.parametrize("more, message", [
    ([("VPWR", 31000)], "no free column for the stripe asked for: VPWR at x = 31000"),        # no column there
    ([("VPWR", 37125)], "no free column for the stripe asked for: VPWR at x = 37125"),        # a ground column
    ([("VPWR", 9025)], "the VPWR column at x = 9025 has a stripe already"),
    ([("VPWR", 31505), ("VPWR", 31505)], "the VPWR column at x = 31505 has a stripe already"),
])
def test_a_stripe_asked_for_where_it_cannot_go_stops_the_step(more, message):
    stripes, vias = grid()
    with pytest.raises(ms.StripeError, match=message):
        ms.plan(stripes, vias, rails(), [sram()], SPACING, REACH, more)


def test_every_via_moves_with_its_stripe_to_the_same_rail():
    stripes, vias = grid()
    p = ms.plan(stripes, vias, rails(), [sram()], SPACING, REACH)
    on_cut = [v for v in vias if any(s.net == v.net and s.x1 <= v.x <= s.x2 for s in p.remove)]
    assert sorted(v for v, nx in p.moved_vias) == sorted(on_cut) and len(on_cut) == 12 * 48 * 3
    new = {(s.net, (s.x1 + s.x2) // 2) for s in p.add}
    assert {(v.net, nx) for v, nx in p.moved_vias} == new                           # each lands on a new stripe
    assert all(v.y > 340240 for v, nx in p.moved_vias)                              # and none over the macro


def test_every_supply_pin_of_the_macro_gets_a_stripe():
    stripes, vias = grid()
    p = ms.plan(stripes, vias, rails(), [sram()], SPACING, REACH)
    m = sram()
    for name in ("VDD!", "VDDARRAY!", "VSS!"):
        assert any(ms._gap(s.x1, s.x2, q.x1, q.x2) < 0 for s in p.add for q in m.pins
                   if q.name == name and q.net == s.net)


def test_a_stripe_only_ever_lies_on_columns_of_its_own_net():
    m = sram()
    cols = ms.columns(m, SPACING)
    assert len(cols["VGND"]) == 20 and len(cols["VPWR"]) == 20
    for net, cs in cols.items():
        for c in cs:
            assert all(q.net == net for q in m.pins if ms._gap(c[0], c[1], q.x1, q.x2) < SPACING)


# --- small scenes: one macro with three columns, one cut stripe of each net -------------------------------

def small(pins=None, stripes=None, the_rails=None):
    pins = pins or [ms.Pin("VDD", "VPWR", 1000, 0, 1300, 5000),
                    ms.Pin("VSS", "VGND", 2000, 0, 2300, 5000),
                    ms.Pin("VDD", "VPWR", 3000, 0, 3300, 5000)]
    macro = ms.Macro("m", 0, 0, 4000, 5000, pins)
    stripes = stripes or [ms.Stripe("VPWR", 1100, 5500, 1300, 9000), ms.Stripe("VGND", 2500, 5500, 2700, 9000),
                          ms.Stripe("VPWR", 8000, 0, 8200, 9000), ms.Stripe("VGND", 8500, 0, 8700, 9000)]
    the_rails = the_rails or [ms.Rail("VPWR", 0, 6000, 9000, 6100), ms.Rail("VGND", 0, 7000, 9000, 7100)]
    vias = [ms.Via("VPWR", "v", 1200, 6050, 200), ms.Via("VGND", "v", 2600, 7050, 200)]
    return stripes, vias, the_rails, [macro]


def test_small_scene():
    p = ms.plan(*small(), 100, 1000)
    assert sorted(p.add) == [ms.Stripe("VGND", 2000, 0, 2300, 9000), ms.Stripe("VPWR", 1000, 0, 1300, 9000)]
    assert sorted((v.net, nx, v.y) for v, nx in p.moved_vias) == [("VGND", 2150, 7050), ("VPWR", 1150, 6050)]


def test_a_stripe_cut_in_two_becomes_one():
    s, v, r, m = small()
    s = [x for x in s if x.x1 != 1100] + [ms.Stripe("VPWR", 1100, 5500, 1300, 9000)]
    m = [ms.Macro("m", 0, 1000, 4000, 5000, [q._replace(y1=1000) for q in m[0].pins])]
    s.append(ms.Stripe("VPWR", 1100, 0, 1300, 600))                    # the piece below the macro
    p = ms.plan(s, v, r, m, 100, 1000)
    assert len([x for x in p.remove if x.net == "VPWR"]) == 2 and centres(p, "VPWR") == [1150]


@pytest.mark.parametrize("change, message", [
    (lambda s, v, r, m: s.append(ms.Stripe("VPWR", 6000, 4000, 6200, 9000)), "is cut and 0 macros explain it"),
    (lambda s, v, r, m: r.__setitem__(0, ms.Rail("VPWR", 1200, 6000, 9000, 6100)), "no VPWR rail at y = 6050 reaches"),
    (lambda s, v, r, m: m.__setitem__(0, m[0]._replace(pins=m[0].pins[:1] + m[0].pins[2:])), "no free VGND column"),
    (lambda s, v, r, m: m[0].pins.append(ms.Pin("VDDX", "VPWR", 3500, 0, 3600, 100)), "pin VDDX would have no VPWR stripe"),
    (lambda s, v, r, m: s.append(ms.Stripe("VGND", 1350, 0, 1450, 9000)), "would be 50 from the VGND stripe"),
    (lambda s, v, r, m: v.append(ms.Via("VPWR", "v", 1200, 5600, 200)), "no VPWR rail at y = 5600"),
])
def test_what_stops_the_step(change, message):
    s, v, r, m = small()
    change(s, v, r, m)
    with pytest.raises(ms.StripeError, match=message):
        ms.plan(s, v, r, m, 100, 1000)


@pytest.mark.parametrize("beside", [ms.Pin("D[0]", None, 1350, 0, 1400, 100),       # a signal pin
                                    ms.Pin("VSS", "VGND", 1350, 4000, 1450, 4100)])   # a piece of the other supply
def test_a_column_with_other_metal_beside_it_is_passed_over(beside):
    s, v, r, m = small()
    assert centres(ms.plan(s, v, r, m, 100, 1000), "VPWR") == [1150]
    m[0].pins.append(beside)                    # 50 from the column at 1000..1300, anywhere along its height
    assert centres(ms.plan(s, v, r, m, 100, 1000), "VPWR") == [3150]


def test_a_macro_turned_by_a_quarter_is_refused():
    class Box:
        def xMin(self): return 0
        def yMin(self): return 0
    class Master:
        def getWidth(self): return 100
        def getHeight(self): return 200
    class Inst:
        def __init__(self, o): self.o = o
        def getBBox(self): return Box()
        def getOrient(self): return self.o
        def getName(self): return "m"
    assert ms._to_chip(Inst("R0"), Master(), (10, 20, 30, 50)) == (10, 20, 30, 50)
    assert ms._to_chip(Inst("MX"), Master(), (10, 20, 30, 50)) == (10, 150, 30, 180)      # turned over: DEF's FS
    assert ms._to_chip(Inst("MY"), Master(), (10, 20, 30, 50)) == (70, 20, 90, 50)
    assert ms._to_chip(Inst("R180"), Master(), (10, 20, 30, 50)) == (70, 150, 90, 180)
    with pytest.raises(ms.StripeError, match="quarter"):
        ms._to_chip(Inst("R90"), Master(), (10, 20, 30, 50))
