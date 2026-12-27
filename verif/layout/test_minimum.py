"""Check when register inputs may share a delay cell, including negative controls."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from minimum import DELAY, choose_delays, group_receivers, long_paths, short_paths, with_room
from repair import configuration, verify_buffers


BEFORE = """sg13cmos5l_nand2_1 comb (.A(a), .B(b), .Y(s));
sg13cmos5l_dfrbpq_1 _80_ (.D(s), .Q(q1), .CLK(clk));
sg13cmos5l_dfrbpq_1 _81_ (.D(s), .Q(q2), .CLK(clk));
sg13cmos5l_dfrbpq_1 _82_ (.D(s), .Q(q3), .CLK(clk));
"""


class HoldRepair(unittest.TestCase):
    def test_select_from_timing_paths(self):
        sample = """Startpoint: _1_ (rising edge-triggered flip-flop clocked by clk)
Endpoint: _80_ (rising edge-triggered flip-flop clocked by clk)
  0.1 0.1 0.1 ^ _80_/D (sg13cmos5l_dfrbpq_1)
  0.2 data arrival time
 -0.030 slack (VIOLATED)
"""
        edge = sample.replace("_80_", "_81_").replace("-0.030", "0.199").replace("VIOLATED", "MET")
        spare = edge.replace("_81_", "_82_").replace("0.199", "0.200")
        self.assertEqual(list(short_paths(sample + edge + spare)), [("_80_/D", True), ("_81_/D", False)])
        with self.assertRaisesRegex(ValueError, "register D"):
            list(short_paths(sample.replace("/D ", "/CLK ")))

    def test_only_an_input_short_of_time_counts_as_long(self):
        def path(register, slack, word="MET"):
            return (f"Startpoint: _1_ (rising)\nEndpoint: {register} (rising)\n"
                    f"   0.1  _2_/X (sg13cmos5l_buf_1)\n   data arrival time\n   {slack}   slack ({word})\n")
        checks = path("_a_", "0.700") + path("_b_", "1.499") + path("_c_", "1.500") + path("_d_", "5.100") \
            + path("_e_", "-0.200", "VIOLATED")
        self.assertEqual(long_paths(checks), {"_a_", "_b_", "_e_"})

    def test_an_input_with_time_to_spare_gets_its_delay_cell(self):
        """It was left at 0.114 ns because the list of long paths names it too."""
        def path(register, slack, ends):
            return (f"Startpoint: _1_ (rising)\nEndpoint: {register} (rising)\n"
                    f"   0.1 0.2 ^ {ends} (sg13cmos5l_dfrbpq_1)\n   data arrival time\n   {slack}   slack (MET)\n")
        with tempfile.TemporaryDirectory() as build:
            run = Path(build) / "runs/wokwi"
            stage = run / "57-openroad-stapostpnr"
            (run / "final/nl").mkdir(parents=True)
            (run / "final/nl/top.nl.v").write_text(
                "sg13cmos5l_buf_1 u1 (.A(a), .X(n1));\nsg13cmos5l_buf_1 u2 (.A(a), .X(n2));\n"
                "sg13cmos5l_dfrbpq_1 _7_ (.D(n1), .Q(q1));\nsg13cmos5l_dfrbpq_1 _8_ (.D(n2), .Q(q2));\n")
            metrics = {"timing__hold_vio__count": 0, "timing__hold__ws": .114}
            # _8_ is short of time at the slow corner, and passes at the fast one.
            for corner, spare in (("nom_fast", ("6.1", "5.0")), ("nom_slow", ("3.4", "0.9"))):
                (stage / corner).mkdir(parents=True)
                metrics["timing__hold_vio__count__corner:" + corner] = 0
                (stage / corner / "max.rpt").write_text(
                    path("_7_", spare[0], "_7_/D") + path("_8_", spare[1], "_8_/D"))
                hold = ("0.114", "0.120") if corner == "nom_fast" else ("1.1", "1.2")
                (stage / corner / "min.rpt").write_text(path("_7_", hold[0], "_7_/D") + path("_8_", hold[1], "_8_/D"))
            (stage / "state_out.json").write_text(json.dumps({"metrics": metrics}))
            self.assertEqual(choose_delays(Path(build)), {"n1": ["_7_/D"]})

    def test_a_latch_and_the_memory_can_be_the_endpoint(self):
        path = """Startpoint: _1_ (rising edge-triggered flip-flop clocked by clk)
Endpoint: %s (positive level-sensitive latch clocked by clk)
  0.1 0.1 0.1 ^ _9_/X (sg13cmos5l_buf_1)
  0.1 0.1 0.1 ^ %s/%s (%s)
  0.2 data arrival time
 -0.030 slack (VIOLATED)
"""
        latch = "u_core.g_sm[0].u_latch"
        sram = "u_core.u_store.u_sram", "A_DIN[3]", "RM_IHPSG13_1P_1024x16_c2_bm_bist"
        self.assertEqual(list(short_paths(path % (latch, latch, "D", "sg13cmos5l_dlhrq_1"))),
                         [(latch + "/D", True)])
        self.assertEqual(list(short_paths(path % (sram[0], *sram))), [("/".join(sram[:2]), True)])
        # The enable of a FIFO word's clock gate was the shortest path of one
        # build (run 51910762425). Its clock pin may never wait.
        gate = "u_core.g_sm[1].u_fifo.g_word[6].u_gate"
        self.assertEqual(list(short_paths(path % (gate, gate, "GATE", "sg13cmos5l_lgcp_1"))), [(gate + "/GATE", True)])
        with self.assertRaises(ValueError):
            list(short_paths(path % (gate, gate, "CLK", "sg13cmos5l_lgcp_1")))
        for wrong in ((latch, latch, "GATE", "sg13cmos5l_dlhrq_1"), (sram[0], sram[0], "A_CLK", sram[2]),
                      (latch, "_7_", "D", "sg13cmos5l_dlhrq_1")):
            with self.assertRaises(ValueError):
                list(short_paths(path % wrong))
        netlist = r"""sg13cmos5l_dlhrq_1 \u_core.g_sm[0].u_latch (.D(\d[1] ), .GATE(g), .Q(q));
RM_IHPSG13_1P_1024x16_c2_bm_bist \u_core.u_store.u_sram (.A_CLK(clk), .A_DIN({a, b, c, e}));
"""
        self.assertEqual(group_receivers(netlist, [latch + "/D", "/".join(sram[:2])]),
                         {"a": ["/".join(sram[:2])], "d[1]": [latch + "/D"]})

    def test_shared_delays_reach_only_selected_data_pins(self):
        pins = ["_80_/D", "_81_/D"]
        delays = group_receivers(BEFORE, pins)
        self.assertEqual(delays, {"s": pins})
        update = BEFORE.replace(".D(s)", ".D(later)", 2)
        update += f"{DELAY} extra (.A(s), .X(later));"
        self.assertEqual(verify_buffers(BEFORE, update, ["s"], delays=delays), (4, 1))
        for wrong in (update.replace(".D(s)", ".D(later)"),
                      update.replace(".D(later)", ".D(s)", 1),
                      update.replace(DELAY, "sg13cmos5l_buf_4")):
            with self.assertRaises(ValueError):
                verify_buffers(BEFORE, wrong, ["s"], delays=delays)
        with self.assertRaises(ValueError):
            group_receivers(BEFORE, ["_79_/D"])

    def test_an_input_that_passes_is_left_alone_where_a_delay_cell_does_not_fit(self):
        def netlist(late, other):
            return "sg13cmos5l_buf_1 drv (.A(a), .X(n));\n" + "".join(
                f"sg13cmos5l_dfrbpq_1 _{i}_ (.D(n), .Q(q{i}));\n" for i in range(late)) + "".join(
                f"sg13cmos5l_inv_1 g{i} (.A(n), .Y(y{i}));\n" for i in range(other))
        for late, other, fits in ((1, 7, True), (1, 8, False), (8, 0, True), (9, 0, False)):
            text = netlist(late, other)
            groups = group_receivers(text, [f"_{i}_/D" for i in range(late)])
            self.assertEqual(with_room(text, groups, set()), groups if fits else {})
            self.assertEqual(with_room(text, groups, {"_0_/D"}), groups)

    def test_place_one_delay_near_two_inputs(self):
        script = """
source src/mimic_repair.tcl
set loads {{x/D 20 10 0} {y/D 60 40 0} {diode/A 50 50 1}}
puts [hold_branch $loads {x/D y/D}]
puts [llength [hold_branch $loads {unrelated/D}]]
puts [catch {hold_branch $loads {diode/A}}]
"""
        proc = subprocess.run(["tclsh"], input=script, capture_output=True, text=True,
                              check=True, cwd=Path(__file__).resolve().parents[2])
        self.assertEqual(proc.stdout.splitlines(), ["{x/D y/D} 40.0 25.0", "0", "1"])

    def split(self, pins, hold):
        """Run split_signal on a net that drives `pins`, (cell, port, kind) each.
        Small stand-ins answer for OpenROAD's database."""
        script = r"""
source src/mimic_repair.tcl
proc object {name fields} {
    proc $name {method args} [string map [list %N [list $name] %F [list $fields]] {
        if {$method eq "rename"} { set ::names(%N) [lindex $args 0]; return 1 }
        if {$method eq "getName" && [info exists ::names(%N)]} { return $::names(%N) }
        dict get %F $method
    }]
    return $name
}
proc insert_buffer {args} {
    puts "insert $args"
    foreach pin [dict get $args -load_pins] {
        if {[string first "\\" $pin] >= 0} { error "the timer cannot find $pin" }
    }
}
set dbu 1000
set terms {}
proc load_pin {n cell port kind way} {
    set ::names(inst$n) $cell
    object master$n [list getName $kind]
    object inst$n [list getMaster master$n getLocation [list [expr {1000*$n}] 0]]
    object mterm$n [list getName $port]
    lappend ::terms [object term$n [list getInst inst$n getIoType $way getMTerm mterm$n]]
}
load_pin 0 _1_ X sg13cmos5l_inv_1 OUTPUT
"""
        for n, (cell, port, kind) in enumerate(pins, 1):
            script += f"load_pin {n} {{{cell}}} {port} {kind} INPUT\n"
        script += f"set env(MIMIC_HOLD_PINS) {{{' '.join('{%s}' % p for p in hold)}}}\n"
        script += """
object net [list getName we getSigType SIGNAL getBTerms {} getWire w isSpecial 0 getITerms $terms]
if {[catch {split_signal net} why]} { puts "refused: $why" }
"""
        script += "".join(f"puts $names(inst{n})\n" for n in range(1, len(pins) + 1))
        return subprocess.run(["tclsh"], input=script, capture_output=True, text=True, check=True,
                              cwd=Path(__file__).resolve().parents[2]).stdout.splitlines()

    def test_delay_the_enable_of_a_clock_gate_under_its_lent_name(self):
        # The script lends a cell whose name has brackets a plain one. The check
        # then no longer saw the clock gate, and run 51938820320 stopped.
        word = r"u_core.g_sm\[1\].u_fifo.g_word\[6\]."
        plain = word.replace("\\", "")
        gate = (word + "u_gate", "GATE", "sg13cmos5l_lgcp_1")
        out = self.split([("_7_", "A", "sg13cmos5l_inv_1"), gate], [plain + "u_gate/GATE"])
        self.assertIn("sg13cmos5l_dlygate4sd3_1", out[1])
        self.assertIn("-load_pins mimic_repair_0/GATE ", out[1])
        self.assertEqual(out[2:], ["_7_", word + "u_gate"])
        # Without a short path it is an ordinary long wire.
        self.assertIn("sg13cmos5l_buf_4", self.split([gate], [])[1])
        # A latch may not wait for its enable, nor any cell for its clock.
        for port, kind in (("GATE", "sg13cmos5l_dlhrq_1"), ("CLK", "sg13cmos5l_lgcp_1")):
            out = self.split([(word + "u_x", port, kind)], [plain + "u_x/" + port])
            self.assertTrue(out[0].startswith("refused: not "), out)

    def test_retain_the_constraint(self):
        config = '{"meta":{"substituting_steps":{}},"CLOCK_PERIOD":25,"CLOCK_UNCERTAINTY":0.25}'
        data = configuration(config, ["s"], delays={"s": ["_80_/D"]})
        self.assertEqual(data["MIMIC_HOLD_PINS"], ["_80_/D"])
        self.assertEqual(data["CLOCK_PERIOD"], 25)
        self.assertEqual(data["CLOCK_UNCERTAINTY"], .25)


if __name__ == "__main__":
    unittest.main()
