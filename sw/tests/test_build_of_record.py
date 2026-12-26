"""The pages that name the complete build name one and the same, and say of the
memory block's outline file what the build's settings say."""
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUILD_RUN = "51821489180"
BUILD_COMMIT = "ab19b3b"
SOURCE_TREE = "b0841dcb7fb8258fb819c07806b8d01dd1a71741"
DECEMBER_14_RUN = "49392918203"


def read(path):
    return (ROOT / path).read_text()


def test_the_front_pages_name_one_build():
    reference = f"`gds` run {BUILD_RUN}, commit `{BUILD_COMMIT}`"
    for path in ("README.md", "STATUS.md", "docs/start-here.md", "docs/tour.md",
                 "docs/info.md", "docs/verification.md", "docs/architecture.md",
                 "docs/check-it-yourself.md"):
        page = " ".join(read(path).split())
        assert reference in page and "he complete build of this source" in page, path
        assert "exp/codex-design" not in page, path
        if path in ("README.md", "STATUS.md", "docs/start-here.md", "docs/tour.md"):
            assert set(re.findall(r"[Rr]un (\d{11})", page)) == {BUILD_RUN}, path
    guide = read("docs/check-it-yourself.md")
    assert f"/actions/runs/{BUILD_RUN})" in guide
    assert SOURCE_TREE in guide
    # A shallow checkout has HEAD's trees even without the original build commit.
    if (ROOT / ".git").exists():
        tree = subprocess.check_output(["git", "rev-parse", "HEAD:src"], cwd=ROOT, text=True)
        assert tree.strip() == SOURCE_TREE, "record a complete build of the new src/ tree"

    architecture = read("docs/architecture.md")
    for path in ("docs/architecture.md", "docs/store-study.md", "docs/verification-log.md"):
        assert "`gds` run " + DECEMBER_14_RUN in read(path), path
    for figure in ("666,224", "3.212410 m", "0.787452", "208.042 ps", "229,420", "66 / 66"):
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
    assert "For those three checks only" in status and "docs/two-step-check.md" in read("STATUS.md")
    assert "The foundry's outline throughout the build" in status
    assert "## The foundry's outline throughout the build (December 14)" in read("docs/store-study.md")
    # the figures the record gives for this build are those the study gives for both builds
    log = read("docs/verification-log.md")
    row = next(line for line in log.splitlines() if "`gds` run " + DECEMBER_14_RUN + " on b1e8192" in line)
    study = read("docs/store-study.md")
    for figure in ("0.505757", "5.849217", "6.520692", "0.089787", "638,712", "3,083,934", "115,231"):
        assert figure in row and figure in study, figure
