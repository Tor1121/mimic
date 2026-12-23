# SPDX-License-Identifier: Apache-2.0
"""Synthetic path lists with two clock groups. These do not count as a route."""
import pytest

from hold_pass import endpoints, choose, hold_paths


def mock_reports(root, damage):
    summary = {}
    for corner in hold_paths.CORNERS:
        folder = root / corner
        folder.mkdir()
        summary[corner] = {}
        for mode, metric in hold_paths.SPECS:
            records = [f"report_checks -path_delay {mode} {corner} Corner "]
            low = 10
            for group in ("asynchronous", "clk"):
                reset = group == "asynchronous"
                for i in range(1000):
                    slack = 2.1 if mode == "max" else .75
                    if mode == "min" and corner == choose.FAST and i == 0:
                        slack = .39 if reset else .21
                    if mode == "min" and corner == hold_paths.CORNERS[1] and not reset and i == 1:
                        if damage == "different":
                            slack = .15
                        if damage == "missing":
                            continue
                    low = min(low, slack)
                    pin = f"u{i}/" + ("RESET_B" if reset else "D")
                    records.append(f"Startpoint: u{i}\nPath Group: {group}\nPath Type: {mode}\n"
                                   f"{pin} ({choose.REGISTER})\nrow\n"
                                   f"data arrival time\n{slack:.6f} slack (MET)")
            summary[corner][metric] = low
            (folder / (mode + ".rpt")).write_text("\n".join(records))
    return summary


def test_separate_guards(tmp_path):
    rows = mock_reports(tmp_path, None)
    pins, hashes = endpoints(tmp_path, rows, .355)
    assert pins == b"u0/D long\nu0/RESET_B medium\n"
    assert len(hashes) == 6
    rows[choose.FAST]["hold_ns"] = .212
    with pytest.raises(ValueError, match="Wrong worst slack"):
        endpoints(tmp_path, rows, .355)


@pytest.mark.parametrize("fault,reason", [("different", "Worst-corner"), ("missing", "incomplete path list")])
def test_corner_change(tmp_path, fault, reason):
    with pytest.raises(ValueError, match=reason):
        endpoints(tmp_path, mock_reports(tmp_path, fault), .355)
