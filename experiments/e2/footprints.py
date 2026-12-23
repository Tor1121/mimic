# SPDX-License-Identifier: Apache-2.0
"""Check placement against the actual standard-cell and SRAM LEF rectangles."""
from collections import defaultdict
from decimal import Decimal
from hashlib import sha256
import re

from latches import census


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def sizes(text):
    starts = list(re.finditer(r"^MACRO (\S+)\s*$", text, re.M))
    result = {}
    for i, item in enumerate(starts):
        stop = starts[i+1].start() if i+1 < len(starts) else len(text)
        part = text[item.end():stop]
        master = item.group(1)
        need(master not in result and re.search(r"^END " + re.escape(master) + r"\s*$", part, re.M), master)
        need(re.findall(r"^\s*ORIGIN\s+(.*) ;", part, re.M) == ["0 0"], "Nonzero origin")
        (w, h), = re.findall(r"^\s*SIZE ([\d.]+) BY ([\d.]+) ;", part, re.M)
        kind, = re.findall(r"^\s*CLASS ([A-Z ]+) ;", part, re.M)
        w, h = Decimal(w)*1000, Decimal(h)*1000
        need(0 < int(w) == w and 0 < int(h) == h, "Nonintegral size")
        result[master] = int(w), int(h), kind
    need(result, "No macros in LEF")
    return result


def parse(text, lib):
    unit, = re.findall(r"^UNITS DISTANCE MICRONS (\d+) ;", text, re.M)
    need(unit == "1000", "Unsupported DEF unit")
    (w, h), = re.findall(r"^DIEAREA \( 0 0 \) \( (\d+) (\d+) \) ;", text, re.M)
    rows = {}
    for x, y, flip, count, pitch in re.findall(
            r"^ROW \S+ CoreSite (\d+) (\d+) (N|FS) DO (\d+) BY 1 STEP (\d+) 0 ;", text, re.M):
        x, y, count, pitch = map(int, (x, y, count, pitch))
        need(y not in rows and count and pitch == 480, "Unexpected or duplicate row")
        rows[y] = x, x+count*pitch, flip
    need(len(rows) == text.count("\nROW ") and rows, "Missing row")
    by_y = sorted(rows)
    need(all(y+3780 <= z for y, z in zip(by_y, by_y[1:])), "Overlapping rows")
    (count, data), = re.findall(r"^COMPONENTS (\d+) ;\n(.*?)^END COMPONENTS$", text, re.M | re.S)
    cells = {}
    for line in data.split(";"):
        if not line.strip():
            continue
        m = re.fullmatch(r"\s*- (\S+) (\S+) (?:\+ SOURCE \S+ )?\+ (PLACED|FIXED) "
                         r"\( (\d+) (\d+) \) (N|S|FN|FS)\s*", line)
        need(m, "Unexpected DEF component " + line[:100])
        name, master, placement, x, y, orient = m.groups()
        name = name.replace("\\", "")
        need(name not in cells and master in lib, name)
        dx, dy, kind = lib[master]
        x, y = int(x), int(y)
        need(x+dx <= int(w) and y+dy <= int(h), "Outside die " + name)
        if kind == "BLOCK":
            need(placement == "FIXED", "Movable SRAM")
        else:
            need(kind in ("CORE", "CORE SPACER", "CORE ANTENNACELL"), "Unknown cell type")
            need(y in rows and dy == 3780, "Off-row " + name)
            left, right, flip = rows[y]
            need(left <= x and x+dx <= right and (x-left)%480 == dx%480 == 0, "Off-site " + name)
            need(orient in (("N", "FN") if flip == "N" else ("FS", "S")), "Upside down " + name)
        cells[name] = (x, y, dx, dy, master, kind)
    need(len(cells) == int(count), "Component count changed")
    return (int(w), int(h)), rows, cells


def audit(cells):
    rects = defaultdict(list)
    memory, = (r for r in cells.values() if r[-1] == "BLOCK")
    x0, y0, width, height = memory[:4]
    empty = used = spacers = 0
    for name, (x, y, w, h, master, kind) in cells.items():
        if kind == "BLOCK":
            continue
        need(x+w <= x0 or x >= x0+width or y+h <= y0 or y >= y0+height, "In SRAM " + name)
        rects[y].append((x, x+w, name))
        if kind == "CORE SPACER":
            empty += w*h
            spacers += 1
        else:
            used += w*h
    for y, group in rects.items():
        group.sort()
        for (_, prev, a), (curr, _, b) in zip(group, group[1:]):
            need(prev <= curr, f"Overlapping {a} and {b} at row {y}")
    return dict(components=len(cells), spacers=spacers, non_spacer_area_um2=used/1e6,
                spacer_area_um2=empty/1e6, memory_nm=list(memory[:4]), placement_overlaps=0)


def read(design, netlist, tech, memory):
    cell_lef = tech / "libs.ref/sg13cmos5l_stdcell/lef/sg13cmos5l_stdcell.lef"
    macro_lef = tech / memory
    library = sizes(cell_lef.read_text())
    macro = sizes(macro_lef.read_text())
    need(len(macro) == 1 and not library.keys() & macro.keys(), "Unexpected library")
    geometry = parse(design.read_text(), library | macro)
    die, rows, cells = geometry
    measured = audit(cells)
    expected = census(netlist.read_text())
    latches = {k for k, v in cells.items() if v[4] == "sg13cmos5l_dlhrq_1"}
    need(latches == expected, "Different placed latches")
    counts = {k: sum(n.startswith("u_core." + k + ".") for n in latches) for k in ("u_crc", "u_aux_crc")}
    need(set(counts.values()) == {198}, "Wrong profile latch count")
    hashes = {key: sha256(p.read_bytes()).hexdigest() for key, p in
              (("def", design), ("nl", netlist), ("library", cell_lef), ("macro", macro_lef))}
    return dict(**measured, rows=len(rows), die_nm=list(die), profile_latches=counts, sha256=hashes), geometry
