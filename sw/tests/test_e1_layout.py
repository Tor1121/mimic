"""Synthetic report data only. No network or build is needed."""
import hashlib
import importlib.util
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

spec = importlib.util.spec_from_file_location("layout", Path(__file__).resolve().parents[2] / "tools/e1_layout.py")
layout = importlib.util.module_from_spec(spec)
spec.loader.exec_module(layout)


@pytest.mark.parametrize("issue", ["wrong source", "mixed archive", "missing corner", "failed run",
                                   "failed check", "negative slack", "nonfinite", "another submission", "failed pin job", None])
def test_fill(monkeypatch, tmp_path, issue):
    page, archive = tmp_path / "page.md", tmp_path / "reports.zip"
    page.write_text(layout.PLACEHOLDER)
    metrics = dict.fromkeys(layout.ZERO, 0)
    for key in ("design__instance__area__stdcell", "design__instance__area__macros", "design__core__area",
                "design__die__area", "route__wirelength", "magic__drc_error__count", "magic__illegal_overlap__count"):
        metrics[key] = 10
    metrics["design__core__area"] = 25
    metrics["design__die__area"] = 30
    for corner in layout.CORNERS:
        for kind in ("setup", "hold"):
            key = f"timing__{kind}__ws__corner:{corner}"
            metrics[key] = 0.25
    if issue == "missing corner":
        del metrics[key]
    if issue == "failed check":
        metrics["design__lvs_error__count"] = 1
    if issue == "negative slack":
        metrics[key] = -1
    if issue == "nonfinite":
        metrics[key] = float("nan")
    resolved = {"meta": {"librelane_version": "3.1.0.dev4"}, "CLOCK_PERIOD": 20.833333}
    with ZipFile(archive, "w") as z:
        z.writestr("build/runs/wokwi/final/metrics.json", json.dumps(metrics))
        z.writestr("build/runs/wokwi/resolved.json", json.dumps(resolved))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    run = dict(path=".github/workflows/gds.yaml", conclusion="failure" if issue == "failed run" else "success",
               status="completed", id=11, run_attempt=1, head_sha="a"*40, html_url="link", head_repository={"id": 1}, repository={"id": 1})
    artifact = dict(name="GDS_logs", digest="sha256:" + ("bad" if issue == "mixed archive" else digest),
                    workflow_run=run)
    monkeypatch.setattr(layout, "api", {"artifacts/6": artifact, "runs/11": run}.__getitem__)
    monkeypatch.setattr(layout, "tree", lambda ref: "other" if ref != "HEAD" and issue == "wrong source" else layout.SOURCE)
    key = dict(src="wrong" if issue == "another submission" else layout.SOURCE, commit=run["head_sha"],
               run=11, attempt=1)
    rows = {"Routed pins": [issue != "failed pin job", "test receipt"]}
    monkeypatch.setattr(layout, "submission", lambda run: (dict(key=key, rows=rows), resolved))
    if issue:
        with pytest.raises((KeyError, ValueError)):
            layout.fill(6, archive, page)
        assert page.read_text() == layout.PLACEHOLDER
    else:
        layout.fill(6, archive, page)
        assert page.read_text().count("+0.250000") == 6 and digest in page.read_text()
        with pytest.raises(ValueError):
            layout.fill(6, archive, page)
