#!/usr/bin/env python3
"""Cut the power grid's part out of a DEF file and print it.

    flow/pdn_extract.py design.def > power.def

A routed DEF of this chip is 6 MB and more; the part that describes the
power grid is a small share of it. Kept: the header (units, die area, rows,
tracks), the via definitions, the placed macros, the VPWR and VGND pins and
the whole SPECIALNETS section. Everything else is dropped. The output is
still a DEF in form, so the checks in verif/layout read it unchanged.
"""
import re
import sys


def extract(lines):
    out = []
    section = None            # the section being read, or None in the header
    keep_entry = False        # inside COMPONENTS and PINS: is this entry kept
    for line in lines:
        s = line.strip()
        if section is None:
            m = re.match(r"(VIAS|COMPONENTS|PINS|SPECIALNETS|NETS|BLOCKAGES|"
                         r"NONDEFAULTRULES|REGIONS|GROUPS|FILLS|PINPROPERTIES)\b", s)
            if m:
                section = m.group(1)
                keep_entry = False
                if section in ("VIAS", "COMPONENTS", "PINS", "SPECIALNETS"):
                    out.append(line)
                continue
            if s.startswith("END DESIGN"):
                out.append(line)
                continue
            out.append(line)
            continue
        if s.startswith("END " + section):
            if section in ("VIAS", "COMPONENTS", "PINS", "SPECIALNETS"):
                out.append(line)
            section = None
            continue
        if section in ("VIAS", "SPECIALNETS"):
            out.append(line)
        elif section == "COMPONENTS":
            if s.startswith("-"):
                keep_entry = "RM_IHPSG13" in s
            if keep_entry:
                out.append(line)
        elif section == "PINS":
            if s.startswith("-"):
                keep_entry = bool(re.match(r"-\s+(VPWR|VGND)\b", s))
            if keep_entry:
                out.append(line)
    return out


if __name__ == "__main__":
    with open(sys.argv[1]) as f:
        sys.stdout.writelines(extract(f))
