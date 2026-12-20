"""Offline checks for claims audited in flow/reports/rules-check-2026-12-20.md."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PAGE = "https://blog.janestreet.com/protocol-emulator-asic-competition/"


def prose(path):
    text = (ROOT / path).read_text()
    text = re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"^\s*>\s*", "", text, flags=re.M)
    return " ".join(re.sub(r"[*`]", "", text).split())


def test_entry_table_distinguishes_summary_advice_and_local_limits():
    table = (ROOT / "README.md").read_text().split("## What the competition asks")[1].split("<details>")[0]
    assert PAGE in table and "summarizes" in table and "own wording" not in table
    topics = re.findall(r"^\| ([^|]+) \|", table, re.M)
    assert any("Gate-level simulation" in t and "strongly recommended" in t for t in topics)
    assert any("both roles" in t and "optional" in t for t in topics)
    assert "Our limitations" in topics


def test_stretch_goals_keep_the_speeds_and_separate_can():
    text = prose("docs/architecture.md")
    assert "low-speed USB and 10 Mbit Ethernet as stretch goals" in text
    assert "CAN as another protocol to consider" in text


def test_sram_guidance_keeps_the_scope_of_both_exceptions():
    study = prose("docs/store-study.md")
    assert "don’t edit only the LEF to get past precheck" in study
    assert "custom pdn_cfg.tcl still needs that step" in study
    assert "temporary outline is our workaround" in study
    waiver = prose("docs/memory-waiver.md")
    assert "non-fatal as long as the markers are all inside the macro" in waiver
    assert "KLayout DRC" in waiver


def test_board_guide_covers_power_loss_and_clock_accuracy():
    guide = prose("docs/first-day.md")
    assert "After deselection, reload the program" in guide
    assert re.search(r"±100 ppm for 10BASE-T.{0,110}dedicated oscillator", guide)


# Match the old attributions even across Markdown line breaks. The audit
# itself lists the rejected claims as historical evidence.
UNSUPPORTED = re.compile(
    r"competition.s own wording|stretch goals? \(USB, CAN|"
    r"Tiny Tapeout (?:says an input may arrive|suggests SPI select|answered that the example)|"
    r"Tiny Tapeout.s Discord|What Tiny Tapeout say|"
    r"FAQ warns against changing a LEF to pass a check", re.I)


def test_no_return_of_unsupported_attributions():
    for path in [*ROOT.rglob("*.md"), ROOT / "web/index.html"]:
        if "node_modules" in path.parts or path.name == "rules-check-2026-12-20.md":
            continue
        match = UNSUPPORTED.search(prose(path))
        assert not match, f"{path.relative_to(ROOT)}: {match.group()}"


@pytest.mark.parametrize("old", [
    "the competition’s own wording",
    "Tiny Tapeout says an input may arrive 20% late",
    "the competition's own stretch goals (USB, CAN and Ethernet transmitters)",
    "the FAQ warns against changing a LEF to pass a check",
])
def test_recognizes_previous_claims(old):
    assert UNSUPPORTED.search(old)
