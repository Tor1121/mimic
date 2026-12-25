"""The front page's picture and figures of the blind trials against the
result tables they come from. Rounds 4 and 4B were registered with scores
of their own, so the page may not add them to the first three."""
from collections import Counter
import importlib.util
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("make_blind", ROOT / "docs/img/make_blind.py")
picture = importlib.util.module_from_spec(spec)
spec.loader.exec_module(picture)
README = " ".join((ROOT / "README.md").read_text().replace("**", "").split())


def counts(*titles):
    return Counter(v for title, page in picture.ROUNDS if title in titles for _, v in picture.verdicts(page))


def test_the_picture_is_what_the_tables_say():
    assert (ROOT / "docs/img/blind.svg").read_text() == picture.draw()


def test_every_protocol_is_in_the_picture_once():
    names = [name for _, page in picture.ROUNDS for name, _ in picture.verdicts(page)]
    assert len(names) == len(set(names)) and set(names) == picture.NAMES.keys()
    assert [len(picture.verdicts(page)) for _, page in picture.ROUNDS] == [8, 8, 23, 4, 4]
    for name in names:
        assert picture.escape(picture.NAMES[name]) + "</text>" in picture.draw()


def test_the_figures_on_the_front_page_are_the_tables_and_stay_apart():
    first = counts("Round 1", "Round 2", "Round 3")
    assert f"First three rounds: {first['Speaks it']} of {first.total()} work in full" in README
    assert f"and {first['Speaks part of it']} in part" in README
    assert first["Not done"] == 2 and "One was void and one unfinished" in README
    for title, words in (("Round 4", "Round 4, infrared remotes only"), ("Round 4B", "Round 4B, other wires")):
        this = counts(title)
        assert f"{words}: {this['Speaks it']} of {this.total()} work" in README
    everything = first + counts("Round 4", "Round 4B")
    assert not re.search(rf"\b{everything['Speaks it']} of {everything.total()}\b", README + picture.draw())


def test_the_marks_only_say_what_the_round_pages_say():
    final = {name: v for _, page in picture.ROUNDS for name, v in picture.verdicts(page)}
    drawn = picture.draw()
    for names, note, legend in picture.NOTES:
        assert legend in drawn
        for name, (page, words) in names.items():
            assert final[name] != "Speaks it", f"{name} is not a miss"
            text = " ".join((ROOT / page).read_text().replace("\n", " ").split())
            assert words in text, f"{page} does not say this about {name}"
        assert drawn.count(note[note.rindex("{1}") + 3:]) == len(names) + 1  # and once in the legend
    assert len(picture.LATER) == len(picture.OURS) == 6
    assert "Six worked on a later try" in README and "Six were our own mistake" in README
    assert "Later tries do not count in the scores above" in README
