"""The front page's picture and figures of the blind trials against the
result tables they come from. Rounds 4 and 4B were registered with scores
of their own, so the page may not add them to the first three."""
from collections import Counter
import importlib.util
from pathlib import Path
import json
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
    rounds = (("Round 4, infrared remotes only", ("Round 4",)), ("Round 4B, other wires", ("Round 4B",)),
              ("First three rounds", ("Round 1", "Round 2", "Round 3")))
    for words, titles in rounds:
        this = counts(*titles)
        misses = {name: v for title, page in picture.ROUNDS if title in titles
                  for name, v in picture.verdicts(page) if v != "Speaks it"}
        later = len(misses.keys() & picture.LATER.keys())
        assert (f"| {words} | {this['Speaks it'] + later} of {this.total()} | "
                f"{this['Speaks it']} of {this.total()}") in README
        if words.startswith("Round 4"):          # "every miss was our mistake", and each works now
            assert misses.keys() <= picture.OURS.keys() & picture.LATER.keys()
    first = counts("Round 1", "Round 2", "Round 3")
    assert f"and {first['Speaks part of it']} in part" in README
    assert first["Not done"] == 2 and "One was void and one unfinished" in README
    everything = first + counts("Round 4", "Round 4B")
    for full in (everything["Speaks it"], everything["Speaks it"] + len(picture.LATER)):
        assert not re.search(rf"\b{full} of {everything.total()}\b", README + picture.draw())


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
    assert "Only the blind try counts as a score." in README and "On a later try the writer knew the first result" in README


def test_round_five_is_counted_from_its_results():
    results = [json.loads(line) for line in (ROOT / "verif/heldout/results5.jsonl").read_text().splitlines()]
    page = (ROOT / "docs/held-out-5.md").read_text()
    assert len(results) == len({r["name"] for r in results}) == 31
    for words, way in (("Send", "send"), ("Receive", "receive")):
        full = sum(all(c["program"].get("strict") is True and c["control"].get("strict") is False for c in r[way])
                   for r in results)
        assert f"| **{words}** | **{full} of 31** |" in page
        assert re.search(rf"\| {words}[a-z ]* \| {full} of 31 \|", README)
    for r in results:
        row = next(line for line in page.splitlines() if line.startswith(f"| `{r['name']}` |"))
        assert [cell.strip() == "**Speaks it**" for cell in row.split("|")[2:4]] == [r["send_strict"], r["receive_strict"]]
    assert all(c["program"].get("without") is True for r in results for c in r["send"])
