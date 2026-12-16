"""The pages that name the complete build name one and the same, and say of the
memory block's outline file what the build's settings say."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAIN_RUN = "49392918203"


def read(path):
    return (ROOT / path).read_text()


def test_the_front_pages_name_one_build():
    # The build ID is assigned after the push. The branch column is the
    # reference for the pages. The December 14 memory study stays historical.
    architecture = read("docs/architecture.md")
    run, = re.findall(r"`exp/codex-design` \(December \d+, `gds` run (\d{11})\)", architecture)
    assert int(run) >= 49768333984
    for path, lead in (("README.md", "Run "), ("STATUS.md", "`gds` run "),
                       ("docs/start-here.md", "`gds` run "), ("docs/tour.md", "| Complete build | run ")):
        page = read(path)
        if path == "docs/start-here.md":
            assert lead + run + "):" in page
        else:
            assert re.search(re.escape(lead + run) + r" \(December \d+, of `exp/codex-design`", page), path
        if path != "STATUS.md":
            assert set(re.findall(r"[Rr]un (\d{11})", page)) == {run}, path
    for path in ("docs/info.md", "docs/verification.md"):
        assert "run " + run in read(path), path
    assert "/actions/runs/" + run + ")" in read("docs/check-it-yourself.md")
    for path in ("docs/architecture.md", "docs/store-study.md", "docs/verification-log.md"):
        assert "`gds` run " + MAIN_RUN in read(path), path
    for figure in ("602,818", "2.993470 m", "0.833579", "177.135 ps", "115,239", "58 / 58"):
        assert figure in architecture, figure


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
    row = next(line for line in log.splitlines() if "`gds` run " + MAIN_RUN + " on b1e8192" in line)
    study = read("docs/store-study.md")
    for figure in ("0.505757", "5.849217", "6.520692", "0.089787", "638,712", "3,083,934", "115,231"):
        assert figure in row and figure in study, figure
