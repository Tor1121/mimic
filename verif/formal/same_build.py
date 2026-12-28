#!/usr/bin/env python3
"""Older proofs build two blocks without an option the chip has. Same block?

The chip builds its machines with SUPPORT_COMPAT=1 and its Manchester receiver
with SUPPORT_48=1. The proofs sm, wdt, pin_plan, program/ and programs/ leave
the first at 0, and mrx leaves the second at 0. Both builds are compared here
with the options switched off, as reset leaves them:

  - a machine's four PIO_COMPAT bits are 0, and a pin named by an instruction
    is read where the others are. The core sees to that while INPUT_STAGE is
    off (checked on the core itself);
  - the receiver's MRX_CLOCK is 0.

Yosys pairs the registers of the two builds by name and proves by induction
that every register and every output agrees on every clock.

    python3 verif/formal/same_build.py            (needs Yosys)
    python3 verif/formal/same_build.py --faults   (with an option on it must fail)
"""
import pathlib
import subprocess
import sys
import tempfile

SRC = pathlib.Path(__file__).resolve().parents[2] / "src"
CORE = "core sm fifo cfg seq crc mrx store".split()


def yosys(script, files, failure):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        for name, text in files.items():
            (tmp / name).write_text(text)
        (tmp / "mimic_regs.vh").write_text((SRC / "mimic_regs.vh").read_text())
        (tmp / "check.ys").write_text(script)
        run = subprocess.run(["yosys", "-Q", "check.ys"], cwd=tmp, capture_output=True, text=True)
        text = run.stdout + run.stderr
        if run.returncode and failure not in text:
            sys.exit(text[-2000:])
        return run.returncode == 0


def swap(text, old, new):
    assert text.count(old) >= 1, old
    return text.replace(old, new)


def machine(number, options=0, own_pads=False):
    text = (SRC / "mimic_sm.v").read_text()
    head = "    wire measured = "
    assert text.count(head) == 1
    chip = swap(text, "pio_options[", "options_[").replace(head, f"    wire [3:0] options_ = 4'd{options};\n" + head)
    if not own_pads:
        chip = swap(chip, "? pads_now :", "? pins[15:0] :")
    return compare("mimic_sm", text, chip, f"-set SM_ID {number} -set MRX {int(number == 0)}", "SUPPORT_COMPAT")


def receiver(rate=0):
    text = (SRC / "mimic_mrx.v").read_text()
    chip = swap(text, "rate48[", "rate_[")
    head = "    wire        fast_window = "
    assert chip.count(head) == 1
    chip = chip.replace(head, f"    wire [1:0] rate_ = 2'd{rate};\n" + head)
    return compare("mimic_mrx", text, chip, "", "SUPPORT_48")


def compare(top, proofs, chip, params, option):
    def build(file, name, value):
        return (f"read_verilog {file}\nchparam {params} -set {option} {value} {top}\nhierarchy -check -top {top}\n"
                f"proc; flatten; opt_clean; async2sync; dffunmap\nrename -top {name}\ndesign -stash {name}\n")
    script = build("proofs.v", "gold", 0) + build("chip.v", "gate", 1) + (
        "design -copy-from gold -as gold gold\ndesign -copy-from gate -as gate gate\n"
        "equiv_make gold gate both\nhierarchy -top both\nopt_clean\n"
        "equiv_simple; equiv_induct; equiv_status -assert\n")
    return yosys(script, {"proofs.v": proofs, "chip.v": chip}, "unproven $equiv cells")


def core(wrong=False):
    files = {f"mimic_{n}.v": (SRC / f"mimic_{n}.v").read_text() for n in CORE}
    off = "1'b0" if wrong else "pio_compat[PIO_COMPAT_INPUT_STAGE_LSB]"
    body, _ = files["mimic_core.v"].rsplit("endmodule", 1)
    files["mimic_core.v"] = body + f"    always @* assert ({off} || pins[15:0] == sampled);\nendmodule\n"
    blocks = " ".join(f"mimic_{n}.v" for n in CORE if n != "core")
    return yosys(f"""read_verilog {blocks}
read_verilog -formal -sv mimic_core.v
chparam -set LATCH 0 mimic_core
hierarchy -check -top mimic_core
proc; flatten; memory -nomap; opt -full; async2sync
select -assert-min 1 t:$assert t:$check
chformal -lower; opt_clean; async2sync; dffunmap; delete t:$mem_v2
sat -seq 1 -prove-asserts -verify -timeout 300 mimic_core
""", files, "proof did fail")


if __name__ == "__main__":
    checks = [(f"machine {n}", lambda n=n: machine(n)) for n in range(4)]
    checks += [("receiver", receiver), ("the core gives both kinds of pin the same pads", core)]
    for name, check in checks:
        if not check():
            sys.exit("FAIL: " + name)
        print("PASS", name, flush=True)
    if "--faults" in sys.argv:
        faults = [(f"option {1 << b} of a machine on", lambda b=b: machine(0, 1 << b)) for b in range(4)]
        faults += [("pads of its own for a named pin", lambda: machine(0, 0, True)),
                   ("the 48 MHz window", lambda: receiver(1)), ("the 48 MHz tracking", lambda: receiver(2)),
                   ("INPUT_STAGE left out of the core's check", lambda: core(True))]
        for name, check in faults:
            if check():
                sys.exit("NOT caught: " + name)
            print("PASS caught:", name, flush=True)
