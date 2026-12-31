"""The picture and the figures of docs/blind-trials.md against the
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
README = " ".join((ROOT / "docs/blind-trials.md").read_text().replace("**", "").split())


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
    def load(path):
        return {r["name"]: r for r in map(json.loads, (ROOT / path).read_text().splitlines())}

    split = json.loads((ROOT / "verif/heldout/map5.json").read_text())["split"]

    def full(result, way):  # a rename is allowed, a split field is not
        return (result["name"] not in split or result is second.get(result["name"])) and len(result[way]) == 3 and all(c["program"].get("strict") is True and c["control"].get("strict") is False
                                             for c in result[way])
    first, second = load("verif/heldout/results5.jsonl"), load("verif/heldout/second5/results5_second.jsonl")
    page = (ROOT / "docs/held-out-5.md").read_text()
    assert len(first) == 31 and second.keys() <= first.keys()
    for words, way in (("Send", "send"), ("Receive", "receive")):
        blind = sum(full(r, way) for r in first.values())
        now = sum(full(second.get(name, r), way) for name, r in first.items())
        assert f"| **{words}** | {now} of 31 | **{blind} of 31** |" in page
        assert re.search(rf"\| {words}[a-z ]* \| {now} of 31 \| {blind} of 31 \|", README)
    for name, r in first.items():
        row = next(line for line in page.splitlines() if line.startswith(f"| `{name}` |"))
        assert [cell.strip() == "**Speaks it**" for cell in row.split("|")[2:4]] == [full(r, "send"), full(r, "receive")]
