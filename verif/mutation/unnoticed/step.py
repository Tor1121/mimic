# SPDX-License-Identifier: Apache-2.0
"""Prove the remaining single edits with Yosys SAT and check each control.

Evert each flip-flop into a shared Q input and compared data, clock and
reset outputs. This checks a step from *any* equal state. Only the page
word needs a weaker state relation and temporal induction (see page).
"""
from pathlib import Path
import subprocess
import tempfile

from prove import mutate, planted


# Each site has a separate control on the same path in the clean source.
# The control is a line number and a unique substitution on that line.
CASES = {
    "core": {
        "351:53": (351, "1'b1", "1'b0"),
        "358:31": (358, "dbg_wdt", "~dbg_wdt"),
        "359:31": (359, "~tx_full", "tx_full"),
        "360:31": (360, "~rx_empty", "rx_empty"),
        "501:17": (504, "= rx_full", "= ~rx_full"),
        "502:18": (508, "= f_tx_level", "= ~f_tx_level"),
        "518:21": (518, "32'd0", "32'h80000000"),
    },
    "crc": {"170:44": (170, "1'b1", "1'b0")},
    "fifo": {
        "56:42": (56, "1'b0", "1'b1"),
        "57:42": (57, "1'b0", "1'b1"),
        "98:31": (153, "+", "-"),
        "99:31": (154, "+", "-"),
    },
    "mrx": {"54:21": (63, "mid = edg", "mid = ~edg")},
    "sm": {
        "15:29": (361, "+ SM_ID", "+ SM_ID + 2'd1"),
        "136:53": (136, "? 3'd5", "? 3'd4"),
        "137:53": (137, "? 3'd5", "? 3'd4"),
        "141:53": (141, "? 5'd23", "? 5'd22"),
        "201:33": (201, "+", "-"),
        "202:34": (202, "6'd32", "6'd15"),
        "409:35": (434, "jump_addr = idx", "jump_addr = ~idx"),
        "409:49": (424, "take = 1'b1", "take = 1'b0"),
        "409:62": (440, "lvl = pin_bit", "lvl = ~pin_bit"),
        "499:25": (499, "3'd3: ;", "3'd3: load_y = 1'b1;"),
        "634:27": (634, ", cs_m3", ", ~cs_m3"),
        "635:27": (635, "idx[2:0]", "~idx[2:0]"),
        "638:27": (638, ", cx_m3", ", ~cx_m3"),
        "639:27": (639, "ss_field[2:0]", "~ss_field[2:0]"),
    },
    "store": {
        "180:30": (180, "1'b1", "1'b0"),
        "245:14": (251, "= w5", "= ~w5"),
        "169:75": (169, "pg_data", "~pg_data"),
    },
}


def control(file, edit):
    line, old, new = edit
    lines = (mutate.SRC / file).read_text().splitlines(keepends=True)
    if lines[line - 1].count(old) != 1:
        raise ValueError((file, edit))
    lines[line - 1] = lines[line - 1].replace(old, new)
    return "".join(lines)


def page(copy):
    # Keep the sequencer clocked. Its held data may differ in bit 16
    # when the held address is IMEM_DATA. Compare all other state,
    # including what consumes the full, unmodified sequencer outputs.
    files = " ".join(copy + "/" + f for f in mutate.CORE)
    return f"""
read_verilog -defer {files}
hierarchy -check -top mimic_core -chparam LATCH 0
proc
expose -evert mimic_core/t:*mimic_sm* mimic_core/t:*mimic_mrx*
setattr -set keep_hierarchy 1 mimic_core/c:u_seq
flatten
hierarchy -top mimic_core
select -assert-count 5 mimic_core/w:u_store.m_dout mimic_core/w:u_store.m_wen mimic_core/w:u_store.m_ren mimic_core/w:u_store.m_addr mimic_core/w:u_store.m_din
select -assert-count 1 mimic_core/w:held
expose -input mimic_core/w:u_store.m_dout
expose mimic_core/w:u_store.m_wen mimic_core/w:u_store.m_ren mimic_core/w:u_store.m_addr mimic_core/w:u_store.m_din
expose mimic_core/w:sw_setup mimic_core/w:sw_go mimic_core/w:sw_addr mimic_core/w:iw_addr mimic_core/w:iw_mask mimic_core/w:held
opt_clean
expose -evert-dff mimic_core/t:$adff mimic_core/t:$dff
opt_clean
select -assert-none mimic_core/t:$*ff* mimic_core/t:$*latch*
setattr -unset keep_hierarchy mimic_core/c:u_seq
flatten
hierarchy -top mimic_core
check -assert
select -assert-count 6 t:$adff
async2sync
rename mimic_core {copy}
design -stash {copy}
"""


def circuit(block, copy):
    if block == "page":
        return page(copy)
    top = "mimic_" + block
    files = [top + ".v"]
    cuts = ""
    if block in ("core", "sm"):
        top = "mimic_core"
        files = mutate.CORE
        # Elaborate the real four SM instances, including their ID overrides.
        # Turn unchanged children into shared replies and compared requests.
        keep = " mimic_core/t:*mimic_sm* %d" if block == "sm" else ""
        cuts = """select -assert-count 4 mimic_core/t:*mimic_sm*
expose -evert mimic_core/t:*mimic_*""" + keep
    elif block == "crc":
        files.append("mimic_cfg.v")
        cuts = "expose -evert mimic_crc/t:*mimic_cfg*"
    elif block == "store":
        cuts = """expose -input mimic_store/w:m_dout
expose mimic_store/w:m_wen mimic_store/w:m_ren mimic_store/w:m_addr mimic_store/w:m_din
opt_clean"""
    return f"""
read_verilog -defer {' '.join(copy + '/' + f for f in files)}
hierarchy -check -top {top}
proc
{cuts}
flatten
hierarchy -top {top}
memory_map
expose -evert-dff t:$adff t:$dff
opt_clean
check -assert
select -assert-none t:$*ff* t:$*latch*
rename {top} {copy}
design -stash {copy}
"""


def compare(block, variant, negative):
    file = "mimic_store.v" if block == "page" else f"mimic_{block}.v"
    if variant == (mutate.SRC / file).read_text():
        raise ValueError(f"unchanged copy of {file}")
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for copy in ("gold", "gate"):
            (work / copy).mkdir()
            for src in mutate.CORE + ["mimic_regs.vh"]:
                content = variant if copy == "gate" and src == file else (mutate.SRC / src).read_text()
                if block == "page" and src == "mimic_core.v":
                    content = content.replace("endmodule", """
    wire [31:0] held = sw_addr == A_IMEM_DATA ? sw_data & ~32'h10000 : sw_data;
endmodule""")
                (work / copy / src).write_text(content)
        script = circuit(block, "gold") + circuit(block, "gate") + """
design -copy-from gold gold
design -copy-from gate gate
miter -equiv -flatten gold gate compare
hierarchy -top compare
opt
check -assert
"""
        options = ""
        marker = "no model found: SUCCESS!"
        if block == "page":
            options = "-seq 2 -set-init-zero"
            if not negative:
                options += " -tempinduct -maxsteps 3"
                marker = "Induction step proven: SUCCESS!"
        if negative:
            marker = "model found: FAIL!"
        expectation = "-falsify" if negative else "-verify"
        script += f"sat {expectation} {options} -prove trigger 0 -show trigger\n"
        result = subprocess.run(["yosys", "-Q", "-p", script], cwd=work,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if result.returncode or marker not in result.stdout:
            raise RuntimeError(result.stdout[-2000:])


def run(blocks):
    for block in blocks:
        file = f"mimic_{block}.v"
        for site, edit in CASES[block].items():
            name, variant = planted(file, site)
            print(name, flush=True)
            scope = "page" if block == "store" and site == "169:75" else block
            compare(scope, variant, False)
            print(f"  control at {edit[0]}: {edit[1]} -> {edit[2]}", flush=True)
            compare(scope, control(file, edit), True)
            print("PASS, control detected", flush=True)


if __name__ == "__main__":
    run(CASES)
