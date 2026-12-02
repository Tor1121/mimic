`default_nettype none
`timescale 1ns / 1ps

/* Testbench shell for the whole chip, as Tiny Tapeout's flow expects it. The
   cocotb tests in test.py drive it through the pins only, so the same tests
   run on the gate-level netlist. */
module tb ();

  initial begin
    $dumpfile("tb.fst");
    $dumpvars(0, tb);
    #1;
  end

  reg clk;
  reg rst_n;
  reg ena;
  reg [7:0] ui_in;
  reg [7:0] uio_in;
  wire [7:0] uo_out;
  wire [7:0] uio_out;
  wire [7:0] uio_oe;
  // The gate-level netlist Tiny Tapeout builds for IHP has no power pins.

  tt_um_tor1121_mimic user_project (
      .ui_in  (ui_in),
      .uo_out (uo_out),
      .uio_in (uio_in),
      .uio_out(uio_out),
      .uio_oe (uio_oe),
      .ena    (ena),
      .clk    (clk),
      .rst_n  (rst_n)
  );

endmodule
