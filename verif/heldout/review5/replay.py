"""Run the unedited judge in-process so pytest's recorder sees every Sim."""
import contextlib
import os
from pathlib import Path
import runpy
import sys

import pytest

work = Path(os.environ["ROUND_WORK"])
phase = os.environ["ROUND_PHASE"]
held = Path(__file__).resolve().parent.parent
judge = held / ("judge5.py" if phase == "first" else "second5/judge5_second.py")


@pytest.mark.parametrize("name", os.environ["ROUND_NAMES"].split())
def test_judge(name, monkeypatch):
    monkeypatch.setattr(sys, "argv", [str(judge), str(work / "judge"), str(work / phase), name])
    with (work / f"{phase}.{name}.json").open("w") as out, contextlib.redirect_stdout(out):
        runpy.run_path(str(judge), run_name="__main__")
