// A 48 MHz clock on the board and the setting inside the receiver
// are separate. Check the register through the core host bus only.
`timescale 1ns/1ps
`default_nettype none
module clock_check;
    reg clk = 0, rst_n = 1, we = 0, re = 0;
    reg [6:0] addr = 0;
    reg [31:0] data = 0;
    wire [31:0] result;
    always #10.417 clk = !clk;
    mimic_core #(.N_SM(4), .LATCH(`STORAGE)) chip(
        .clk(clk), .rst_n(rst_n), .h_addr(addr), .h_we(we), .h_re(re),
        .h_wdata(data), .h_rdata(result), .pads_in(16'h0000));

    // Literal addresses deliberately do not come from the DUT header.
    localparam [6:0] CODER = 7'h1a, MATCH_B = 7'h67, RATE = 7'h69;
    task automatic write_word(input [6:0] a, input [31:0] w);
        begin
            @(negedge clk);
            addr = a;
            data = w;
            we = 1;
            @(negedge clk);
            we = 0;
            data = ~w;
            repeat (4) @(negedge clk);
        end
    endtask
    task automatic check_word(input [6:0] a, input [31:0] expected);
        begin
            @(negedge clk);
            addr = a;
            re = 1;
            #1;
            if (result !== expected)
                $fatal(1, "read %h gave %h, expected %h", a, result, expected);
            @(negedge clk);
            re = 0;
        end
    endtask

    initial begin
        #1 rst_n = 0;
        repeat (3) @(posedge clk);
        @(negedge clk);
        rst_n = 1;
        check_word(RATE, 0);
        write_word(RATE, 2);
        check_word(RATE, 2);
        write_word(MATCH_B, 32'ha531_c01d);
        check_word(RATE, 2);

        // Either bit alone leaves the receiver off. Both turn it on.
        write_word(CODER, 12'h020);
        check_word(CODER, 12'h020);
        write_word(RATE, 32'hffff_fffe);
        check_word(RATE, 0);
        write_word(CODER, 12'h400);
        check_word(CODER, 12'h400);
        write_word(RATE, 3);
        check_word(RATE, 1);
        write_word(CODER, 12'h420);
        check_word(CODER, 12'h420);
        write_word(RATE, 2);
        check_word(RATE, 1);
        write_word(RATE, 0);
        check_word(RATE, 1);
        write_word(CODER, 0);
        write_word(RATE, 2);
        check_word(RATE, 2);
        check_word(MATCH_B, 32'ha531_c01d);
        $display("PASS clock writes with all four receiver enable combinations");
        $finish;
    end
endmodule
