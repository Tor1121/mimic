"""The competition leaves the clock to the design and its protocols."""
import re
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
CLOCK_PAGES = ("README.md", "STATUS.md", "docs/tour.md", "docs/start-here.md",
               "docs/architecture.md")


def prose(text):
    """Keep link text and join lines, including inside Markdown quotations."""
    text = re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"^\s*>\s*", "", text, flags=re.M)
    return " ".join(re.sub(r"[*_`]", "", text).split())


# A protocol can need a specific clock. Look for rules attributed to the
# competition and for the old standalone claims, including the period form.
RULE = re.compile(
    r"\b(?:competition|contest|rules|FAQ)\b[^.|;]{0,35}?"
    r"\b(?:requir\w*|mandat\w*|specifies|sets a|calls for|minimum|demands)\b"
    r"[^.|;]{0,45}?(?:\bclock|\bfrequency|\d\s*(?:MHz|ns))\b"
    r"|\b(?:required (?:clock|frequency|period)|(?:clock )?requirement)\b"
    r"[^.|;]{0,25}?\d+(?:\.\d+)?\s*(?:MHz|ns)\b"
    r"|(?<![\d.])(?:25\s*MHz|40\s*ns)\s+(?:clock )?(?:is |was )?(?:the )?(?:required|mandatory|minimum|requirement)\b"
    r"|\bsigned off for 25\s*MHz\b", re.I)


def test_no_competition_clock_requirement():
    for page in [*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md"),
                 *(ROOT / "web").glob("*.md"), ROOT / "web/index.html",
                 *(ROOT / "flow").rglob("*.md"), *(ROOT / "verif").rglob("*.md"),
                 ROOT / "test/README.md", ROOT / "sw/tests/isa_claims.md"]:
        if "node_modules" in page.parts:
            continue
        match = RULE.search(prose(page.read_text()))
        assert not match, f"{page.relative_to(ROOT)}: {match.group()}"


@pytest.mark.parametrize("page", CLOCK_PAGES)
def test_clock_choice_explained(page):
    text = prose((ROOT / page).read_text())
    assert "The competition sets no clock target." in text
    assert re.search(r"48 MHz.{0,80}full-speed USB.{0,80}12 Mbit/s", text)


@pytest.mark.parametrize("claim", [
    "The competition requires 25 MHz.",
    "The rules mandate a 50MHz clock.",
    "> **25 MHz** is\n>   required.",
    "The requirement is 40 ns.",
    "The chip was signed off for 25 MHz.",
])
def test_recognizes_clock_claims(claim):
    assert RULE.search(prose(claim))
