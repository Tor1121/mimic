# SPDX-License-Identifier: Apache-2.0
"""Exercise the temporary route archive with an ephemeral mock directory."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import pytest
import probe_archive


def test_archive(tmp_path):
    chip = tmp_path/"chip"
    run = chip/"runs/wokwi"
    stage = run/"47-project-repairrouting"
    guide = stage/"guides/state_out.json"
    guide.parent.mkdir(parents=True)
    (chip/"src").mkdir()
    config = dict(PL_TARGET_DENSITY_PCT=50, CTS_APPLY_NDR="none", GRT_OVERFLOW_ITERS=50)
    (run/"resolved.json").write_text(json.dumps(config))
    (chip/"src/config_merged.json").write_text("{}")
    guide.write_text("{}")
    with TemporaryDirectory(dir=stage) as td:
        path = Path(td)/"runs/wokwi/01-openroad-detailedrouting"
        path.mkdir(parents=True)
        for f in ("config.json", "state_in.json", "openroad-detailedrouting.log", "chip.odb"):
            (path/f).write_text("{}")
        (path/"state_out.json").write_text(json.dumps(dict(odb=str(path/"chip.odb"),
                                                           sdf={"tt": str(guide)}, metrics={"a": 1})))
        command = [sys.executable, "-B", probe_archive.__file__, "--capture"]
        tar = subprocess.check_output(command, cwd=chip)
        archive = tmp_path/"probe.tar.zst"
        archive.write_bytes(subprocess.check_output(["zstd", "-c"], input=tar))
        (path/"state_in.json").write_text('{"x":true}')
        with pytest.raises(subprocess.CalledProcessError):
            subprocess.check_output(command, cwd=chip)
    record = probe_archive.verify(tmp_path, archive)
    assert record["density"] == 50 and record["stage"] == "provisional"
    assert record["settings"]["CTS_APPLY_NDR"] == "none"
    assert record["odb_sha256"] == probe_archive.digest(guide)
    guide.write_text('{"x":1}')
    with pytest.raises(ValueError, match="Different parent file"):
        probe_archive.verify(tmp_path, archive)
