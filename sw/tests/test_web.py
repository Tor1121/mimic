"""The page that runs the model in a browser (web/): its one Python file
under ordinary Python, and the claims the page makes about itself."""
import json
import pathlib
import re
import subprocess
import sys
import zipfile

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "web"))
import build     # noqa: E402
import runner    # noqa: E402

PRESETS = runner.presets()
WANT = {"uart": "machine 1 received 'H'\nmachine 1 received 'i'\n",
        "square": "try:",
        "challenge-1": "NOT YET: it should be high for [3]",
        "challenge-2": "NOT YET:",
        "challenge-3": "NOT YET: nothing was pushed",
        "demo-uart": "read b'Hi'",
        "demo-usb": "the computer read the name 'Mimic'",
        "demo-can": "found nothing wrong with it",
        "demo-ethernet": "icmp_seq=2",
        "demo-bridge": "register accesses by the host while this ran: 0",
        "demo-clone": "the controller read from the chip:   de ad be ef | 01 02 03"}


def test_every_example_is_expected_here():
    assert [p["id"] for p in PRESETS] == list(WANT)


@pytest.mark.parametrize("preset", PRESETS, ids=lambda p: p["id"])
def test_an_example_runs_and_says_what_it_should(preset):
    r = runner.demo(preset["demo"]) if "demo" in preset else runner.run(preset["source"], preset["script"])
    assert r["ok"] and "error" not in r and "note" not in r
    assert WANT[preset["id"]] in r["out"]
    assert r["rows"] and r["samples"] > 0
    for row in r["rows"]:
        at = [k for k, _ in row["wave"]]
        assert at[0] == 0 and at == sorted(set(at)) and at[-1] < r["samples"]
        assert all(v in (0, 1, None) for _, v in row["wave"])
        assert all(a[1] != b[1] for a, b in zip(row["wave"], row["wave"][1:]))
    for a, b, text, kind in r["spans"]:
        assert 0 <= a < b <= r["samples"] and kind in ("us", "them", "note", "stuff", "gap")        # the five kinds docs/img/make_waves.py draws
    json.dumps(r)
    assert "$enddefinitions" in runner.vcd()


def test_the_uart_example_draws_what_it_sends():
    """The row of the TX pad is the two letters, low bit first, 24 clocks a bit."""
    p = next(p for p in PRESETS if p["id"] == "uart")
    r = runner.run(p["source"], p["script"])
    tx = next(row for row in r["rows"] if row["name"] == "TX")
    line = []
    for (k, v), (nxt, _) in zip(tx["wave"], tx["wave"][1:] + [[r["samples"], None]]):
        line += [v] * (nxt - k)
    starts = [k for k in range(1, len(line)) if line[k - 1] == 1 and line[k] == 0]
    first = starts[0]
    got = [sum(line[s + 12 + 24 * (b + 1)] << b for b in range(8)) for s in (first, first + 240)]
    assert bytes(got) == b"Hi"
    assert [row["name"] for row in r["rows"]] == ["TX", "RX"]          # in the order the script named them


def test_mistakes_are_reported_with_their_line():
    r = runner.run(".program a\n    bogus x\n", "")
    assert not r["ok"] and r["error"]["where"] == "program" and r["error"]["line"] == 2
    r = runner.run(".program a\n    nop\n", "x = 1\n\ny = 1 / 0\n")
    assert not r["ok"] and r["error"] == {"where": "script", "line": 3, "message": "ZeroDivisionError: division by zero"}
    r = runner.run(".program a\n    nop\n", "x = (\n")
    assert r["error"]["where"] == "script" and r["error"]["line"] == 1


def test_a_script_that_never_ends_is_stopped_and_its_picture_kept():
    r = runner.run((ROOT / "sw" / "examples" / "square.pio").read_text(),
                   next(p for p in PRESETS if p["id"] == "square")["script"].replace("sim.run(200)", "sim.run(10 ** 9)"),
                   budget=3000)
    assert r["ok"] and "3000 clocks" in r["note"] and r["clocks"] == 3000 and r["rows"]


def test_the_archive_is_enough_by_itself(tmp_path):
    """What the page unpacks, on a path with nothing else of the repository
    on it, runs an example."""
    with zipfile.ZipFile(tmp_path / "mimic.zip", "w") as z:
        for name, p in build.archive_files():
            z.write(p, name)
    with zipfile.ZipFile(tmp_path / "mimic.zip") as z:
        z.extractall(tmp_path / "mimic")
    code = ("import sys; sys.path.insert(0, 'web'); import runner; p = runner.presets()[0]; "
            "r = runner.run(p['source'], p['script']); print(r['out']); d = runner.demo('bridge'); print(d['ok'])")
    out = subprocess.run([sys.executable, "-I", "-c", code], cwd=tmp_path / "mimic", capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert "machine 1 received 'H'" in out.stdout and out.stdout.strip().endswith("True")


def test_the_page_fetches_nothing_from_elsewhere():
    """It says so. Links to click are allowed; things to load are not."""
    for name in ("index.html", "worker.js"):
        text = (ROOT / "web" / name).read_text()
        loads = re.findall(r"""(?:src|import|from|fetch\(|new URL\()\s*=?\s*\(?["'](https?:[^"']+)""", text)
        assert not loads, (name, loads)
        for url in re.findall(r"""href=["'](https?:[^"']+)""", text):
            assert url.startswith("https://github.com/Tor1121/mimic"), url
    assert "<link" not in (ROOT / "web" / "index.html").read_text()


def test_links_of_the_page_lead_to_files_that_exist():
    text = (ROOT / "web" / "index.html").read_text()
    for path in re.findall(r"github\.com/Tor1121/mimic/blob/main/([^\"'#]+)", text):
        assert (ROOT / path).exists(), path


def test_the_build_pins_the_version_the_workflow_installs():
    gds = (ROOT / ".github" / "workflows" / "gds.yaml").read_text()
    assert "pyodide@" + build.PYODIDE_VERSION in gds


def test_both_guides_build_and_check_the_same_directory():
    gds = (ROOT / ".github/workflows/gds.yaml").read_text().split("  play:")[1]
    assert "node-version: 22" in gds
    assert "python3 web/build.py site/play --pyodide pyo/node_modules/pyodide" in gds
    assert "node web/check.mjs site/play" in gds
    for path in ("web/README.md", "docs/check-it-yourself.md"):
        guide = (ROOT / path).read_text()
        assert "Node 22" in guide and "npm registry" in guide
        assert f'''work=$(mktemp -d)
(cd "$work" && npm install pyodide@{build.PYODIDE_VERSION})
python3 web/build.py "$work/site" --pyodide "$work/node_modules/pyodide"
node web/check.mjs "$work/site"''' in guide


# One way to do each challenge. Trying them? Then stop reading here.
SOLVED = {
    "challenge-1": """
.program first_pulse
.wrap_target
    set pins, 1 [2]
    set pins, 0 [4]
.wrap
""",
    "challenge-2": """
.program remote
.wrap_target
    pull block
    set pins, 1     [23]
    set pins, 0     [3]
    set x, 11
bit:
    out y, 1
    set pins, 1     [4]
    jmp !y, end
    nop             [5]
end:
    set pins, 0     [3]
    jmp x--, bit
.wrap
""",
    "challenge-3": """
.program distance
.wrap_target
    pull block
    set pins, 1     [9]
    set pins, 0
    mov x, ~null
    wait 1 pin 0
high:
    jmp x--, more
more:
    jmp pin, high
    mov isr, x
    push
.wrap
"""}


def challenge(name, source):
    return runner.run(source, next(p for p in PRESETS if p["id"] == name)["script"])


@pytest.mark.parametrize("name", SOLVED)
def test_a_challenge_can_be_passed(name):
    r = challenge(name, SOLVED[name])
    assert r["ok"] and "\nPASS." in r["out"], r


@pytest.mark.parametrize("name, right, wrong, says", [
    ("challenge-1", "[4]", "[5]", "low for [6]"),
    ("challenge-2", "nop             [5]", "nop             [3]", "bit 0 is high for 1000 us"),
    ("challenge-2", "set x, 11", "set x, 10", "after 11 bits"),
    ("challenge-2", "jmp !y", "jmp y--", "read something else"),
    ("challenge-2", "set pins, 0     [3]\n    set x", "set pins, 0     [6]\n    set x", "after 0 bits it is low for 900 us"),
    ("challenge-2", "[23]", "[11]", "a start should be high for 2400 us"),
    ("challenge-3", "[9]", "[4]", "the trigger is high for 5 us"),
    ("challenge-3", "jmp pin, high", "jmp pin, high [1]", "at most 8 us off"),
    ("challenge-3", "    push\n", "", "nothing was pushed")])
def test_a_challenge_says_what_is_wrong(name, right, wrong, says):
    assert SOLVED[name].count(right) >= 1
    r = challenge(name, SOLVED[name].replace(right, wrong, 1))
    assert r["ok"] and says in r["out"] and "PASS" not in r["out"], r["out"]


def test_a_challenge_runs_from_a_terminal(tmp_path):
    tool = [sys.executable, "-B", str(ROOT / "web" / "runner.py"), "challenge-1"]
    start = subprocess.run(tool, capture_output=True, text=True, check=True).stdout
    assert ".program first_pulse" in start
    mine = tmp_path / "my.pio"
    for source, says in ((start, "NOT YET"), (SOLVED["challenge-1"], "PASS")):
        mine.write_text(source)
        assert says in subprocess.run(tool + [str(mine)], capture_output=True, text=True, check=True).stdout
    mine.write_text(".program first_pulse\n    bogus\n")
    wrong = subprocess.run(tool + [str(mine)], capture_output=True, text=True)
    assert wrong.returncode and "line 2 of the program" in wrong.stderr


def test_every_instruction_on_the_challenge_page_assembles_as_written():
    """The page once named a line `zero`, which the assembler keeps for itself."""
    from mimic import asm
    page = (ROOT / "docs" / "your-turn.md").read_text(encoding="utf-8")
    table = page.split("| Write | It does |")[1].split("\n\n")[0]
    lines = [code for row in table.splitlines()[2:] for code in re.findall(r"`([^`]+)`", row.split("|")[1])]
    assert len(lines) >= 11
    for code in lines:
        jump = re.fullmatch(r"jmp .*, (\w+)", code)
        asm.assemble(".program p\n" + (jump[1] + ":\n" if jump else "") + "    " + code + "\n")
