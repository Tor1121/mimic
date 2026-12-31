"""The layout picture on the front page (README.md).

GitHub fetches a picture from another site through a proxy that refuses
anything over 5 MB. The viewer's picture of this chip is far larger, and
for a while the front page showed a broken picture. The build now makes a
small copy (web/small_picture.mjs, a step of the `play` job), and the
README shows that one."""
import importlib.util
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
README = (ROOT / "README.md").read_text()
SCRIPT = (ROOT / "web" / "small_picture.mjs").read_text()
WORKFLOW = (ROOT / ".github" / "workflows" / "gds.yaml").read_text()
SITE = "https://tor1121.github.io/mimic/"


def number(name):
    expr = re.search(r"export const %s = ([0-9 *]+);" % name, SCRIPT).group(1)
    n = 1
    for factor in expr.split("*"):
        n *= int(factor)
    return n


def test_the_front_page_shows_only_the_small_copy_from_the_website():
    shown = re.findall(r"!\[[^\]]*\]\((https?://[^)\s]+)\)", README)
    from_site = [u for u in shown if u.startswith(SITE)]
    assert from_site == [SITE + "gds_render_small.png"]
    # and a reader who wants the large one gets it by a click, straight from the website
    assert "](%sgds_render_small.png)](%sgds_render.png)" % (SITE, SITE) in README


def test_the_copy_is_aimed_well_under_the_proxy_s_limit():
    assert number("PROXY_LIMIT") == 5 * 1024 * 1024
    assert number("WANTED") <= number("PROXY_LIMIT") * 3 // 5
    widths = [int(w) for w in re.search(r"WIDTHS = \[([0-9, ]+)\]", SCRIPT).group(1).split(",")]
    assert widths == sorted(widths, reverse=True) and widths[0] <= 1600
    assert "process.exit(1)" in SCRIPT          # no width fits: the step fails, it does not publish a large copy


def test_the_build_makes_the_copy_before_it_publishes_the_page():
    play = WORKFLOW.partition("\n  play:\n")[2]
    made = play.index("node ../web/small_picture.mjs ../site/gds_render.png ../site/gds_render_small.png")
    assert made < play.index("actions/upload-pages-artifact")
    assert made > play.index("tar -xf published/artifact.tar -C site")     # the viewer's picture is there by then


def test_the_opening_picture_is_drawn_from_the_recorded_pins():
    spec = importlib.util.spec_from_file_location("make_hero", ROOT / "docs/img/make_hero.py")
    picture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(picture)
    assert (ROOT / "docs/img/hero.svg").read_text() == picture.draw()
    assert "](docs/img/hero.svg)" in README


def test_the_front_page_stays_short():
    """It leads with what the chip did. The details have docs/in-depth.md."""
    prose = re.sub(r"```.*?```|\]\([^)]*\)|[|#*`!\[\]-]", " ", README, flags=re.S)
    assert len(prose.split()) <= 1200
    order = ["## What it has done", "## What sets it apart", "## Not shown yet"]
    assert sorted(order, key=README.index) == order
