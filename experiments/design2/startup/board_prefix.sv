`timescale 1ps/1ps
`default_nettype none
module prefix;
    reg clk = 0, rst_n = 1, cs = 1, sck = 0, mosi = 0;
    integer mode, rises = 0, transfer = 0, samples = 0;
    wire ena = 1;
    wire [7:0] pads, outputs, drive, enable;
    wire [4:0] spare;
    wire [7:0] ui = {spare, mosi, sck, cs};
    `include "connections.vh"

    // The board peer first drives pad 6 after measuring the period.
    // In the separate fully driven run it is low even during reset.
    reg connected = 0;
    wire known = mode == 1 || mode == 3;
    assign (weak0, weak1) spare = known ? 5'b0 : 5'bz;
    assign (weak0, weak1) pads[0] = (mode == 2 || mode == 3) ? 1'b1 : mode == 1 ? 1'b0 : 1'bz;
    assign (weak0, weak1) pads[5:1] = known ? 5'b0 : 5'bz;
    assign (weak0, weak1) pads[7] = known ? 1'b0 : 1'bz;
    assign pads[6] = connected || mode == 3 ? 1'b0 : 1'bz;
    genvar k;
    generate for (k = 0; k < 8; k = k + 1) begin : loop
        assign pads[k] = enable[k] ? drive[k] : 1'bz;
    end endgenerate

    always #10417 clk = !clk;
    always @(posedge clk) rises = rises + 1;
    wire unknown = ^{ui, pads, outputs, drive, enable, saved} === 1'bx;
    reg watching = 0, first_wire = 1, first_sample = 1;
    always @(unknown, watching)
        if (watching && mode == 3 && unknown) $fatal(1, "unknown on driven run at %0t", $time);
    always @(outputs[3]) begin
        if (watching && first_wire && (^outputs[3] === 1'bx)) begin
            $display("WIRE %0d %0d %0t", transfer, rises, $time);
            first_wire = 0;
        end
    end
    initial #10416 watching = 1;

    task automatic spi(input integer seq, width, input [39:0] tx);
        integer j;
        reg [39:0] got;
        begin
            transfer = seq;
            got = 0;
            cs = 0;
            #500000;
            for (j = width - 1; j >= 0; j = j - 1) begin
                mosi = tx[j];
                #500000;
                sck = 1;
                got = {got[38:0], outputs[3]};
                samples = samples + 1;
                if (first_sample && (^outputs[3] === 1'bx)) begin
                    $display("SAMPLE %0d %0d %0d %0t", seq, width-j, rises, $time);
                    first_sample = 0;
                end
                #500000;
                sck = 0;
            end
            #500000;
            cs = 1;
            if (width == 24)
                $display("SPI %0d %0t %h %b", seq, $time, tx[23:0], got[23:0]);
            else
                $display("SPI %0d %0t %h %b", seq, $time, tx, got);
            #1000000;
        end
    endtask

    initial begin
        if (!$value$plusargs("mode=%d", mode)) $fatal(1, "missing mode");
        rst_n = 0;
        #2000000 rst_n = 1;
        repeat (10) @(posedge clk);
        @(posedge clk);
        if ($time != 2218821) $fatal(1, "wrong first transfer time");
        connected = 1;
        `include "commands.vh"
        if (first_wire != known || first_sample != known || transfer != 349 || samples != 12824)
            $fatal(1, "unexpected inputs or SPI count");
        $display("FINISH %0d %0t", rises, $time);
        $finish;
    end
endmodule
`default_nettype wire
