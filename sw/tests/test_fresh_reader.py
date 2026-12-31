"""Check shared examples and measurements against their executable sources."""
import json
import re
from pathlib import Path

from mimic.asm import assemble
from mimic.drivers.usb_device import _low_speed_programs
from mimic.store import StoreBus

ROOT = Path(__file__).resolve().parents[2]


def read(path):
    return (ROOT / path).read_text()


def test_register_table_is_the_front_page_uart_transaction_log(monkeypatch, tmp_path):
    example = read("docs/in-depth.md").split("## Try it", 1)[1].split("```python\n", 1)[1].split("```", 1)[0]
    writes = []
    write = StoreBus.write

    def record(bus, addr, data):
        writes.append((addr, data))
        return write(bus, addr, data)

    monkeypatch.setattr(StoreBus, "write", record)
    monkeypatch.chdir(ROOT / "sw")
    exec(example.replace('"uart.vcd"', repr(str(tmp_path / "uart.vcd"))), {})

    table = read("docs/registers.md").split("## A worked example", 1)[1].split("\n## ", 1)[0]
    expected = []
    for row in table.splitlines():
        if row.startswith("| ") and "0x" in row:
            _, _, address, _, values, _, _ = row.split("|")
            for value in values.replace("then ", "").split(","):
                expected.append((int(address, 0), int(value, 0)))
    assert expected and writes == expected


def test_usb_source_and_loaded_sizes_are_distinct():
    source = assemble(read("sw/examples/usb_device.pio"))
    loaded = _low_speed_programs(source)
    before = sum(len(p.instructions) for p in source.values())
    after = sum(len(p.instructions) for p in loaded.values())
    for name in ("architecture", "demo", "protocols", "start-here", "tour"):
        text = " ".join(read(f"docs/{name}.md").split())
        assert re.search(rf"\b{before} (?:instructions )?in the source\b", text), name
        assert re.search(rf"\b(?:{after} loaded|loading {after})\b", text), name


def test_random_run_sizes_follow_the_workflow_and_local_defaults():
    workflow = read(".github/workflows/verify.yaml")
    ci = re.findall(r"make .*lockstep.*SEEDS=(\d+) CYCLES=(\d+)", workflow)
    assert len(ci) == 2 and ci[0] == ci[1]
    defaults = dict(re.findall(r"export (SEEDS|CYCLES) \?= (\d+)", read("verif/lockstep/Makefile")))
    for name in ("check-it-yourself", "verification", "start-here"):
        text = " ".join(read(f"docs/{name}.md").split())
        for seeds, cycles in (ci[0], (defaults["SEEDS"], defaults["CYCLES"])):
            assert f"{seeds} seeds of {int(cycles):,} cycles" in text, name


def test_layout_marker_scope_matches_the_build_and_waiver():
    config = json.loads(read("src/config.json"))
    # Magic's check runs in a job of its own, on every build, and may not be skipped.
    assert config["RUN_MAGIC_DRC"] is False and config["ERROR_ON_MAGIC_DRC"] is False
    job = read(".github/workflows/gds.yaml").partition("\n  magic:\n")[2].partition("\n  equiv:\n")[0]
    assert "needs: gds" in job and "run: verif/layout/magic.sh runs/wokwi" in job
    assert "continue-on-error" not in job and "    if: " not in job.replace("        if: always()", "")
    script = read("verif/layout/magic.sh")
    assert "-c RUN_MAGIC_DRC=1" in script and "--from Magic.DRC --to Checker.MagicDRC" in script
    assert "macro_supply.py drc" in script.splitlines()[-1]
    waiver = read("docs/memory-waiver.md")
    count = re.search(r"All ([\d,]+) boxes", waiver).group(1)
    for name in ("docs/in-depth.md", "docs/tour.md", "docs/start-here.md",
                 "docs/architecture.md", "docs/check-it-yourself.md"):
        page = " ".join(read(name).split())
        assert "automatic stop is disabled globally" in page, name
        assert f"all {count} boxes inside SRAM and none naming Metal4" in page, name
