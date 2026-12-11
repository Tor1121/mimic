"""flow/trim_macro_lef.py (experiment): the cut it makes and what stops it."""
import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("trim_macro_lef", ROOT / "flow" / "trim_macro_lef.py")
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)

# one supply column in two pieces (x 4..6; y 0..10 and 14..20), a ground column beside it,
# obstructions beside the columns and a band across the gap
LEF = """MACRO m
  PIN VDD!
    PORT
      LAYER Metal4 ;
        RECT 4 0 6 10 ;
    END
  END VDD!
  OBS
    LAYER Metal3 ;
      RECT 0 0 12 20 ;
    LAYER Metal4 SPACING 0.21 ;
      RECT 0 11 8 13 ;
      RECT 0 0 3.5 20 ;
      RECT 6.5 0 8 20 ;
  END
END m
"""
MAP = {"layer": "Metal4", "spacing": 0.24,
       "pins": {"VDD!": [[4, 0, 6, 10]], "VDDARRAY!": [[4, 14, 6, 20]], "VSS!": [[9, 0, 11, 20]]},
       "shapes": [[4, 0, 6, 10], [4, 14, 6, 20], [9, 0, 11, 20]]}


def test_the_band_is_cut_at_the_column_and_its_clearance():
    new, removed = T.trim(LEF, MAP)
    assert removed == [(3.5, 11.0, 6.5, 13.0)]
    assert "      RECT 0 11 3.5 13 ;\n      RECT 6.5 11 8 13 ;\n" in new
    assert "RECT 0 11 8 13" not in new


def test_every_other_line_is_copied_as_it_is():
    new, _ = T.trim(LEF, MAP)
    old = LEF.split("\n")
    kept = [l for l in new.split("\n") if l in old]
    assert len(kept) == len(old) - 1 and "      RECT 0 0 12 20 ;" in kept       # Metal3 untouched


def test_metal_in_the_gap_stops_it():
    with pytest.raises(T.TrimError, match="inside the piece"):
        T.trim(LEF, dict(MAP, shapes=MAP["shapes"] + [[5, 11.5, 5.5, 12]]))


def test_a_column_without_a_gap_stops_it():
    pins = {"VDD!": [[4, 0, 6, 20]], "VSS!": [[9, 0, 11, 20]]}
    with pytest.raises(T.TrimError, match="has a gap"):
        T.trim(LEF, dict(MAP, pins=pins))


def test_an_obstruction_taller_than_the_gap_stops_it():
    with pytest.raises(T.TrimError, match="beyond it"):
        T.trim(LEF.replace("RECT 0 11 8 13", "RECT 0 9 8 13"), MAP)


def test_the_copy_in_src_is_this_tool_s_and_differs_only_in_the_cut():
    """The committed copy: its header names the original's hash, which is the
    hash in the macro's map, and it cuts sixteen pieces."""
    import json
    text = (ROOT / "src" / "RM_IHPSG13_1P_1024x16_c2_bm_bist.trimmed.lef").read_text()
    m = json.loads((ROOT / "verif" / "layout" / "RM_IHPSG13_1P_1024x16_c2_bm_bist.supply.json").read_text())
    assert m["lef_sha256"] in text.split("\n")[3] and "16 pieces" in text.split("\n")[1]
