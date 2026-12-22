// SPDX-License-Identifier: Apache-2.0
// Deterministic, sampled digital test of the unconverted cut (before async2sync).
module replay;
    reg clk = 0, rst_n = 1, sw_setup, sw_go = 0;
    reg [6:0] sw_addr;
    reg [31:0] sw_data;
    reg [127:0] pins_val, pins_mask, dirs_val, dirs_mask;
    reg miso, dq_out_en;
    reg [2:0] dq_out;
    wire [15:0] raw_out, inv_out, core_out;
    wire [7:0] raw_oe, inv_oe, core_oe, uio_out, uio_oe, uo_out;
    wire meta, core_n, irq_pin, irq;
    integer i, test;
    reg [557:0] tape[0:`COUNT-1];
    pad_dut dut(
        .clk(clk), .rst_n(rst_n), .ui_in(8'd0), .uio_in(8'd0), .ena(1'b1),
        .pins_mask(pins_mask), .pins_val(pins_val), .dirs_mask(dirs_mask), .dirs_val(dirs_val),
        .sw_addr(sw_addr), .sw_data(sw_data), .sw_setup(sw_setup), .sw_go(sw_go),
        .dq_out(dq_out), .dq_out_en(dq_out_en), .miso(miso),
`ifdef EDITED
        .damage(test[3:0]),
`endif
        .other({`OTHER{1'b0}}), .raw_out(raw_out), .raw_oe(raw_oe),
        .inv_out(inv_out), .inv_oe(inv_oe), .core_out(core_out), .core_oe(core_oe),
        .uio_out(uio_out), .uio_oe(uio_oe), .uo_out(uo_out),
        .meta(meta), .core_n(core_n), .irq_pin(irq_pin), .irq(irq)
    );
    initial begin
        $readmemh("inputs.hex", tape);
        for (test = 0; test <= `LAST; test = test + 1) begin
            for (i = 0; i < `COUNT; i = i + 1) begin
                #1;
                {rst_n, sw_setup, sw_addr, sw_data, pins_mask, pins_val,
                 dirs_mask, dirs_val, miso, dq_out_en, dq_out} = tape[i];
                #1 clk = 1;
                // A sequenced write opens its latch after the setup clock.
                #1 sw_go = sw_setup;
                #1;
                $display("sample %0d %0d %h %h %h %h %h %h %h %h %h %h %h %h %h",
                         test, i, meta, core_n, raw_out, raw_oe, inv_out, inv_oe, core_out,
                         core_oe, irq_pin, irq, uio_out, uio_oe, uo_out);
                #1 clk = 0;
            end
        end
        $finish;
    end
endmodule
