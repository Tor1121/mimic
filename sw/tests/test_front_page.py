"""The first page of the website (web/front): its data, its links and how it is published."""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
FRONT = ROOT / "web" / "front"
sys.path[:0] = [str(FRONT), str(ROOT / "web")]
import make  # noqa: E402
import place  # noqa: E402

PAGE = (FRONT / "index.html").read_text()
DATA = json.loads((FRONT / "data.json").read_text())
GDS = (ROOT / ".github/workflows/gds.yaml").read_text()
SITE = (ROOT / ".github/workflows/website.yaml").read_text()


def plain(x):
    return json.loads(json.dumps(x))


def test_the_usb_answers_come_from_the_model():
    good = plain(make.usb())
    assert all(DATA["usb"][k] == v for k, v in good.items()) and good["answer"]
    assert DATA["usb"]["damaged"] == [0] * 80
    for i in (0, 41, 63, 64, 79):              # the request's eight bytes, then its checksum
        assert make.usb(i + 16)["answer"] is None


def test_the_pico_and_the_four_protocols_are_the_recorded_ones():
    assert plain(make.pico()) == DATA["pico"] and all(p["same"] and p["pico"] == p["mimic"] for p in DATA["pico"])
    four = plain(make.four())
    for row, kept in zip(four["rows"], DATA["four"]["rows"], strict=True):
        assert [[n, [r for r in w if r[0] < DATA["four"]["length"]]] for n, w in row["wires"]] == kept["wires"]


def test_every_link_into_the_repository_exists():
    paths = re.findall(r"github\.com/Tor1121/mimic/blob/main/([^\"#]+)", PAGE)
    assert len(paths) > 8 and all((ROOT / p).is_file() for p in paths)


def test_the_figures_are_the_front_page_s():
    pages = "".join((ROOT / p).read_text() for p in ("README.md", "docs/blind-trials.md", "docs/in-depth.md"))
    readme = " ".join(pages.replace("**", "").split())
    for figure in ("14,414", "56", "300 of 300", "372 of 556"):
        assert figure in PAGE and figure in readme
    for name, now, first in (("Round 5, sending", 31, 26), ("Round 5, reading real recordings", 31, 15),
                             ("Round 4, infrared remotes", 4, 1), ("Round 4B, other wires", 4, 3), ("Rounds 1 to 3", 32, 30)):
        ours = re.search(rf'\["{name}", (\d+), (\d+), (\d+)\]', PAGE)
        blind, later, total = map(int, ours.groups())
        assert (blind + later, blind) == (now, first)
        assert f"| {now} of {total} | {first} of {total}" in readme


def test_nothing_is_loaded_from_another_site():
    assert not re.findall(r"(?:src|href)=\"https?://[^\"]+\.(?:js|css|woff2?)", PAGE)
    assert "googleapis" not in PAGE and "url(http" not in PAGE


def test_it_goes_to_the_root_and_the_layout_moves(tmp_path):
    (tmp_path / "tinytapeout.oas").write_bytes(b"x")
    (tmp_path / "index.html").write_text("the viewer's redirect")
    place.place(tmp_path)
    assert (tmp_path / "index.html").read_text() == PAGE
    assert "gds-viewer.tinytapeout.com" in (tmp_path / "layout" / "index.html").read_text()
    for workflow in (GDS.partition("\n  play:\n")[2], SITE):
        assert workflow.index("web/front/place.py site") < workflow.index("actions/upload-pages-artifact")


def test_the_layout_shown_is_the_build_of_record():
    run = re.search(r'default: "(\d+)"', SITE).group(1)
    assert f"`gds` run {run}" in (ROOT / "README.md").read_text()
    assert "if: github.ref == 'refs/heads/main'" in SITE
