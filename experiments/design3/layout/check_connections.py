# SPDX-License-Identifier: Apache-2.0
"""Controls for final connectivity review after transient routing warnings."""
import pytest

import connections as c

DEF = """NETS 2 ;
    - ena ( PIN ena ) + USE SIGNAL ;
    - clk ( PIN clk )
      ( a.b A ) + USE CLOCK
      + ROUTED Metal3 ( 1 2 ) ( 3 * ) ;
END NETS
"""
SPEF = r"""*NAME_MAP
*1 clk
*2 a\.b

*PORTS
clk I

*D_NET *1 0.234
*CONN
*P clk I
*I *2:A I *D cell
*CAP
1 *2:A 0.234
*RES
1 clk *1:1 1.1
2 *1:1 *2:A 0.08
*END
"""
WARN = "[WARNING EST-0026] Missing route to pin a.b/A in net clk.\n"


def trial(path,d=DEF,s=SPEF,w=WARN):
    files = [path/name for name in ("placed.def","timed.spef","repair.log")]
    for p,value in zip(files,(d,s,w)):
        p.write_text(value)
    return c.review(*files)


def test_single_connection(tmp_path):
    record=trial(tmp_path,w=WARN*3)
    assert record["nets"]==1 and record["terminals"]==record["resistors"]==2
    assert record["warnings"]==3 and record["unique_pins"]==record["named_nets"]==1
    assert record["unused_port"]=="ena" and record["changed_net"]==[]


def test_named_pin_moved(tmp_path):
    record=trial(tmp_path,w=WARN.replace("net clk","net former"))
    assert record["changed_net"]==[dict(pin="a.b/A",before="former",after="clk")]


@pytest.mark.parametrize("old,new",[
    ("*2:A 0.08","*1:3 0.08"),
    ("*2:A I","*2:B I"),
    ("*1:1 1.1","*1:1 -1.1"),
    ("*1:1 1.1","*1:1 nan"),
    ("*RES",""),
    ("*END",""),
    ("*P clk I","*P clk I\n*P clk I"),
    ("*1 clk","*1 foo"),
    ("*1 clk","*1 clk\n*1 clk"),
])
def test_bad_spef(tmp_path,old,new):
    with pytest.raises(ValueError):
        trial(tmp_path,s=SPEF.replace(old,new))


@pytest.mark.parametrize("old,new",[
    ("ena )","other )"),("NETS 2","NETS 1"),("END NETS",""),("a.b A","a.b B"),
])
def test_bad_def(tmp_path,old,new):
    with pytest.raises(ValueError):
        trial(tmp_path,d=DEF.replace(old,new))


def test_warned_pin_missing(tmp_path):
    with pytest.raises(ValueError,match="Missing or ambiguous"):
        trial(tmp_path,w=WARN.replace("a.b/A","a.b/H"))
