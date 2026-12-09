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
    near = [VPWR[0] + 2.7] + VPWR[1:]                         # 0.11 um from the ground column, 0.21 is the rule
    bad, _ = ms.check(layout(vpwr=near), [MAP])
    assert any("0.110 um from the macro's VSS! column" in b for b in bad)


def test_a_supply_shape_on_another_layer_over_the_macro_is_found():
    bad, _ = ms.check(layout(extra="\n    NEW Metal3 440 + SHAPE STRIPE ( 20000 100000 ) ( 60000 * )"), [MAP])
    assert any("a wire shape of VPWR on Metal3 over the macro" in b for b in bad)
    bad, _ = ms.check(layout(extra="\n    NEW Metal3 0 + SHAPE STRIPE ( 9025 100000 ) via3_4_2100_440_1_5_410_410"), [MAP])
    assert any("a via shape of VPWR on Metal3 over the macro" in b for b in bad)


def test_a_supply_pin_left_without_a_stripe_is_found():
    only_band = [x for x in VPWR if 100 < x < 140]             # the columns that are VDD! from end to end
    bad, _ = ms.check(layout(vpwr=only_band), [MAP])
    assert bad == ["u_store.u_sram: no stripe on any VDDARRAY! column"]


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
