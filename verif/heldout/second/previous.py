"""Import earlier benches without leaking their local module names."""
from importlib import import_module
import sys
from unittest.mock import patch


def bench_module(directory, name):
    package = f"verif.heldout.{directory}.{name}"
    driver = import_module(f"{package}.driver")
    with patch.dict(sys.modules, driver=driver), patch.object(sys, "path", sys.path.copy()):
        return import_module(f"{package}.test_{name}")
