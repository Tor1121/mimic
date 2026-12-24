# SPDX-License-Identifier: Apache-2.0
"""Require each of the ten technology-specific checks to finish cleanly."""
import json
import sys
import xml.etree.ElementTree as ET

REQUIRED = (
    "KLayout pin label overlapping drawing", "KLayout SG13CMOS5L DRC",
    "KLayout zero area", "KLayout Checks", "Pin check", "Boundary check",
    "Layer check", "Cell name check", "Analog pin check", "Verilog syntax check",
)


def check(path):
    tests = ET.parse(path).findall(".//testcase")
    names = [t.get("name", "") for t in tests]
    for case in tests:
        if any(case.find(tag) is not None for tag in ("failure", "error", "skipped")):
            raise ValueError(f"Unsuccessful precheck {case.get('name')}")
    if sorted(names) != sorted(REQUIRED):
        raise ValueError(f"Unexpected precheck list {names}")
    return names


if __name__ == "__main__":
    print(json.dumps(check(sys.argv[1]), indent=2))
