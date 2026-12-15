"""The pages that name the complete build name one and the same, and say of the
memory block's outline file what the build's settings say."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = "49392918203"


def read(path):
    return (ROOT / path).read_text()


def test_the_front_pages_name_one_build():
    for path, lead in (("README.md", "Run "), ("STATUS.md", "`gds` run "), ("docs/start-here.md", "`gds` run "),
                       ("docs/tour.md", "| Complete build | run ")):
        assert lead + RUN + " (December 14, of `main`" in read(path) or lead + RUN + "):" in read(path), path
    for path in ("docs/architecture.md", "docs/store-study.md", "docs/verification-log.md"):
        assert "`gds` run " + RUN in read(path), path
    # and no front page still gives an older run as the complete build
    for path in ("README.md", "docs/start-here.md", "docs/tour.md"):
        assert set(re.findall(r"[Rr]un (\d{11})", read(path))) == {RUN}, path


def test_the_build_reads_the_foundrys_outline_and_only_three_checks_a_copy():
    config = json.loads(read("src/config.json"))
    (macro,) = config["MACROS"].values()
    assert all(f.startswith("pdk_dir::") for f in macro["lef"] + macro["gds"])
    assert "trimmed" not in json.dumps(config)
    steps = config["meta"]["substituting_steps"]
    ours = sorted(v for v in steps.values() if v.startswith("Mimic."))
    assert ours == ["Mimic.Magic.SpiceExtraction", "Mimic.OpenROAD.IRDropReport", "Mimic.SRAMCheckPowerGrid"]
    status = " ".join(read("STATUS.md").split())
    assert "with the foundry's outline file of the memory block as it comes" in status
    assert "For those three checks only" in status and "sixteen" in status
    assert "The foundry's outline throughout the build" in status
    assert "## The foundry's outline throughout the build (December 14)" in read("docs/store-study.md")
    # the figures the record gives for this build are those the study gives for both builds
    log = read("docs/verification-log.md")
    row = next(line for line in log.splitlines() if "`gds` run " + RUN + " on b1e8192" in line)
    study = read("docs/store-study.md")
    for figure in ("0.505757", "5.849217", "6.520692", "0.089787", "638,712", "3,083,934", "115,231"):
        assert figure in row and figure in study, figure
