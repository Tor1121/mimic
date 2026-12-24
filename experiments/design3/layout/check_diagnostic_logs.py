# SPDX-License-Identifier: Apache-2.0
"""Stopped builds can leave a private directory under Project.RepairRouting."""
import io
import os
from pathlib import Path
import subprocess
import tarfile

from routing import save_markers

HERE = Path(__file__).parent


def test_collect_log_paths(tmp_path):
    root = tmp_path/"runs/wokwi"
    private = "47-project-repairrouting/tmp00xyz/runs/wokwi/01-openroad-detailedrouting"
    paths = [f"{private}/openroad-detailedrouting.log", "37-openroad-cts/openroad-cts.log",
             "70-extract/feedback.txt", "23-mimic-checkpowergrid/VPWR-grid-errors.rpt",
             "20/reports/lvs.netgen.rpt", "20/reports/lvs.netgen.json", "20/irdrop.rpt",
             "20/reproducible/repeat.sh", "20/reproducible/repeat.tcl", "log/error.log"]
    for name in paths + ["20/read.sh", "20/lvs.netgen.rpt", "20/reports/other.rpt",
                         "20/flow.odb", "20/flow.log.old", private+"/design.drc-5.rpt"]:
        p = root/name
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_bytes(name.encode())
    outside = tmp_path/"outside"
    outside.mkdir()
    (outside/"extra.log").write_bytes(b"outside")
    (root/"link").symlink_to(outside)
    (root/"other.log").symlink_to(outside/"extra.log")
    os.mkfifo(root/"fifo.log")
    (root/private).chmod(0o700)
    stream = io.BytesIO()
    assert save_markers.logs(root, stream) == len(paths)
    stream.seek(0)
    with tarfile.open(fileobj=stream, mode="r:") as t:
        assert sorted(paths) == sorted(t.getnames())
        for name in paths:
            assert t.getmember(name).isreg()
            assert t.extractfile(name).read() == name.encode()
            assert (root/name).read_bytes() == name.encode()
    assert (root/private).stat().st_mode & 0o777 == 0o700


def test_recover_before_image_exists(tmp_path):
    (tmp_path/"chip").mkdir()
    (tmp_path/"evidence").mkdir()
    (tmp_path/"chip/flow.log").write_bytes(b"stopped")
    (tmp_path/"evidence/collect.err").write_bytes(b"error")
    subprocess.run(["bash", HERE/"routing/diagnostics.sh", tmp_path], check=True)
    assert (tmp_path/"diagnostics/chip/flow.log").read_bytes() == b"stopped"
    assert (tmp_path/"diagnostics/evidence/collect.err").read_bytes() == b"error"
    assert not (tmp_path/"diagnostics/periodic-markers.tar.gz").exists()
