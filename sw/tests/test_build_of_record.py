"""The pages that name the complete build name one and the same, and say of the
memory block's outline file what the build's settings say."""
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUILD_RUN = "50136308829"
BUILD_COMMIT = "e8f5b9d"
SOURCE_TREE = "63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb"
DECEMBER_14_RUN = "49392918203"


def read(path):
    return (ROOT / path).read_text()


def test_the_front_pages_name_one_build():
    reference = f"`gds` run {BUILD_RUN}, commit `{BUILD_COMMIT}`"
    for path in ("README.md", "STATUS.md", "docs/start-here.md", "docs/tour.md",
                 "docs/info.md", "docs/verification.md", "docs/architecture.md",
                 "docs/check-it-yourself.md"):
        page = " ".join(read(path).split())
        assert reference in page and "the archived build of `main`" in page.lower() and "E1 rehearsal" in page, path
        assert "exp/codex-design" not in page, path
        if path in ("README.md", "STATUS.md", "docs/start-here.md", "docs/tour.md"):
            assert set(re.findall(r"[Rr]un (\d{11})", page)) == {BUILD_RUN}, path
    guide = read("docs/check-it-yourself.md")
    assert f"/actions/runs/{BUILD_RUN})" in guide
    assert SOURCE_TREE in guide

    architecture = read("docs/architecture.md")
    for path in ("docs/architecture.md", "docs/store-study.md", "docs/verification-log.md"):
        assert "`gds` run " + DECEMBER_14_RUN in read(path), path
    for figure in ("602,818", "2.993470 m", "0.833579", "177.135 ps", "115,239", "58 / 58"):
        assert figure in architecture, figure

    # A shallow checkout has HEAD's trees even without the original build commit.
    if (ROOT / ".git").exists():
        tree = subprocess.check_output(["git", "rev-parse", "HEAD:src"], cwd=ROOT, text=True)
        assert tree.strip() == SOURCE_TREE, "record a complete build of the new src/ tree"


def test_the_build_and_its_checks_read_the_foundrys_outline():
    config = json.loads(read("src/config.json"))
    (macro,) = config["MACROS"].values()
    assert all(f.startswith("pdk_dir::") for f in macro["lef"] + macro["gds"])
    assert "trimmed" not in json.dumps(config)
    steps = config["meta"]["substituting_steps"]
    ours = sorted(v for v in steps.values() if v.startswith("Mimic."))
    assert ours == ["Mimic.CheckPowerGrid"]
    # STATUS.md still describes the recorded build, whose three checks read a copy
    status = " ".join(read("STATUS.md").split())
    assert "with the foundry's outline file of the memory block as it comes" in status
    assert "For those three checks only" in status and "sixteen" in status
    assert "The foundry's outline throughout the build" in status
    assert "## The foundry's outline throughout the build (December 14)" in read("docs/store-study.md")
    # the figures the record gives for this build are those the study gives for both builds
    log = read("docs/verification-log.md")
    row = next(line for line in log.splitlines() if "`gds` run " + DECEMBER_14_RUN + " on b1e8192" in line)
    study = read("docs/store-study.md")
    for figure in ("0.505757", "5.849217", "6.520692", "0.089787", "638,712", "3,083,934", "115,231"):
        assert figure in row and figure in study, figure
