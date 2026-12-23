# SPDX-License-Identifier: Apache-2.0
"""Both kinds of overlap and partial or shifted placement reports must fail."""
import pytest

from footprints import audit, parse, sizes


LEF = """MACRO buf
  CLASS CORE ;
  ORIGIN 0 0 ;
  SIZE 0.96 BY 3.78 ;
END buf
MACRO spacer
  CLASS CORE SPACER ;
  ORIGIN 0 0 ;
  SIZE 0.48 BY 3.78 ;
END spacer
MACRO mem
  CLASS BLOCK ;
  ORIGIN 0 0 ;
  SIZE 2 BY 2 ;
END mem
"""

DEF = """UNITS DISTANCE MICRONS 1000 ;
DIEAREA ( 0 0 ) ( 5000 10000 ) ;
ROW A CoreSite 0 0 N DO 10 BY 1 STEP 480 0 ;
ROW B CoreSite 0 3780 FS DO 10 BY 1 STEP 480 0 ;
COMPONENTS 4 ;
    - a buf + SOURCE TIMING + PLACED ( 0 0 ) N ;
    - b spacer + PLACED ( 960 0 ) FN ;
    - c buf + PLACED ( 0 3780 ) S ;
    - m mem + FIXED ( 1440 0 ) FS ;
END COMPONENTS
"""


def test_touch_allowed():
    stats = audit(parse(DEF, sizes(LEF))[2])
    assert stats["components"] == 4 and stats["spacers"] == 1
    assert stats["non_spacer_area_um2"] == 7.2576 and stats["spacer_area_um2"] == 1.8144
    assert stats["placement_overlaps"] == 0


@pytest.mark.parametrize("old,new", [
    ("( 960 0", "( 480 0"), ("( 1440 0", "( 1439 0"), ("( 0 3780 ) S", "( 0 3780 ) N"),
    ("( 960 0", "( 961 0"), ("( 0 3780", "( 0 3781"), ("c buf", "b buf"),
    ("( 1440 0", "( 3001 0"), ("0 3780 FS", "0 3779 FS"), ("STEP 480", "STEP 481"),
    ("COMPONENTS 4", "COMPONENTS 3"), ("MICRONS 1000", "MICRONS 1"), ("FIXED", "PLACED"),
    ("b spacer", "b missing"), ("( 0 3780", "( 4320 3780"),
])
def test_corrupt_def(old, new):
    assert old in DEF
    with pytest.raises(ValueError):
        audit(parse(DEF.replace(old, new), sizes(LEF))[2])


@pytest.mark.parametrize("old,new", [
    ("ORIGIN 0 0", "ORIGIN 0 1"), ("0.96", "0.9601"), ("END mem", "END ram"),
    ("CLASS CORE ;", "CLASS OTHER ;"), ("MACRO buf", "MACRO spacer"),
])
def test_corrupt_lef(old, new):
    with pytest.raises(ValueError):
        audit(parse(DEF, sizes(LEF.replace(old, new)))[2])
