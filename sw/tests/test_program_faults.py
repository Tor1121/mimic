"""verif/mutation/programs.py plants faults in the example programs. Here
the tool itself is held to what it says it plants, on small cases; its
runs are recorded in docs/verification.md."""
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("programs", ROOT / "verif" / "mutation" / "programs.py")
pf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pf)


def bodies(line):
    return {(kind, " ".join(text.split(";")[0].split())) for kind, text in pf.variants(line)}


def test_what_is_planted_in_one_line():
    got = bodies("    jmp x-- bitloop   [6]  ; eight ticks a bit")
    assert got == {("delay+", "jmp x-- bitloop [7]"), ("delay-", "jmp x-- bitloop [5]"), ("jump", "jmp bitloop [6]"),
                   ("jump", "mov y, y [6]"), ("x/y", "jmp y-- bitloop [6]")}
    got = bodies("    set pins, 1     side 0 [7]")
    assert ("side", "set pins, 1 side 1 [7]") in got and ("side", "set pins, 1 [7]") in got
    assert ("number", "set pins, 0 side 0 [7]") in got and ("number", "set pins, 2 side 0 [7]") in got
    assert ("pins", "set pindirs, 1 side 0 [7]") in got and ("nop", "mov y, y side 0 [7]") in got
    got = bodies("    wait 0 pin 0")
    assert ("number", "wait 1 pin 0") in got and ("number", "wait 0 pin 1") in got and ("delay+", "wait 0 pin 0 [1]") in got


def test_a_comment_and_the_indent_stay_and_no_variant_is_the_line_itself():
    line = "    in pins, 1      [3]         ; tick 6 of each bit"
    for kind, text in pf.variants(line):
        assert text.startswith("    ") and text.rstrip().endswith("; tick 6 of each bit")
        assert " ".join(text.split(";")[0].split()) != "in pins, 1 [3]"


def test_every_mutant_of_a_program_assembles_to_other_words():
    from mimic.asm import assemble
    todo, skipped = pf.mutants("uart_tx")
    words = {k: list(p.instructions) for k, p in assemble((ROOT / "sw" / "examples" / "uart_tx.pio").read_text()).items()}
    assert len(todo) > 15 and {m["kind"] for m in todo} >= {"delay+", "delay-", "side", "number", "jump", "nop"}
    for m in todo:
        assert {k: list(p.instructions) for k, p in assemble(m["text"]).items()} != words
        assert m["text"].count("\n") == (ROOT / "sw" / "examples" / "uart_tx.pio").read_text().count("\n")
