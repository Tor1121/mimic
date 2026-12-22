# SPDX-License-Identifier: Apache-2.0
"""Each trial enables exactly one source edit. Reset is an independent netlist edit."""
import json

from extract import require


# name, source, exact expression, incorrect replacement. The two priority
# edits force the lowest-numbered writer to win a contested lane.
FAULTS = [
    ("upper_level", "core", "pv[15:0]", "pv[31:16]"),
    ("upper_oe_mask", "core", "dm[7:0]", "dm[15:8]"),
    ("low_wins_level", "core", "pad_out <= pad_out_n;",
     "(pad_out_n & ~f_pins_mask[15:0]) | (f_pins_val[15:0] & f_pins_mask[15:0])"),
    ("low_wins_oe", "core", "pad_oe  <= pad_oe_n;",
     "(pad_oe_n & ~f_dirs_mask[7:0]) | (f_dirs_val[7:0] & f_dirs_mask[7:0])"),
    ("stale_level", "core", "f_pins_val[16*m +: 16] & f_pins_mask[16*m +: 16]",
     "f_pins_val[16*m +: 16]"),
    ("stale_oe", "core", "f_dirs_val[8*m +: 8] & f_dirs_mask[8*m +: 8]",
     "f_dirs_val[8*m +: 8]"),
    ("drop_level", "core", "pad_out_n = pad_out;", "16'd0"),
    ("drop_oe", "core", "pad_oe_n = pad_oe;", "8'd0"),
    ("keep_old_high", "core", "pad_out_n & ~f_pins_mask[16*m +: 16]", "pad_out_n"),
    ("oe_uses_level", "core", "dv[7:0]", "pv[7:0]"),
    ("out_inv_bypass", "core", "pad_out ^ out_inv", "pad_out"),
    ("oe_inv_bypass", "core", "pad_oe ^ oe_inv", "pad_oe"),
    ("miso_bypass", "package", "miso, host_dq_en", "pads_out[11]"),
    ("irq_bypass", "package", "irq_pin_en ? host_irq : pads_out[10]", "pads_out[10]"),
    ("dq_bypass", "package", "host_dq_en ? host_dq : uo_low", "uo_low"),
]


def edit(folder, core, package):
    texts = {"core": core.read_text(), "package": package.read_text()}

    def change(which, old, new):
        require(texts[which].count(old) == 1, f"Wrong fault site for {old}")
        texts[which] = texts[which].replace(old, new)

    # Both files in this function are written only to the trial directory.
    change("core", "input  wire        clk,", "input wire [3:0] damage, input wire clk,")
    change("package", "input  wire       ena,", "input wire [3:0] damage, input wire ena,")
    change("package", " u_core (", " u_core (.damage(damage),")
    for i, (name, target, original, wrong) in enumerate(FAULTS, 1):
        left, right, suffix = "", original, ""
        if original.endswith(";"):
            prefix, separator, rhs = original[:-1].rpartition(" ")
            left, right, suffix = prefix + separator, rhs, ";"
        if name == "miso_bypass":
            right, suffix = original.split(", ")
            suffix = ", " + suffix
        change(target, original, f"{left}((damage == 4'd{i}) ? ({wrong}) : ({right})){suffix}")
    result = (folder / core.name, folder / package.name)
    for path, name in zip(result, ["core", "package"]):
        path.write_text(texts[name])
    return result


def reset_edit(clean, broken):
    """Keep the actual asynchronous register but reset level bit 0 high."""
    net = json.loads(clean.read_bytes())
    module = net["modules"]["pad_dut"]
    bits = module["ports"]["raw_out"]["bits"]
    cell, = [c for c in module["cells"].values() if c["type"] == "$adff"
             and c["connections"]["Q"] == bits]
    require(cell["parameters"]["ARST_VALUE"] == "0"*16, "Unexpected reset")
    cell["parameters"]["ARST_VALUE"] = "0"*15 + "1"
    broken.write_text(json.dumps(net, separators=(",", ":")))
