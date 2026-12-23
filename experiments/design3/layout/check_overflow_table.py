# SPDX-License-Identifier: Apache-2.0
"""Check the documented placement comparison against raw per-layer logs and grids."""
from hashlib import sha256
import gzip
import json
import re

import grt_read
from routing import metal3


def test_overflow_table():
    root = metal3.HERE
    section = (root/"README.md").read_text().split(
        "### Which placements are worth a detailed route?\n", 1)[1].split("\n## ", 1)[0]
    rows = [s for s in section.splitlines() if s.startswith("| [")]
    done = set()
    for row in rows:
        label, *numbers = [cell.strip() for cell in row.strip("|").split("|")]
        name, = re.findall(r"\((e1-49-[a-z0-9-]+)-metal3\.json\.gz\)", label)
        assert name not in done
        done.add(name)
        stem = name if name == "e1-49-ndr-none" else name+"-route"
        doc = metal3.load(root/(stem+".json"))
        route = doc["trials"]["ndr-none"] if "trials" in doc else doc["global_route"]
        raw = gzip.decompress((root/(stem+".log.gz")).read_bytes())
        assert route["evidence"]["openroad-globalrouting.log"] == sha256(raw).hexdigest()
        data = grt_read.log_metrics(raw.decode(), route["profile"])
        assert data["layers"] == route["layers"]
        grid = json.loads(gzip.decompress((root/(name+"-metal3.json.gz")).read_bytes()))
        assert grid["odb"] == (route if "trials" in doc else doc)["output_sha256"]["odb"]
        spatial = metal3.read_map(grid)
        layers = [data["layers"][k]["overflow"] for k in ("Metal1","Metal2","Metal3","Metal4","Total")]
        expected = layers + [spatial[k] for k in ("positive","eight","peak")]
        assert numbers == [format(v,",") for v in expected]
    assert done == {"e1-49-ndr-none", *("e1-49-"+r["id"] for r in metal3.placed_routes())}
