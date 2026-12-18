"""Non-blind second attempts reuse the round's generators and comparisons."""
from pathlib import Path
import runpy
import sys
from types import SimpleNamespace
from unittest.mock import patch

import pytest


@pytest.fixture(scope="module")
def first(request):
    name = request.path.parent.name
    run = Path(__file__).resolve().parents[1] / "runs3" / name
    # Each round test imports its own local module under the bare name driver.
    driver = SimpleNamespace(**runpy.run_path(str(run / "driver.py")))
    with patch.dict(sys.modules, driver=driver), patch.object(sys, "path", sys.path.copy()):
        return SimpleNamespace(**runpy.run_path(str(run / f"test_{name}.py")))
