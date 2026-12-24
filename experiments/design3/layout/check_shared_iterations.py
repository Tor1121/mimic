# SPDX-License-Identifier: Apache-2.0
"""Compare all completed local and hosted DRT tables, wire lengths and vias."""
import gzip
from pathlib import Path
import re

from routing import iterations

ROOT = Path(__file__).parent/"routing"


def read(name):
    return gzip.decompress((ROOT/f"e1-49-{name}.log.gz").read_bytes()).decode()


def reports(log):
    rows, = iterations.read(log)
    table = []
    starts = list(iterations.START.finditer(log))
    for i,row in enumerate(rows):
        if "count" not in row:
            break
        section = log[starts[i].end():starts[i+1].start()]
        # Compare each individual cell in the table, in addition to the marginals.
        count, = iterations.COUNT.finditer(section)
        time = iterations.TIME.search(section,count.end())
        matrix = section[count.end():time.start()].split()
        wires = section[section.index("Total wire length = "):].split()
        assert "Viol/Layer" in matrix and "Up-via" in wires
        length, = re.findall(r"^Total wire length = (\d+) um\.",section,re.M)
        layers = re.findall(r"^Total wire length on LAYER (\w+) = (\d+) um\.",section,re.M)
        assert [name for name,size in layers]==["Metal1","Metal2","Metal3","Metal4","TopMetal1"]
        # Per-layer lengths are reported to whole micrometres.
        assert 0 <= int(length) - sum(int(v) for k,v in layers) < len(layers)
        vias, = re.findall(r"^Total number of vias = (\d+)\.",section,re.M)
        assert int(vias)==int(wires[-1])
        table.append((row["iteration"],row["mode"],row["count"],matrix,wires))
    return table,iterations.totals(rows)


def test_all_hosted_ordinary_marker_tables_and_wires_reproduce():
    hosted = read("hosted-ndr-none-drt")
    local = read("ndr-none-probe14")
    assert local.startswith(read("ndr-none-probe12"))
    assert read("ndr-none-probe12").startswith(read("ndr-none-probe9"))
    first,remote = reports(hosted)
    second,here = reports(local)
    assert len(first)==15 and first==second
    assert remote==dict(completed=15,cpu=63895,elapsed=17372,last=1282,open_iteration=15)
    assert here==dict(completed=15,cpu=59877,elapsed=25275,last=1282,open_iteration=15)
    assert first[-1][3]==("Viol/Layer Metal2 Metal3 Metal4 "
                          "Metal Spacing 294 77 1 Short 653 208 49").split()
    assert first[-1][4][:6]=="Total wire length = 3548968 um.".split()
    assert first[-1][4][-1]=="425738"
