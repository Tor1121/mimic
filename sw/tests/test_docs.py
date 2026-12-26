"""The documents against the repository: links that lead somewhere, files
that exist, program sizes that are the assembler's, tests that are there.
A document that says something else than the repository is caught here
instead of by a reader."""
import pathlib
import re
import subprocess
import sys

import pytest

from mimic.asm import KEYWORDS, assemble

ROOT = pathlib.Path(__file__).resolve().parents[2]
DOCS = sorted(p for p in [ROOT / "README.md", ROOT / "STATUS.md", ROOT / "web/README.md", *(ROOT / "docs").glob("*.md"),
                           *(ROOT / "flow").rglob("README.md"), *(ROOT / "verif").rglob("README.md")]
              if "node_modules" not in p.parts)      # (`make oracle` installs other people's packages under verif/oracle)
# Lab notebooks: dated notes, left as they were written. Their links must work, but they name files and
# sizes as they were on the day.
NOTEBOOKS = {"ai-usage-log.md", "verification-log.md", "usb-notes.md", "can-notes.md", "eth-rx-notes.md"}


def anchors(text):
    """The anchors GitHub makes of a document's headings."""
    out = set()
    for line in text.splitlines():
        m = re.match(r"#+\s+(.*)", line)
        if m:
            title = re.sub(r"[`*]", "", m.group(1)).strip().lower()
            title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", title)
            out.add(re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", title)))
    return out


def code_free(text):
    """The text without its code blocks and code spans."""
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    return re.sub(r"`[^`\n]*`", "", text)


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: str(p.relative_to(ROOT)))
def test_links_lead_somewhere(doc):
    text = doc.read_text()
    for target in re.findall(r"\]\(([^)\s]+)\)", code_free(text)):
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        path, _, anchor = target.partition("#")
        dest = (doc.parent / path).resolve() if path else doc
        assert dest.exists(), "%s links to %s, which is not there" % (doc.name, target)
        if anchor and dest.suffix == ".md":
            assert anchor in anchors(dest.read_text()), "%s links to %s: no such heading" % (doc.name, target)


@pytest.mark.parametrize("doc", [d for d in DOCS if d.name not in NOTEBOOKS], ids=lambda p: str(p.relative_to(ROOT)))
def test_files_named_are_there(doc):
    """A path in code quotes that begins with one of the repository's
    directories names a file or a directory that exists."""
    text = doc.read_text()
    for name in re.findall(r"`((?:src|sw|test|verif|flow|docs|tools)/[\w./*-]+)`", text):
        if "*" in name:
            assert list(ROOT.glob(name)), "%s names %s: nothing matches" % (doc.name, name)
        else:
            assert (ROOT / name).exists(), "%s names %s, which is not there" % (doc.name, name)


def sizes():
    """Every program of sw/examples by name, with its number of instructions."""
    out = {}
    for f in sorted((ROOT / "sw" / "examples").glob("*.pio")):
        for name, prog in assemble(f.read_text()).items():
            out.setdefault(name, set()).add(len(prog.instructions))
    return out


@pytest.mark.parametrize("doc", [d for d in DOCS if d.name not in NOTEBOOKS], ids=lambda p: str(p.relative_to(ROOT)))
def test_program_sizes_are_the_assembler_s(doc):
    """`name` (n) after a program of sw/examples: n is its size today."""
    ours = sizes()
    text = doc.read_text()
    for name, n in re.findall(r"`(\w+)` \((\d+)\)", text) + re.findall(r"`(\w+)`, (\d+) \|", text):
        if name in ours and len(ours[name]) == 1:      # (a name used by two files, as `relay` is, may differ)
            assert {int(n)} == ours[name], "%s says %s is %s instructions; it is %s" % (doc.name, name, n, ours[name])


def chip_tests():
    have = re.findall(r"^async def (\w+)\(dut\)", (ROOT / "test" / "test.py").read_text(), re.M)
    return {t for t in have if t not in ("cycles", "start", "record")}


def test_the_table_of_whole_chip_tests_is_complete():
    table = re.findall(r"^\| `(\w+)` \|", (ROOT / "docs" / "verification.md").read_text(), re.M)
    assert set(table) == chip_tests(), set(table) ^ chip_tests()


def test_whole_chip_tests_named_in_the_demo_page_are_there():
    text = (ROOT / "docs" / "demo.md").read_text()
    rows = [line for line in text.splitlines() if line.startswith("| ") and "yes" in line]
    named = {name for line in rows for name in re.findall(r"\(`(\w+)`|, `(\w+)`\)", line) for name in name if name}
    assert named and named <= chip_tests(), named - chip_tests()


@pytest.mark.parametrize("doc", [d for d in DOCS if d.name not in NOTEBOOKS], ids=lambda p: str(p.relative_to(ROOT)))
def test_the_number_of_whole_chip_tests(doc):
    n = len(chip_tests())
    words = {12: "twelve", 13: "thirteen", 14: "fourteen", 15: "fifteen", 16: "sixteen", 17: "seventeen", 18: "eighteen",
             19: "nineteen", 20: "twenty", 21: "twenty-one", 22: "twenty-two", 23: "twenty-three",
             24: "twenty-four", 25: "twenty-five", 26: "twenty-six", 27: "twenty-seven"}
    for found in re.findall(r"(\d+) whole-chip tests", doc.read_text()):
        assert int(found) == n, "%s says %s whole-chip tests; there are %d" % (doc.name, found, n)
    for k, word in words.items():
        if k != n:
            assert not re.search(r"\b%s (scenarios|whole-chip tests|tests that only touch the pins)" % word, doc.read_text(), re.I), \
                "%s says %s; there are %d" % (doc.name, word, n)


@pytest.mark.parametrize("doc", [d for d in DOCS if d.name not in NOTEBOOKS], ids=lambda p: str(p.relative_to(ROOT)))
def test_the_usb_device_s_size(doc):
    """Wherever a document counts the USB device's instructions, it counts
    what the four programs have today."""
    ours = sizes()
    four = [ours[n].copy().pop() for n in ("usb_token", "usb_data", "usb_in", "usb_hs")]
    text = " ".join(doc.read_text().split())
    for found in re.findall(r"[Ff]our programs,? (?:of |\()?(\d+) instructions", text):
        assert int(found) == sum(four), "%s says the USB device is %s instructions; it is %d" % (doc.name, found, sum(four))
    for found in re.findall(r"four programs of (\d+), (\d+), (\d+) and (\d+) instructions", text):
        assert [int(x) for x in found] == four, "%s gives the four sizes as %s; they are %s" % (doc.name, found, four)


@pytest.mark.parametrize("doc", DOCS, ids=lambda p: str(p.relative_to(ROOT)))
def test_tables_and_code_blocks_are_whole(doc):
    """Every row of a table has as many cells as its heading, and every code
    block that opens is closed: a slip in either spoils the page on GitHub
    from there to its end."""
    in_code, width = False, None
    lines = doc.read_text().splitlines()
    for number, line in enumerate(lines, 1):
        if line.lstrip().startswith("```"):
            in_code, width = not in_code, None
        elif not in_code and line.startswith("|"):
            cells = re.sub(r"`[^`]*`", "", line).replace("\\|", "").count("|") - 1
            if width is None:
                # A table starts with a heading and a line of dashes. A row
                # with neither (a blank line slipped into a table cuts it in
                # two) is shown by GitHub as text full of bars.
                below = lines[number] if number < len(lines) else ""
                assert re.fullmatch(r"\|[\s:|-]+\|", below.strip()), \
                    "%s line %d: a table row with no heading above it" % (doc.name, number)
            width = width or cells
            assert cells == width, "%s line %d: %d cells in a table of %d" % (doc.name, number, cells, width)
        elif not in_code:
            width = None
    assert not in_code, "%s ends inside a code block" % doc.name


def test_the_index_of_documents_has_every_page():
    """docs/README.md is what GitHub shows for the folder: a page it leaves
    out is a page nobody finds."""
    index = (ROOT / "docs" / "README.md").read_text()
    pages = {p.name for p in (ROOT / "docs").glob("*.md")} - {"README.md"}
    listed = set(re.findall(r"\]\((\w[\w-]*\.md)\)", index))
    assert listed == pages, listed ^ pages


def test_the_words_that_cannot_be_names_are_the_assembler_s():
    """docs/isa.md lists the words the assembler refuses as names, and says
    how many there are: the list is the assembler's own, word for word."""
    text = (ROOT / "docs" / "isa.md").read_text()
    section = text.split("### Some words cannot be names")[1].split("###")[0]
    count, listed = re.search(r"The (\d+) words:\n\n(.*?)\n\n", section, re.S).groups()
    words = re.findall(r"`(\w+)`", listed)
    assert sorted(words) == sorted(KEYWORDS) and len(words) == len(set(words)) == int(count)


def test_tests_counted_in_a_document_are_that_many():
    """`sw/tests/test_x.py` with a number of tests beside it: the number is
    what pytest collects from that file today."""
    out = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "tests"], cwd=ROOT / "sw",
                         capture_output=True, text=True).stdout
    have = {}
    for line in out.splitlines():
        if "::" in line:
            name = line.split("::")[0].split("/")[-1]
            have[name] = have.get(name, 0) + 1
    assert have, out[-500:]
    seen = 0
    for doc in DOCS:
        if doc.name in NOTEBOOKS - {"can-notes.md", "eth-rx-notes.md"}:
            continue
        text = " ".join(doc.read_text().split())
        for a, b, name, c, d in re.findall(r"(?:(\d+) tests[^|.`]{0,60}\(|(\d+) tests in )?`sw/tests/(test_\w+\.py)`(?:,? (\d+) tests| \((\d+) tests\))?", text):
            for n in filter(None, (a, b, c, d)):
                seen += 1
                assert int(n) == have[name], "%s says %s has %s tests; it has %d" % (doc.name, name, n, have[name])
    assert seen >= 2


def test_the_block_diagram_shows_this_chip():
    """The picture on the front page once stayed as it was while the chip got
    a memory and a second CRC unit."""
    root = pathlib.Path(__file__).resolve().parents[2]
    picture = (root / "docs/img/architecture.svg").read_text()
    core = (root / "src/mimic_core.v").read_text()
    units = len(re.findall(r"^\s*mimic_crc\b", core, re.M))
    assert {1: ">CRC unit<", 2: ">Two CRC units<"}[units] in picture
    words, bits = map(int, re.search(r"RM_IHPSG13_1P_(\d+)x(\d+)_\w+ u_sram",
                                     (root / "src/mimic_store.v").read_text()).groups())
    assert f"Store: {words * bits // 8192} KB of memory" in picture
