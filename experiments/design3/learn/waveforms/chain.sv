// SPDX-License-Identifier: Apache-2.0
// No memory peek, register shortcut, or output vector. Upload both
// packages separately, then cable the first to the second's host port.
`timescale 1ps/1ps
`default_nettype none
module train_link;
    reg clk = 0;
    reg rst_n = 1;
    reg attached = 0;
    reg [7:0] source = 1;
    reg [7:0] mask = 1;
    reg [2:0] triggers = 0;
    wire [7:0] a_pins, a_data, a_oe, b_pins, b_data, b_oe;
    wire [7:0] loopback = {triggers, a_data[4:0] & a_oe[4:0]};
    wire [5:0] #2500 cable = {a_data[4:0], a_pins[0]};
    wire [7:0] listener = mask ^ (attached ? {2'b0, cable} : 8'b0);
    `DUT first(.clk(clk),.rst_n(rst_n),.ena(1'b1),
               .ui_in(source),.uo_out(a_pins),.uio_in(loopback),
               .uio_out(a_data),.uio_oe(a_oe));
    `DUT second(.clk(clk),.rst_n(rst_n),.ena(1'b1),
                .ui_in(listener),.uo_out(b_pins),.uio_in(8'b0),
                .uio_out(b_data),.uio_oe(b_oe));

    integer stim, trace, n = 0;
    reg [31:0] input_word;
    reg [7:0] seen;
    initial begin
        stim = $fopen("stim.hex", "r");
        trace = $fopen("trace", "w");
        if (!stim || !trace) $fatal(1, "link files");
        while ($fscanf(stim, "%h", input_word)==1) begin
            if (^input_word === 1'bx || input_word[31:26] || input_word[4:0])
                $fatal(1, "bad command %0d", n);
            {attached, rst_n, mask, source, triggers} = input_word[25:5];
            #(n % 3 == 1 ? 10416 : 10417);
            seen = listener;
            if (attached && (mask>63 || {a_oe, b_oe} !== 16'h1f00))
                $fatal(1, "wrong directions %0d", n);
            clk = 1;
            #(n % 3 == 0 ? 10416 : 10417);
            clk = 0;
            if (^{a_data, a_oe, a_pins, seen, b_data, b_oe, b_pins} === 1'bx)
                $fatal(1, "unknown on link at %0d", n);
            $fdisplay(trace,"%06h %02h %06h",{a_oe,a_pins,a_data},seen,{b_oe,b_pins,b_data});
            n = n+1;
        end
        $fdisplay(trace,"DONE %0d",n);
        $fclose(stim);
        $fclose(trace);
        $finish;
    end
endmodule
`default_nettype wire
