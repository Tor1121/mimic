"""The one list of protocols and devices: counted from the tables, each once."""
import importlib.util
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("front_protocols", ROOT / "web/front/protocols.py")
listed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(listed)
ITEMS = listed.everything()


def test_the_page_and_the_website_hold_the_counted_list():
    assert (ROOT / "docs/everything.md").read_text() == listed.page(ITEMS)
    assert (ROOT / "web/front/protocols.json").read_text() == listed.data(ITEMS)


def test_nothing_is_counted_twice_and_nothing_is_missing():
    names = [i["name"].lower() for i in ITEMS]
    assert len(names) == len(set(names))
    assert set(listed.WIRES) == listed.wire_families() and set(listed.PARTS) == listed.device_protocols()
    assert set(listed.BOARD) | set(listed.SIGROK) <= set(listed.WIRES)
    assert set(listed.EARLIER) | set(listed.SAME) == set(listed.earlier_rounds())
    assert set(listed.SAME.values()) <= set(listed.WIRES)
    assert set(listed.FIFTH) == set(listed.fifth_round())
    assert len(listed.SIGROK) == int(re.search(r"Sigrok reads \*\*(\d+)\*\*", (ROOT / "docs/protocols.md").read_text()).group(1))


def test_only_what_works_in_full_is_on_the_list():
    blind = listed.picture()
    for _, page in blind.ROUNDS:
        for name, verdict in blind.verdicts(page):
            assert (name in listed.earlier_rounds()) == (verdict == "Speaks it" or name in blind.LATER)


def test_every_proof_is_there():
    for item in ITEMS:
        assert (ROOT / item["link"].partition("#")[0]).exists(), item


def test_the_front_pages_give_these_numbers():
    count = {g: sum(i["group"] == g for i in ITEMS) for g, *_ in listed.GROUPS}
    readme = (ROOT / "README.md").read_text()
    assert f"**{len(ITEMS)} protocols and devices**" in readme
    assert (f"{count['wire']} wire protocols, {count['part']} chips and devices that use them, "
            f"{count['earlier'] + count['fifth']} from the blind rounds and {count['invented']} that were invented") in readme
    chosen = (ROOT / "docs/protocols.md").read_text()
    assert f"speaks {len(ITEMS)} protocols and devices" in chosen and f"the {count['wire'] + count['part']} that we chose" in chosen
    assert f"**{len(ITEMS)} protocols and devices work" in (ROOT / "docs/tour.md").read_text()
    site = (ROOT / "web/front/index.html").read_text()
    assert f"{len(ITEMS)} protocols and devices" in site
    assert len(json.loads((ROOT / "web/front/protocols.json").read_text())["items"]) == len(ITEMS)
