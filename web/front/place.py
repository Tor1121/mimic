#!/usr/bin/env python3
"""Put the front page at the root of the website: python3 web/front/place.py SITE

SITE already holds what the viewer publishes: the layout as tinytapeout.oas and
its picture. The page that opens the layout in 3D moves from the root to layout/.
"""
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
FILES = ("index.html", "data.json", "protocols.json", "figtree.woff2", "figtree-OFL.txt")
LAYOUT = "https://tor1121.github.io/mimic/tinytapeout.oas"
VIEWER = f"https://gds-viewer.tinytapeout.com/?pdk=ihp-sg13cmos5l&model={LAYOUT}"


def place(site):
    if not (site / "tinytapeout.oas").is_file():
        raise SystemExit(f"{site} has no layout")
    for name in FILES:
        shutil.copy(HERE / name, site / name)
    (site / "layout").mkdir(exist_ok=True)
    (site / "layout" / "index.html").write_text(
        '<!DOCTYPE html>\n<html lang="en"><meta charset="utf-8"><title>The chip in 3D</title>\n'
        f'<meta http-equiv="refresh" content="0; url={VIEWER.replace("&", "&amp;")}">\n'
        f'<p><a href="{VIEWER.replace("&", "&amp;")}">Open the layout in 3D</a></p></html>\n')


if __name__ == "__main__":
    place(Path(sys.argv[1]))
