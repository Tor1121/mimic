"""verif/equiv: the tool that cuts both sides at their registers, on small
circuits written out by hand (RTLIL text, as Yosys writes it)."""
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "verif" / "equiv" / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CUT = load("cut_registers")
ENC = load("find_encoding")
PLANT = load("plant")

# a register `r` that takes `a`, with a second name `alias` for the same signal
VERILOG_SIDE = r"""module \top
  wire input 1 \clk
  wire input 2 \rst_n
  wire input 3 \a
  wire output 4 \y
  wire \r
  wire \alias
  cell $_DFF_PN1_ $ff
    connect \C \clk
    connect \D \a
    connect \Q \r
    connect \R \rst_n
  end
  connect \alias \r
  connect \y \r
end
"""

# the same register as synthesis stores it: inverted, in a flip-flop that
# resets to 0, with an inverter behind it whose output carries the name
NETLIST_SIDE = r"""module \top
  wire input 1 \clk
  wire input 2 \rst_n
  wire input 3 \a
  wire output 4 \y
  wire \n1
  wire \q
  wire \alias
  cell $_NOT_ $inv_in
    connect \A \a
    connect \Y \n1
  end
  cell $_DFF_PN0_ $ff
    connect \C \clk
    connect \D \n1
    connect \Q \q
    connect \R \rst_n
  end
  cell $_NOT_ $inv_out
    connect \A \q
    connect \Y \alias
  end
  connect \y \alias
end
"""


def ports(text):
    return sorted(line.split()[-1] + ":" + line.split()[1] for line in text.split("\n")
                  if line.split()[:1] == ["wire"] and line.split()[1] in ("input", "output"))


def cut(tmp_path, text, name, **kw):
    src, dst, names = tmp_path / (name + ".il"), tmp_path / (name + "_cut.il"), tmp_path / (name + ".txt")
    src.write_text(text)
    rc = CUT.main(str(src), str(dst), str(names), **{k: str(v) for k, v in kw.items()})
    return rc, dst.read_text(), names


def test_a_register_becomes_one_input_and_four_outputs(tmp_path):
    rc, text, names = cut(tmp_path, VERILOG_SIDE, "gold")
    assert rc == 0 and "$_DFF_" not in text
    assert [p for p in ports(text) if "ff_" in p] == [
        r"\r.ff_arst:output", r"\r.ff_clk:output", r"\r.ff_d:output", r"\r.ff_q:input", r"\r.ff_rval:output"]
    assert r"connect \r.ff_rval 1'1" in text
    assert names.read_text().split() == [r"\r", r"\alias", r"\y"]   # the register, then its other names


def test_a_register_stored_inverted_is_found_through_its_other_name(tmp_path):
    _, gold, names = cut(tmp_path, VERILOG_SIDE, "gold")
    rc, gate, _ = cut(tmp_path, NETLIST_SIDE, "gate", gold_names=names)
    assert rc == 0 and "$_DFF_" not in gate
    assert ports(gate) == ports(gold)                 # the same ports on both sides
    assert r"connect \r.ff_rval 1'1" in gate          # reset to 0, inverted: 1, as the Verilog says


def test_a_flip_flop_that_is_no_register_is_left_and_reported(tmp_path, capsys):
    _, _, names = cut(tmp_path, VERILOG_SIDE, "gold")
    stranger = NETLIST_SIDE.replace(r"connect \Y \alias", r"connect \Y \other").replace(
        r"connect \y \alias", r"connect \y \a").replace(r"wire \alias", r"wire \other")
    rc, gate, _ = cut(tmp_path, stranger, "gate", gold_names=names)
    assert "$_DFF_PN0_" in gate and "LEFT: \\q" in capsys.readouterr().out


def test_a_register_the_netlist_lacks_is_a_free_input_on_both_sides(tmp_path):
    absent = tmp_path / "absent.txt"
    absent.write_text("\\r\n")
    _, gold, names = cut(tmp_path, VERILOG_SIDE, "gold", only=tmp_path / "none.txt" if False else absent, absent=absent)
    assert [p for p in ports(gold) if "ff_" in p] == [r"\r.ff_q:input"]      # an input and nothing more
    no_ff = "\n".join(l for l in NETLIST_SIDE.split("\n"))
    start, end = no_ff.index("  cell $_DFF_PN0_"), no_ff.index("  cell $_NOT_ $inv_out")
    rc, gate, _ = cut(tmp_path, no_ff[:start] + no_ff[end:], "gate", gold_names=names, absent=absent)
    assert [p for p in ports(gate) if "ff_" in p] == [r"\r.ff_q:input"]


def test_a_re_encoded_state_gets_the_verilog_s_bits_on_both_sides(tmp_path):
    two_bits = r"""module \top
  wire input 1 \clk
  wire input 2 \d1
  wire input 3 \d0
  wire \st[1]
  wire \st[0]
  cell $_DFF_P_ $f1
    connect \C \clk
    connect \D \d1
    connect \Q \st[1]
  end
  cell $_DFF_P_ $f0
    connect \C \clk
    connect \D \d0
    connect \Q \st[0]
  end
end
"""
    three = r"""module \top
  wire input 1 \clk
  wire input 2 \d1
  wire input 3 \d0
  wire \h0
  wire \h1
  wire \h2
  cell $_DFF_P_ $a
    connect \C \clk
    connect \D \d0
    connect \Q \h0
  end
  cell $_DFF_P_ $b
    connect \C \clk
    connect \D \d1
    connect \Q \h1
  end
  cell $_DFF_P_ $c
    connect \C \clk
    connect \D \d1
    connect \Q \h2
  end
end
"""
    codes = tmp_path / "codes.txt"
    codes.write_text("group \\st[1] \\st[0] | \\h0 \\h1 \\h2\ncode 00 000\ncode 01 100\ncode 10 011\n")
    none = tmp_path / "none.txt"
    none.write_text("")
    _, gold, names = cut(tmp_path, two_bits, "gold", only=none, codes=codes)
    rc, gate, _ = cut(tmp_path, three, "gate", gold_names=names, codes=codes)
    assert rc == 0 and "$_DFF_" not in gold and "$_DFF_" not in gate
    assert ports(gate) == ports(gold)
    for name in (r"\st.code.stays_listed", r"\st.code.netlist_stays_listed", r"\st[1].ff_d", r"\st.code.ff2_clk"):
        assert name + ":output" in ports(gold)


def test_a_code_whose_reset_value_is_not_listed_is_refused(tmp_path, capsys):
    one = "module \\top\n  wire input 1 \\clk\n  wire input 2 \\d\n  wire \\h\n  cell $_DFF_P_ $a\n" \
          "    connect \\C \\clk\n    connect \\D \\d\n    connect \\Q \\h\n  end\nend\n"
    codes = tmp_path / "codes.txt"
    codes.write_text("group \\st | \\h\ncode 0 1\n")          # the flip-flop starts at 0, which is no listed code
    names = tmp_path / "n.txt"
    names.write_text("\\st\n")
    rc, _, _ = cut(tmp_path, one, "gate", gold_names=names, codes=codes)
    assert rc == 1 and "reset values are no listed code" in capsys.readouterr().out


def test_the_planted_fault_changes_exactly_one_cell():
    text = " sg13cmos5l_nand2_1 a (.A(x));\n" * 3 + " sg13cmos5l_inv_1 b (.A(x));\n"
    out = PLANT.plant(text)
    assert out != text and out.count("sg13cmos5l_nor2_1 ") == 1 and out.count("sg13cmos5l_nand2_1 ") == 2


def test_another_yosys_gets_no_verdict(tmp_path):
    """The scripts read Yosys's text form of a design as one version of the
    tools writes it. A Yosys that writes it another way (here: a stand-in
    whose output has no flip-flop the scripts know) must make run.sh stop at
    once with exit code 2 and say why. The first run of the proof in CI met
    exactly this with a newer Yosys."""
    import os
    import stat
    import subprocess
    stub = tmp_path / "bin"
    stub.mkdir()
    (stub / "yosys").write_text(
        "#!/bin/sh\n"
        "[ \"$1\" = -V ] && { echo 'Yosys 9.99 (stand-in)'; exit 0; }\n"
        "for f in \"$@\"; do case \"$f\" in *.ys) "
        "for out in $(sed -n 's/^write_rtlil //p' \"$f\"); do printf 'module \\\\top\\nend\\n' > \"$out\"; done;; esac; done\n")
    (stub / "yosys").chmod(0o755)
    (tmp_path / "n.v").write_text("module tt_um_tor1121_mimic(); endmodule\n")
    (tmp_path / "l.lib").write_text("library(x) { }\n")
    r = subprocess.run(["bash", str(ROOT / "verif" / "equiv" / "run.sh"), str(tmp_path / "n.v"), str(tmp_path / "l.lib"),
                        str(tmp_path / "work")], capture_output=True, text=True, timeout=120,
                       env=dict(os.environ, PATH=str(stub) + os.pathsep + os.environ["PATH"]))
    assert r.returncode == 2, r.stdout + r.stderr
    assert "no verdict" in r.stdout and "Yosys 9.99" in r.stdout, r.stdout

