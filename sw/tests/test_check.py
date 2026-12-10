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
