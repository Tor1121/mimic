# SPDX-License-Identifier: Apache-2.0
"""The files that go to the board are the ones that were tested."""
from pathlib import Path
import re
import subprocess
import sys

from conftest import CHIP, HERE

HOME = HERE.parent
DE10 = HOME.parent


def test_the_verilog_is_version_e1s():
    ours = {p.name for p in (HOME / "rtl").iterdir()}
    theirs = {p.name for p in (CHIP / "src").iterdir() if p.name.startswith(("mimic_", "tt_um_")) and p.suffix in (".v", ".vh")}
    assert ours == theirs
    for name in ours:
        assert (HOME / "rtl" / name).read_bytes() == (CHIP / "src" / name).read_bytes(), name


def test_the_picos_library_is_version_e1s():
    copies = [p for p in (HOME / "pico/mimic").rglob("*.py")]
    assert len(copies) == 10
    for p in copies:
        assert p.read_bytes() == (CHIP / "sw" / p.relative_to(HOME / "pico")).read_bytes(), p.name
    assert (HOME / "pico/pico_fpga.py").read_bytes() == (CHIP / "sw/board/pico_fpga.py").read_bytes()


def test_the_image_is_what_the_sources_assemble_to():
    subprocess.run([sys.executable, "-B", HOME / "make_image.py", CHIP, "--check"], check=True)


def test_the_project_has_every_file_and_the_boards_pins():
    qsf = (HOME / "two_networks.qsf").read_text()
    for p in (HOME / "rtl").glob("*.v"):
        assert "VERILOG_FILE rtl/%s\n" % p.name in qsf
    pins = [line for line in (DE10 / "de10_mimic.qsf").read_text().splitlines()
            if line.startswith(("set_location", "set_instance"))]
    assert pins == [line for line in qsf.splitlines() if line.startswith(("set_location", "set_instance"))]


def test_the_wiring_table_names_each_pin_once_and_as_the_verilog_does():
    rows = re.findall(r"^\| (\d+) \| `GPIO\[(\d+)\]` \|", (HOME / "README.md").read_text(), re.M)
    assert len(rows) == 9 and len(set(rows)) == 9
    for header, gpio in ((int(a), int(b)) for a, b in rows):
        # Pins 11, 12, 29 and 30 of the header are power and ground.
        assert header == gpio + 1 + 2 * (gpio >= 10) + 2 * (gpio >= 26)
