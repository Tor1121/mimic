"""verif/layout/macro_supply.py: the supply over the memory macro, checked
on the macro's real shapes. The stripes below are the ones of the first
trial build with the macro (explore run 48235423394)."""
import importlib.util
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("macro_supply", ROOT / "verif" / "layout" / "macro_supply.py")
ms = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ms)

MAP = json.loads((ROOT / "verif" / "layout" / "RM_IHPSG13_1P_1024x16_c2_bm_bist.supply.json").read_text())
VPWR = [9.025, 31.505, 53.985, 76.465, 108.885, 134.635, 155.815, 178.295, 189.535, 200.775, 234.495]
VGND = [14.645, 37.125, 59.605, 82.085, 103.735, 139.785, 150.195, 183.915, 195.155, 206.395, 228.875]


def layout(vpwr=VPWR, vgnd=VGND, extra="", orient="FS", origin=(3360, 3780)):
    def net(name, xs):
        segs = ["Metal4 2810 + SHAPE STRIPE ( %d 3780 ) ( * 706860 )" % round(x * 1000) for x in xs]
        segs += ["Metal4 2100 + SHAPE STRIPE ( 300000 3780 ) ( * 706860 )",           # a stripe beside the macro
                 "Metal1 440 + SHAPE FOLLOWPIN ( 250560 351320 ) ( 1721280 * )",       # a rail above it
                 "Metal3 0 + SHAPE STRIPE ( 300000 351320 ) via3_4_2100_440_1_5_410_410"]
        return "- %s ( PIN %s )\n  + ROUTED %s ;" % (name, name, "\n    NEW ".join(segs) + extra if name == "VPWR" else "\n    NEW ".join(segs))
    return """VERSION 5.8 ;
UNITS DISTANCE MICRONS 1000 ;
COMPONENTS 2 ;
- u_store.u_sram RM_IHPSG13_1P_1024x16_c2_bm_bist + FIXED ( %d %d ) %s ;
- u_core.x sg13cmos5l_inv_1 + PLACED ( 400000 400000 ) N ;
END COMPONENTS
SPECIALNETS 2 ;
%s
%s
END SPECIALNETS
""" % (origin[0], origin[1], orient, net("VPWR", vpwr), net("VGND", vgnd))


def test_the_macro_has_nothing_on_that_layer_but_its_supply_columns():
    pins = {tuple(r) for rects in MAP["pins"].values() for r in rects}
    assert len(MAP["shapes"]) == 56 and {tuple(s) for s in MAP["shapes"]} == pins
    gaps = [(a, b) for a in MAP["pins"]["VDD!"] for b in MAP["pins"]["VDDARRAY!"] if a[0] == b[0]]
    assert len(gaps) == 16 and all(round(b[1] - a[3], 3) == 6.64 for a, b in gaps)


def test_the_trial_s_stripes_pass_and_cross_nine_gaps():
    bad, seen = ms.check(layout(), [MAP])
    assert bad == []
    assert seen == ["u_store.u_sram (RM_IHPSG13_1P_1024x16_c2_bm_bist at 3.36, 3.78, FS): "
                    "22 supply stripes on its columns, 9 stretches of stripe over empty space"]


def test_a_stripe_on_the_other_net_s_column_is_found():
    moved = [VPWR[0] + 5.62] + VPWR[1:]                       # onto the ground column beside it
    bad, _ = ms.check(layout(vpwr=moved), [MAP])
    assert any("VPWR at x 13.240..16.050 is on the macro's VSS! column" in b for b in bad)


def test_a_stripe_too_close_to_the_other_net_is_found():
    near = [VPWR[0] + 2.7] + VPWR[1:]                         # 0.11 um from the ground column
    bad, _ = ms.check(layout(vpwr=near), [MAP])
    assert any("0.110 um from the macro's VSS! column" in b for b in bad)


def test_the_spacing_is_the_one_for_wide_metal():
    """Between narrow shapes Metal4 needs 0.21 um; beside a shape as wide and
    as long as a supply stripe it needs 0.24 um. 0.22 um is too close."""
    assert MAP["spacing"] == 0.24
    bad, _ = ms.check(layout(vpwr=[VPWR[0] + 2.59] + VPWR[1:]), [MAP])
    assert any("0.220 um from the macro's VSS! column" in b for b in bad)
    assert ms.check(layout(vpwr=[VPWR[0] + 2.57] + VPWR[1:]), [MAP])[0] == []      # 0.24 um: allowed


def test_a_stripe_too_wide_for_the_spacing_checked_is_refused():
    wide = layout().replace("Metal4 2810 + SHAPE STRIPE ( 9025 ", "Metal4 10000 + SHAPE STRIPE ( 9025 ")
    assert any("10.00 um wide over the macro" in b for b in ms.check(wide, [MAP])[0])


def test_a_supply_shape_on_another_layer_over_the_macro_is_found():
    bad, _ = ms.check(layout(extra="\n    NEW Metal3 440 + SHAPE STRIPE ( 20000 100000 ) ( 60000 * )"), [MAP])
    assert any("a wire shape of VPWR on Metal3 over the macro" in b for b in bad)
    bad, _ = ms.check(layout(extra="\n    NEW Metal3 0 + SHAPE STRIPE ( 9025 100000 ) via3_4_2100_440_1_5_410_410"), [MAP])
    assert any("a via shape of VPWR on Metal3 over the macro" in b for b in bad)


def test_a_supply_pin_left_without_a_stripe_is_found():
    only_band = [x for x in VPWR if 100 < x < 140]             # the columns that are VDD! from end to end
    bad, _ = ms.check(layout(vpwr=only_band), [MAP])
    assert bad == ["u_store.u_sram: no stripe on any of 16 VDDARRAY! columns that the macro joins to no other (x 7.620 first)"]


def test_the_macro_joins_every_column_of_a_pin_inside():
    """Traced in the macro's layout, Metal1 to Metal4: each of the three
    supply pins is one piece of metal, so a column no stripe touches is fed
    from one a stripe does touch."""
    assert {pin: [len(i) for i in islands] for pin, islands in MAP["islands"].items()} \
        == {"VSS!": [20], "VDD!": [20], "VDDARRAY!": [16]}
    twelve = ms.check(layout(vpwr=[9.025, 53.985, 108.885, 134.635, 189.535, 234.495],
                             vgnd=[14.645, 59.605, 103.735, 150.195, 195.155, 228.875]), [MAP])
    assert twelve == ([], ["u_store.u_sram (RM_IHPSG13_1P_1024x16_c2_bm_bist at 3.36, 3.78, FS): "
                           "12 supply stripes on its columns, 4 stretches of stripe over empty space"])


def test_columns_the_macro_does_not_join_each_need_a_stripe():
    """A macro whose two halves of the array supply were separate pieces of
    metal: stripes on the left half only would leave the right half dark, and
    the comparison of layout with circuit could not see it."""
    xs = [r[0] for r in MAP["pins"]["VDDARRAY!"]]
    split = dict(MAP, islands=dict(MAP["islands"], **{"VDDARRAY!": [[i for i, x in enumerate(xs) if x < 100],
                                                                    [i for i, x in enumerate(xs) if x >= 100]]}))
    assert ms.check(layout(), [split])[0] == []                                    # stripes on both halves
    left = [x for x in VPWR if x < 140]
    assert ms.check(layout(vpwr=left), [MAP])[0] == []                             # the real macro: joined
    assert ms.check(layout(vpwr=left), [split])[0] == [
        "u_store.u_sram: no stripe on any of 8 VDDARRAY! columns that the macro joins to no other (x 154.410 first)"]
    assert "does not say which columns" in ms.check(layout(), [{k: v for k, v in MAP.items() if k != "islands"}])[0][0]


def test_the_place_and_the_orientation_are_taken_into_account():
    """The stripes still lie on the macro's columns when it is turned the
    other way up or mirrored (its columns are the same from both sides), and
    no longer when it is moved half a column pitch."""
    assert ms.check(layout(orient="N"), [MAP])[0] == []
    assert ms.check(layout(orient="FN"), [MAP])[0] == []
    assert ms.check(layout(origin=(3360 + 5620, 3780)), [MAP])[0] != []
    cut_at_the_gap = ms.check(layout(orient="N"), [MAP])[1][0]
    assert "9 stretches" in cut_at_the_gap


def test_a_macro_without_a_map_is_not_passed_over():
    bad, _ = ms.check(layout().replace("1024x16", "512x16"), [MAP])
    assert bad == ["no map for the macro(s) RM_IHPSG13_1P_512x16_c2_bm_bist"]
    assert ms.check(layout().replace("- u_store.u_sram RM_IHPSG13_1P_1024x16_c2_bm_bist + FIXED ( 3360 3780 ) FS ;\n", ""), [MAP]) \
        == ([], ["no memory macro in this layout"])


# ---- the two other checks that report the macro ---------------------------------
#
# Magic's design-rule report and the entries of its extraction, as the second
# trial build gave them (gds run 48245371602): 115,228 boxes, all inside the
# macro, and fourteen entries on the nine stretches of stripe over the band
# between the macro's two rows of supply columns.

def report(*rules, count=None):
    text, n = "tt_um_tor1121_mimic\n" + "-" * 40 + "\n", 0
    for rule, boxes in rules:
        text += rule + "\n" + "-" * 40 + "\n"
        for b in boxes:
            text += " %.3fum %.3fum %.3fum %.3fum\n" % b
            n += 1
        text += "-" * 40 + "\n"
    return text + "[INFO] COUNT: %d\n[INFO] Should be divided by 3 or 4\n" % (n if count is None else count)


INSIDE = [("Metal2 minimum area < 5760 (M2.d)", [(3.4, 294.015, 3.87, 294.285), (95.72, 294.015, 96.19, 294.285)]),
          ("Can't overlap those layers", [(100.0, 50.0, 100.2, 50.3)])]
BAND = (59007, 60231)                         # y of the band, in Magic's units of 5 nm: 295.035 to 301.155 um
ENTRIES = [(1524, 1977), (1975, 2086), (6020, 6177), (6175, 6582), (10516, 11078), (15012, 15574), (30882, 31377),
           (31375, 31444), (35378, 35577), (35575, 35940), (37626, 38188), (39874, 40436), (46618, 46777), (46775, 47180)]


def feedback(entries=ENTRIES, band=BAND, text="Illegal overlap between obsm4 and metal4 (types do not connect)"):
    return "".join('box %d %d %d %d\nfeedback add "%s" medium\n' % (x0, band[0], x1, band[1], text) for x0, x1 in entries)


def test_magic_s_errors_inside_the_macro_pass_and_are_counted():
    bad, seen = ms.magic_drc(layout(), [MAP], report(*INSIDE))
    assert bad == []
    assert seen[0] == "Magic's report: 3 boxes under 2 rules, 3 inside a macro's outline, 0 outside"


def test_one_error_outside_the_macro_is_found():
    ours = ("Metal2 spacing < 0.21um (M2.b)", [(400.0, 400.0, 400.2, 400.3)])
    bad, _ = ms.magic_drc(layout(), [MAP], report(*INSIDE, ours))
    assert bad == ['outside every macro: "Metal2 spacing < 0.21um (M2.b)" at (400.000, 400.000) to (400.200, 400.300)']
    straddling = ("Metal2 minimum area < 5760 (M2.d)", [(240.0, 100.0, 240.3, 100.2)])      # the outline ends at x 240.16
    bad, _ = ms.magic_drc(layout(), [MAP], report(straddling))
    assert len(bad) == 1 and bad[0].startswith("outside every macro")


def test_an_error_of_the_stripe_layer_is_found_even_inside_the_macro():
    bad, _ = ms.magic_drc(layout(), [MAP], report(("Metal4 spacing < 0.21um (M4.b)", [(9.0, 100.0, 9.2, 100.3)])))
    assert len(bad) == 1 and "a rule of the stripe layer" in bad[0]


def test_a_report_that_was_not_read_whole_is_not_passed():
    bad, _ = ms.magic_drc(layout(), [MAP], report(*INSIDE, count=4))
    assert bad == ["Magic's report says 4 errors and 3 boxes were read from it"]
    bad, _ = ms.magic_drc(layout(), [MAP], "")
    assert bad == ["Magic's report says nothing of errors and 0 boxes were read from it"]


def test_the_trial_s_fourteen_overlap_entries_are_its_nine_crossings():
    bad, seen = ms.overlaps(layout(), [MAP], feedback())
    assert bad == []
    assert seen == ["14 overlap entries, on 9 stretches of supply stripe over a macro's blockage where its layout is empty"]


def test_an_overlap_of_another_kind_or_place_is_found():
    bad, _ = ms.overlaps(layout(), [MAP], feedback(text="Illegal overlap between metal3 and metal4 (types do not connect)"))
    assert len(bad) == 14 and all("an entry of another kind" in b for b in bad)
    bad, _ = ms.overlaps(layout(), [MAP], feedback(entries=[(90000, 90400)]))                # beside the macro
    assert len(bad) == 1 and "outside every macro" in bad[0]
    bad, _ = ms.overlaps(layout(), [MAP], feedback(entries=[(4000, 4400)]))                  # over the macro, on no stripe
    assert len(bad) == 1 and "not inside one supply stripe" in bad[0]
    bad, _ = ms.overlaps(layout(), [MAP], feedback(band=(40000, 41000)))                     # on the stripes, where the columns are
    assert len(bad) == 14 and all("on a real shape of the macro" in b for b in bad)


def test_an_overlap_that_only_touches_the_macro_s_metal_is_found():
    """The gap runs from y 294.775 to 301.415 um. Magic's boxes are in 5 nm units.
    On a mirrored macro, coincident edges differ by a rounding error."""
    low, high = 58955, 60283
    for band in ((low, high - 1), (low + 1, high), (low, high)):
        bad, _ = ms.overlaps(layout(), [MAP], feedback(band=band))
        assert len(bad) == 14 and all("on a real shape of the macro" in b for b in bad), band
    assert ms.overlaps(layout(), [MAP], feedback(band=(low + 1, high - 1)))[0] == []
