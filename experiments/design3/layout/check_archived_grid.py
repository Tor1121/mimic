# SPDX-License-Identifier: Apache-2.0
"""The independent power-grid check must consume the timed layout in both workspaces."""
import json
from pathlib import Path

import pytest

import dev4
import grid


def fixture(root, mode):
    run = root / "runs/wokwi"
    paths = {"metrics": {"old": 9}}
    saved = []
    for k in ("odb", "sdc"):
        relative = f"52-route/layout.{k}"
        if mode == "resume" and k == "sdc":
            old = root / "inputs" / k / ("layout." + k)
            relative = str(old)
        else:
            old = root / "original/runs/wokwi" / relative
        copy = run / "final" / k / old.name
        for p in (copy, old):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(k.encode())
        paths[k] = str(old)
        saved.append(f"{dev4.digest(old)}  runs/wokwi/{relative}\n")
        if mode == "resume":
            # Same name, different contents after the first job.
            old.write_bytes(b"unrelated")
        elif mode == "archive":
            old.unlink()
    for step in ("61-openroad-stapostpnr", "62-openroad-irdropreport"):
        (run / step).mkdir()
        dev4.dump(run / step / "state_in.json", paths)
        dev4.dump(run / step / "state_out.json", paths)
    if mode != "direct":
        (run.parent / "raw-checksums").write_text("".join(saved))
    return run


@pytest.mark.parametrize("mode", ["direct", "archive", "resume"])
def test_repeat_inputs(tmp_path, mode):
    run = fixture(tmp_path, mode)
    dest = tmp_path / "independent"
    grid.prepare(run, dest)
    state = dev4.load(dest / "state.json")
    assert state == {"metrics": {}, **{k: str(dest / ("layout." + k)) for k in ("odb", "sdc")}}
    for k in ("odb", "sdc"):
        assert Path(state[k]).read_bytes() == k.encode()
    (run / "final/odb/layout.odb").write_bytes(b"modified")
    with pytest.raises(ValueError, match="Final odb differs"):
        list(grid.current(run))


@pytest.mark.parametrize("case", ["missing", "duplicate", "tampered", "wrong name", "IR"])
def test_broken_trace(tmp_path, case):
    run = fixture(tmp_path, "archive")
    manifest = run.parent / "raw-checksums"
    odb, sdc = manifest.read_text().splitlines(keepends=True)
    if case == "IR":
        p = run / "62-openroad-irdropreport/state_out.json"
        p.write_text(json.dumps(dict(dev4.load(p), odb="updated")))
    else:
        bad = {"missing": "", "duplicate": odb + odb, "tampered": "0"*64 + odb[64:],
               "wrong name": odb.replace("52-route", "53-route")}
        manifest.write_text(bad[case] + sdc)
    with pytest.raises(ValueError, match="timed odb|timing manifest|differs from timing|IR changed"):
        list(grid.current(run))
