// SPDX-License-Identifier: Apache-2.0
// Four-state package bench. The file contains the two SPI ports, reset
// and (negative controls only) a wire inversion mask. No reply vectors.
`timescale 1ps/1ps
`default_nettype none
module exchange;
    reg clk = 0, rst_n = 1;
    reg [2:0] left_spi = 1, right_spi = 1;
    wire [7:0] left, right, l_out, r_out, l_oe, r_oe;
    wire [5:0] drive = {right[2:0], left[2:0]};
    reg [5:0] fault = 0;
    wire [5:0] #2500 receive = drive ^ fault;

    `DUT sender(.clk(clk), .rst_n(rst_n), .ena(1'b1),
                .ui_in({5'b0, left_spi}), .uio_in({5'b0, receive[5:3]}),
                .uo_out(left), .uio_out(l_out), .uio_oe(l_oe));
    `DUT listener(.clk(clk), .rst_n(rst_n), .ena(1'b1),
                  .ui_in({5'b0, right_spi}), .uio_in({5'b0, receive[2:0]}),
                  .uo_out(right), .uio_out(r_out), .uio_oe(r_oe));

    integer stim, trace, n = 0;
    reg [12:0] command;
    initial begin
        stim = $fopen("stim.hex", "r");
        trace = $fopen("trace.hex", "w");
        if (!stim || !trace) $fatal(1, "cannot open stimulus or trace");
        while ($fscanf(stim, "%h", command) == 1) begin
            if (^command === 1'bx) $fatal(1, "bad stimulus at %0d", n);
            {rst_n, right_spi, left_spi} = command[6:0];
            // Three full periods in 62500 ps. Sample halfway through
            // each cycle after the outputs and the wires have settled.
            #(n % 3 == 1 ? 10416 : 10417) clk = 1;
            fault <= command[12:7];
            #(n % 3 == 0 ? 10416 : 10417) clk = 0;
            if (^{left, right, l_out, r_out, l_oe, r_oe, receive} === 1'bx)
                $fatal(1, "unknown package pin at %0d", n);
            if ({l_oe, r_oe, l_out, r_out, left[7:4], right[7:4]} !== 40'd0)
                $fatal(1, "contention or unassigned output at %0d", n);
            $fdisplay(trace, "%04h", {2'b0, right[3], left[3], receive, drive});
            n = n + 1;
        end
        $fclose(stim);
        $fclose(trace);
        $display("DONE %0d", n);
        $finish;
    end
endmodule
`default_nettype wire
