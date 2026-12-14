"""check.py, the one command that runs every check, and the page that
explains it (docs/check-it-yourself.md): the two name the same checks, a
check that cannot run is never counted as passed, and a failure makes the
command fail."""
import importlib.util
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("check", ROOT / "check.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)
PAGE = (ROOT / "docs" / "check-it-yourself.md").read_text()


def test_the_page_names_every_check_and_no_other():
    table = PAGE[PAGE.index("## Each claim"):PAGE.index("## What one command cannot show")]
    named = set()
    for row in table.splitlines():
        if row.startswith("| ") and not row.startswith(("| Claim", "| ---")):
            named |= set(re.findall(r"`([a-z]+)`", row.split("|")[3])) & set(check.NAMES)
    assert named == set(check.NAMES), named ^ set(check.NAMES)
    assert "python3 check.py quick" in PAGE and "python3 check.py quick" in (ROOT / "README.md").read_text()


def test_every_file_and_target_a_check_names_is_there():
    makefile = (ROOT / "Makefile").read_text()
    for name, claim, cwd, cmd, missing, long, quick in check.CHECKS:
        words = " ".join(cmd).replace("&&", " ").split()
        for w in words:
            if w.endswith((".py", ".xml")) and "/" in w and not w.endswith("results.xml"):
                assert (ROOT / cwd / w).exists(), (name, w)
        for target in re.findall(r"\bmake (\w+)", " ".join(cmd)):
            assert re.search(r"^%s:" % target, makefile, re.M), (name, target)
    assert [c[0] for c in check.CHECKS if c[6]] == ["demos", "docs", "pico"]


def run(*args):
    return subprocess.run([sys.executable, str(ROOT / "check.py"), *args], capture_output=True, text=True)


def test_the_list_and_a_wrong_name():
    r = run("--list")
    assert r.returncode == 0 and all(n in r.stdout for n in check.NAMES)
    r = run("lockstop")
    assert r.returncode == 2 and "no check called lockstop" in r.stdout


def test_a_failure_fails_and_a_check_left_out_is_not_a_pass(monkeypatch, capsys):
    ok = ("fine", "a check that passes", ".", [sys.executable, "-c", "pass"], lambda: [], "0 s", True)
    bad = ("broken", "a check that fails", ".", [sys.executable, "-c", "raise SystemExit(3)"], lambda: [], "0 s", True)
    gone = ("absent", "a check without its tool", ".", ["no-such-tool"], lambda: ["no-such-tool"], "0 s", True)
    for checks, code, line in (([ok], 0, "1 passed, 0 failed, 0 left out"),
                               ([ok, bad], 1, "1 passed, 1 failed, 0 left out"),
                               ([ok, gone], 0, "1 passed, 0 failed, 1 left out (left out is not passed"),
                               ([gone], 1, "0 passed, 0 failed, 1 left out")):
        monkeypatch.setattr(check, "CHECKS", checks)
        monkeypatch.setattr(check, "NAMES", [c[0] for c in checks])
        assert check.main([]) == code
        out = capsys.readouterr().out
        assert line in out, out
        if gone in checks:
            assert "LEFT OUT" in out and "needs no-such-tool" in out


def read(path):
    return (ROOT / path).read_text()


CHECKS = {c[0]: c for c in check.CHECKS}
REPORT = read("flow/reports/fresh-machine-2026-12-14.md")
VERIFY = read(".github/workflows/verify.yaml")
GDS = read(".github/workflows/gds.yaml")
SETUP = read("tools/setup_env.sh")


def test_estimates_follow_the_individual_runs():
    rows = {"demos": "Demo text and pictures", "docs": "Document numbers", "pico": "Pico programs",
            "software": "Protocols", "emulator": "**Extra** emulator", "lint": "Lint",
            "lockstep": "Flip-flops", "formal": "Proofs", "chip": "Chip pins",
            "fpga": "FPGA simulation", "gates": "Gates"}
    for name, row in rows.items():
        line = next(line for line in REPORT.splitlines() if line.startswith("| " + row + " |"))
        seconds = float(line.split("|")[3].split()[0].replace(",", ""))
        minutes = round(seconds / 60)
        estimate = f"{round(seconds)} s" if seconds < 120 else f"{minutes} min"
        if seconds >= 6 * 3600:
            estimate = f"{minutes // 60} h {minutes % 60} min"
        assert CHECKS[name][5] == estimate
    assert "Debian 13" in PAGE and "Debian 13" in REPORT
    assert "four shared CPU cores" in PAGE and "four CPU cores" in REPORT
    assert re.search(r"Kernel ping .*Left out", REPORT) and "no timing for the Linux ping" in PAGE


def test_optional_inputs_do_not_block_the_rest(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(check, "ROOT", str(tmp_path))
    monkeypatch.setattr(check, "module", lambda name: False)
    monkeypatch.setenv("PATH", "")
    for key in ("PIOASM", "PIO_EXAMPLES", "PIO_THIRD_PARTY"):
        monkeypatch.delenv(key, raising=False)
    assert CHECKS["software"][4]() == []
    assert {x.split()[0] for x in CHECKS["pico"][4]()} == {"PIOASM", "PIO_EXAMPLES"}
    assert set(CHECKS["emulator"][4]()) == {"make", "node", "npm"}
    check.listing()
    out = capsys.readouterr().out
    for tool, test in (("sigrok-cli", "store_lookup"), ("micropython", "board"),
                       ("make -C verif/replay", "replay"), ("PIO_THIRD_PARTY", "third_party")):
        assert tool in out and tool in PAGE and tool in read(f"sw/tests/test_{test}.py")
    assert "Node 22" in out and "TAP" in out
    assert "python3 -m pytest -q -rs tests" in PAGE
    witness = read("sw/tests/test_witness.py")
    assert '"git", "cat-file", "-e"' in witness and 'pytest.skip("commit %s is not in this checkout"' in witness
    guard = VERIFY.split("tests/test_sigrok.py")[1].split("\n\n")[0]
    assert '! echo "$out" | grep -q "skipped"' in guard and "test_sigrok.py" in PAGE


def test_linux_prerequisites(monkeypatch):
    monkeypatch.setenv("PATH", "")
    monkeypatch.setattr(check.os.path, "exists", lambda path: False)
    assert CHECKS["linux"][4] == check.need_linux
    missing = check.need_linux()
    for item in ("sudo", "ip", "ping", "/dev/net/tun"):
        assert item in missing and item in PAGE
    tap = read("verif/linux/tap_ping.py")
    assert 'os.open("/dev/net/tun"' in tap and '["ping",' in tap and 'sh("ip",' in tap
    monkeypatch.setattr(check.shutil, "which", lambda tool: tool)

    def denied(cmd, capture_output):
        assert cmd == ["sudo", "-n", "true"] and " ".join(cmd) in PAGE
        return subprocess.CompletedProcess(cmd, 1)

    monkeypatch.setattr(check.subprocess, "run", denied)
    assert "sudo without a password" in check.need_linux()


def test_quick_and_setup_instructions():
    assert PAGE.index("git clone") < PAGE.index("cd mimic") < PAGE.index("python3 check.py quick") < PAGE.index("tools/setup_env.sh")
    assert 'requires-python = ">=3.9"' in read("sw/pyproject.toml") and "Python 3.9 or later" in PAGE
    assert "python3 -m pip install pytest" in PAGE and "python3 -m pytest --version" in PAGE
    assert "tests/test_protocol_count.py" in CHECKS["docs"][3] and "test_protocol_count.py" in PAGE
    assert "source ~/mimic-tools/env.sh" in PAGE and "$HOME/mimic-tools" in SETUP
    for item in ("x86-64", "3.2 GB", "git curl tar gzip build-essential cmake coreutils findutils python3 python3-venv"):
        assert item in PAGE and item in REPORT
    assert "sparse-checkout" in SETUP and "nproc" in SETUP
    assert "python3 -m venv ../mimic-venv\nsource ../mimic-venv/bin/activate" in PAGE
    assert 'source "$DIR/oss-cad-suite/environment"' in SETUP
    assert """tools/setup_env.sh
source ~/mimic-tools/env.sh
python3 -m pytest --version
make -C verif/replay
python3 check.py""" in PAGE
    assert "all: $(OBJ)/Vreplay_top" in read("verif/replay/Makefile")


def test_formal_runs_broken_copies():
    assert "python3 verif/mutation/window/host.py" in read("Makefile")
    assert "run(mutate.planted(" in read("verif/mutation/window/host.py")
    assert "$fatal(" in read("verif/mutation/window/host.sv") and "FATAL" in REPORT and "FATAL" in PAGE


def test_local_and_automatic_inputs():
    for env in ("PIOASM", "PIO_EXAMPLES", "PIO_THIRD_PARTY"):
        assert "export " + env + "=" in SETUP and env in PAGE
    assert {"tests/test_third_party.py", "tests/test_asm_vs_pioasm.py", "tests/test_official_examples.py"} <= set(CHECKS["pico"][3])
    assert "python3 check.py pico" in PAGE
    words = read("sw/tests/test_asm_vs_pioasm.py")
    assert "PIO_EXAMPLES" in words and "PIO_THIRD_PARTY" not in words and "list(LOCAL)" in words
    assert 'PIO_EXAMPLES="$PIO_THIRD_PARTY" python3 -m pytest -q tests/test_asm_vs_pioasm.py' in PAGE


def test_emulator_and_lockstep_defaults():
    assert CHECKS["emulator"][3] == ["make", "oracle"]
    assert "node-version: '22'" in VERIFY and "Node 22" in PAGE and "npm registry" in PAGE
    assert "--cases $(or $(CASES),3000)" in read("Makefile") and "3,000 random cases" in PAGE
    assert "make oracle CASES=10000 SEED=1" in PAGE and "make oracle CASES=10000 SEED=1" in VERIFY
    assert '--examples "$PIO_EXAMPLES"' in VERIFY and '--examples "$HOME/third"' in VERIFY
    local = read("verif/lockstep/Makefile")
    assert "make -C verif/lockstep STORAGE=latch" in PAGE and "ifeq ($(STORAGE),latch)" in local
    assert "SEEDS ?= 20" in local and "CYCLES ?= 4000" in local and "20 seeds of 4,000 cycles" in PAGE
    assert "make lockstep SEEDS=20 CYCLES=5000" in VERIFY and "20 seeds of 5,000 cycles" in PAGE


def test_job_versions():
    chip = read(".github/workflows/test.yaml").split("  test:")[1].split("  store_macro_model:")[0]
    lockstep = VERIFY.split("  lockstep:")[1].split("  fpga:")[0]
    assert "iverilog_13.0" in lockstep and "13.0" in PAGE and "install -y iverilog" in chip
    assert "pip install -r test/requirements.txt" in lockstep and "pip install -r test/requirements.txt" in chip
    assert "test/requirements.txt" not in SETUP
    for pin in read("test/requirements.txt").splitlines():
        assert pin.replace("==", " ") in PAGE
    assert "PDK_REV=89d42ee6" in SETUP and "/89d42ee6" in lockstep and "89d42ee6" in PAGE
    assert "e73adb40" in GDS.split("  equiv:")[1] and "e73adb40" in PAGE


def test_routed_comparison():
    equiv = GDS.split("  equiv:")[1].split("  play:")[0]
    for item in ("GDS_logs", "final/nl/", "*.nl.v", "verif/equiv/plant.py"):
        assert item in equiv and item in PAGE
    for item in ("49179121327", "tt_submission/", 'verif/equiv/run.sh /tmp/routed.v "$PDK_LIB"',
                 "python3 verif/equiv/plant.py /tmp/routed.v /tmp/wrong14.v",
                 'verif/equiv/run.sh /tmp/wrong14.v "$PDK_LIB" /tmp/wrong14'):
        assert item in REPORT and item in PAGE
    assert 'export PDK_LIB=' in SETUP and "chip_gl.v" in read("flow/gl_netlist.sh")
    assert 'if verif/equiv/run.sh "$RUNNER_TEMP/wrong.nl.v"' in equiv and "Verification failed" in equiv


def test_local_gate_statistics_are_private_to_the_build():
    script = read("flow/gl_netlist.sh")
    assert "chip.stat" not in script
    assert "tee -o $OUT/chip_gl.stat" in script and '"$OUT/chip_gl.stat" | tail' in script
    assert "flow/reports/chip_*" in read(".gitignore").splitlines()


def test_the_page_adds_up_the_times_it_quotes():
    def minutes(text):
        h = re.search(r"(\d+) h", text)
        m = re.search(r"(\d+) min", text)
        s = re.search(r"(\d+) s", text)
        return (int(h.group(1)) * 60 if h else 0) + (int(m.group(1)) if m else 0) + (int(s.group(1)) / 60 if s else 0)
    rest = sum(minutes(c[5]) for c in check.CHECKS if c[0] not in ("gates", "linux"))
    assert 3.75 * 60 < rest < 4.25 * 60 and "about four hours together" in " ".join(PAGE.split())
    assert 6.5 * 60 < minutes(CHECKS["gates"][5]) < 7 * 60 and "almost seven more" in " ".join(PAGE.split())
    # the failure that report met is named on the page, with the account of it and the correction in the bench
    assert "Failed on CAN" in REPORT and "can-node-on-gates-2026-12-14.md" in PAGE
    assert "def _lead(self):" in read("test/test.py") and "can_node" in read("flow/reports/can-node-on-gates-2026-12-14.md")
    again = read("flow/reports/gates-after-host-fix-2026-12-14.md")
    rows = [r for r in again.splitlines() if re.match(r"\| `(test|test_store_chip|filter_frames)\.", r)]
    assert len(rows) == 38 and all(r.split("|")[3].strip().rstrip("¹") == "PASS" for r in rows)
    assert "all 38 tests pass on gates" in " ".join(PAGE.split()) and "`make latches` passed" in again
    # and the one command of that run that ended with an error is on the page, as the report has it
    assert "simulator segfaulted" in again and "`driven_by_a_pico_s_pio` run by itself passes" in " ".join(PAGE.split())


def test_the_page_keeps_its_point_and_its_figures():
    """The page opens with what it is for and three ways in, and a row of the table says how much was
    tried (a fresh reader's corrections may add to the page, not take these away)."""
    assert PAGE.index("**In short.**") < PAGE.index("## Three ways, by how much time you have") < PAGE.index("## Step by step")
    ways = PAGE[PAGE.index("## Three ways"):PAGE.index("`python3 check.py --list`")]
    assert [row.split("|")[1].strip() for row in ways.splitlines() if row.startswith("| ")][2:] == ["None", "A minute", "Several hours"]
    # the sample output shows the lines the script prints today
    for name in ("demos", "docs", "pico"):
        assert re.search(r"^%s +pass +\d+s  %s$" % (name, re.escape(CHECKS[name][1])), PAGE, re.M), name
    table = PAGE[PAGE.index("## Each claim"):PAGE.index("### Pico programs")]
    for words in ("34 of Raspberry Pi's own and 22 by other people", "Ten blocks", "24 of them also read by sigrok's decoders",
                  "Tiny Tapeout's precheck", "for every input and every state", "The six demonstrations"):
        assert words in table, words


def test_a_machine_without_tclsh_is_told_so(monkeypatch, capsys):
    """One test of the build's scripts runs tclsh, which setup does not bring. The automatic runs have
    it and may not skip the test; elsewhere the test is skipped with its reason, and the list names it."""
    monkeypatch.setenv("PATH", "")
    check.listing()
    assert "tclsh" in capsys.readouterr().out and "`tclsh`" in PAGE and "`tcl`" in PAGE
    test = read("sw/tests/test_sram_checks.py")
    assert 'not shutil.which("tclsh") and not os.environ.get("CI")' in test and '["tclsh", script' in test
