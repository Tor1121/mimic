#!/usr/bin/env python3
"""Make the page as a folder that any web server can serve.

    python3 web/build.py OUT --pyodide DIR

OUT gets index.html, worker.js, mimic.zip (this repository's Python: the
model, the assembler, the host library, the examples and web/runner.py) and
pyodide/ (the files of the `pyodide` npm package the page needs, copied
from DIR, e.g. node_modules/pyodide). Nothing is fetched from anywhere when
the page runs.
"""
import argparse
import pathlib
import shutil
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
PYODIDE = ("pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json")
PYODIDE_VERSION = "314.0.8"          # what the page was tried with; CI installs exactly this


def archive_files():
    """(path in the archive, file) for everything the page's Python needs."""
    for sub in ("sw/mimic", "sw/examples", "sw/board", "web"):
        for p in sorted((ROOT / sub).rglob("*")):
            if p.is_file() and not {"__pycache__", "front"} & set(p.parts) and p.suffix in (".py", ".pio", ".json"):
                yield p.relative_to(ROOT).as_posix(), p


def build(out, pyodide):
    out = pathlib.Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for name in ("index.html", "worker.js"):
        shutil.copy(ROOT / "web" / name, out / name)
    with zipfile.ZipFile(out / "mimic.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for name, p in archive_files():
            z.write(p, name)
    (out / "pyodide").mkdir(exist_ok=True)
    for name in PYODIDE:
        shutil.copy(pathlib.Path(pyodide) / name, out / "pyodide" / name)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("out")
    ap.add_argument("--pyodide", required=True, help="folder of the pyodide npm package")
    a = ap.parse_args()
    print("page written to", build(a.out, a.pyodide))
