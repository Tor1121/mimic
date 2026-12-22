# SPDX-License-Identifier: Apache-2.0
"""Check the combined Pico table and keep historical layouts out of final decisions."""
import copy
from hashlib import sha256
import json

import pytest

import compare
import dev4


def test_combined():
    board = compare.current_measurements()
    assert (board["total"], board["observations"], board["followup"]) == (1036, 736, 92)
    assert board["sha256"] == sha256((compare.MEASURED/"all.tsv").read_bytes()).hexdigest()
    expected = {"main": (833, 203, 83), "candidate-A": (833, 203, 83),
                "C2": (910, 126, 16), "E1": (1011, 25, 0), "D2": (904, 132, 16)}
    for name, totals in expected.items():
        included = board["all_profiles"][name]
        observed = board["profiles"][name]
        assert (included["matched"], included["different"], included["unattended"]) == totals
        assert observed["matched"] + board["excluded"] == included["matched"]
        assert observed["different"] == included["different"] == sum(
            observed[k] for k in ("unattended", "host_only", "reserved", "oversized"))
    lead = board["profiles"]["E1"]
    assert (lead["followup"], lead["host_only"], lead["oversized"]) == (72, 2, 23)


@pytest.mark.parametrize("fault", ("earlier", "missing", "duplicate", "source", "word",
                                   "impact", "shift", "clipping", "ordinary", "label"))
def test_changed_printouts(tmp_path, fault):
    lines = (compare.MEASURED/"all.tsv").read_text().splitlines()
    row = next(i for i,s in enumerate(lines) if "\tD3Y\tlevels-irqwait-auto\t" in s)
    width = next(i for i,s in enumerate(lines) if "\tD3Y\tside-7-0-ff-00\t" in s)
    if fault == "earlier":
        lines[1] += " "
    elif fault == "missing":
        lines.pop()
    elif fault == "duplicate":
        lines[row] = lines[row-1]
    else:
        target = width if fault in ("clipping", "shift") else row
        fields = lines[target].split("\t")
        idx = {"source": 0, "word": 5, "impact": 12, "shift": 4,
               "clipping": 3, "ordinary": 4, "label": 2}[fault]
        fields[idx] = "H" if fault == "impact" else "deadbeef"
        lines[target] = "\t".join(fields)
    path = tmp_path/"sample.tsv"
    path.write_text("\n".join(lines)+"\n")
    with pytest.raises(ValueError):
        compare.measurements(path)


def test_exploration_profiles(tmp_path):
    paths = [compare.LAB/f"layout/evidence/c2-{n}.json" for n in (40, 49, 50)]
    historical = compare.reviewed(paths, True)
    archived = compare.group("C2", historical)
    assert archived["toolchain_version"] == compare.LEGACY and not archived["eligible"]
    modified = []
    for path in paths:
        simulated = compare.load(path)
        simulated.update(toolchain=dev4.identify())
        simulated["reported_checks"]["power"] = 0
        target = tmp_path/path.name
        target.write_text(json.dumps(simulated))
        modified.append(target)
    candidates = compare.reviewed(modified, True)
    preview = compare.group("C2", candidates)
    assert preview["toolchain_version"] == dev4.VERSION and not preview["eligible"]
    assert all(row["toolchain"] == dev4.identify() for row in preview["rows"])
    with pytest.raises(ValueError, match="Mixed"):
        compare.reviewed(paths[:1]+modified[1:], True)
    with pytest.raises(ValueError, match="Mixed"):
        compare.group("C2", historical[:2]+candidates[2:])
    broken = copy.deepcopy(candidates)
    broken[0]["toolchain"]["image"] = "unknown"
    with pytest.raises(ValueError, match="toolchain"):
        compare.group("C2", broken)


def test_actual_worst_corner():
    paths = [compare.LAB/f"layout/evidence/c2-{n}.json" for n in (40, 49, 50)]
    trial = compare.reviewed(paths, True)
    trial[1]["corners"][compare.assess.TYP]["hold_ns"] = .151234
    trial[1]["corners"][compare.assess.FAST]["setup_ns"] = .531234
    info = compare.group("C2", trial)
    assert info["smallest_hold_ns"] == .151234
    assert info["smallest_setup_ns"] == .531234
