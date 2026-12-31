"""Shared measurements and examples from the judge's reading route."""
import re
from pathlib import Path

from mimic.asm import assemble

ROOT = Path(__file__).resolve().parents[2]


def read(name):
    return (ROOT / name).read_text()


def test_area_percentages_use_the_two_build_denominators():
    # Final metrics of the routed design, report job 162499549469.
    cells, core, die = 669_470, 1_208_170, 1_225_260
    architecture = read("docs/architecture.md")
    for area in (cells, core, die):
        assert f"{area:,} µm²" in architecture
    pages = ("README.md", "STATUS.md", "docs/architecture.md", "docs/tour.md", "docs/start-here.md")
    # The page about the design before this one keeps that design's figures.
    for paths, area, job in ((pages, cells, "162499549469"), (("docs/codex-experiment.md",), 602_818, "154787012471")):
        pair = f"{area / core:.2%} of the core ({area / die:.2%} of the die)"
        for path in paths:
            page = read(path)
            assert pair in page, path
            assert page.count(pair) == page.count(f"{area / core:.2%}"), path
            assert "/job/" + job in page, path


def test_encoder_sizes_match_the_catalogue_and_verification_guide():
    catalogue = read("docs/protocols.md")
    guide = " ".join(read("docs/verification.md").split())
    row = next(line for line in catalogue.splitlines() if line.startswith("| Quadrature encoders |"))
    ordinary, substep = re.findall(r"`quadrature_encoder(?:_substep)?` \((\d+)\)", row)
    assert f"quadrature_encoder, which occupies {ordinary} words" in guide
    assert f"sub-step quadrature decoder (all {substep} words" in guide


def test_tutorial_build_targets_from_the_software_directory():
    targets = re.findall(r"`make -C \.\. (\w+)`", read("docs/tutorial.md"))
    assert set(targets) == {"chip", "gl"}
    makefile = (ROOT / "sw" / ".." / "Makefile").read_text()
    for target in targets:
        assert re.search(rf"^{target}:", makefile, re.M)
        assert re.search(rf"^make {target}\s", read("docs/in-depth.md"), re.M)


def test_recorder_example_produces_a_waveform(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    block = read("docs/logic-analyser.md").split("```python\n", 1)[1].split("```", 1)[0]
    exec(block, {})
    assert "$enddefinitions" in (tmp_path / "capture.vcd").read_text()


def test_lighting_tutorial_sets_up_the_program_from_sw(monkeypatch):
    monkeypatch.chdir(ROOT / "sw")
    blocks = re.findall(r"```python\n(.*?)\n```", read("docs/tutorial.md"), re.S)
    scope = {}
    exec("\n".join(blocks[:2]), scope)
    program = assemble(read("sw/examples/dmx_tx.pio"))["dmx_tx"]
    assert scope["prog"].instructions == program.instructions
    assert scope["sim"].model.sm_enable == 1


def test_blind_round_summaries_distinguish_fresh_sessions_from_archive_access():
    # The briefs document permissions. They cannot establish what a session read.
    first = read("verif/heldout/BRIEF.md")
    second = read("verif/heldout/BRIEF2.md")
    for brief in (first, second):
        assert "Do not read the decoder's source" in brief
    assert "verif/heldout/runs/" in second
    excluded = [line.split("\t")[0] for line in read("verif/heldout/touched3.tsv").splitlines()
                if line and not line.startswith("#")]
    judged = [line.split("\t")[0] for line in read("verif/heldout/judge3/results.tsv").splitlines()[1:]]
    assert excluded == ["mdio"] and excluded[0] not in judged
    for path in ("docs/in-depth.md", "docs/tour.md", "docs/held-out-3.md"):
        page = " ".join(read(path).split())
        # The results page is a record and keeps its first wording.
        writer = "built the chip" if "held-out" in path else "wrote the chip's code"
        assert f"same AI model that {writer}" in page and "fresh sessions" in page, path
        assert "Round two could read round one's archived runs" in page, path
        assert f"Of the {len(judged) + len(excluded)} left, MDIO" in page, path
        assert f"{len(judged)} eligible" in page, path


def test_replay_scope_precedes_the_historical_labels():
    guide = " ".join(read("docs/verification.md").split())
    first = " ".join(read("docs/held-out.md").split())
    assert "`ir_irmp` 34 passed and 5 skipped" in first
    scope, label, _ = guide.partition("The 16 runs of the two held-out rounds, every test")
    assert label and "Five long cases were skipped" in scope
    assert "excluded five models" in scope and "lacked the official examples" in scope


def test_random_run_summary_counts_stopped_cases_separately():
    log = read("docs/verification-log.md").split("### Random programs\n", 1)[1].split("```", 2)[1]
    cases, compared, mismatches = map(int, re.search(
        r"cases: (\d+) +instructions compared: (\d+) +mismatching cases: (\d+)", log
    ).groups())
    ends = {reason: int(count) for count, reason in re.findall(r"^ +(\d+)  (\S+)$", log, re.M)}
    known = sum(n for reason, n in ends.items() if reason.startswith("known:"))
    stalled = ends["starved"] + ends["deadlock"]
    assert cases == ends["limit"] + known + stalled and mismatches == 0
    guide = read("docs/verification.md")
    for n in (cases, compared, ends["limit"], known, stalled):
        assert f"{n:,}" in guide
    for path in ("docs/in-depth.md", "docs/tour.md"):
        page = read(path)
        assert f"{cases:,} random programs" in page
        assert f"{known / cases:.0%}" in page and "#instruction-comparisons-on-december-20" in page
