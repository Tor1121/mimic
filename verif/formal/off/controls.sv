// SPDX-License-Identifier: Apache-2.0
module controls;
    reg clk = 0, rst_n = 0, we = 0;
    reg [6:0] addr = 0;
    reg [31:0] data = 0;
    reg [15:0] pads = 0;
    wire [31:0] a, b;
    always #5 clk = ~clk;
    main_core old(clk,rst_n,addr,we,!we,data,a,pads,,,,,,,,);
    mimic_core dut(clk,rst_n,addr,we,!we,data,b,pads,,,,,,,,);

    task cycle(input wr, input [6:0] address, input [31:0] value);
        begin
            we = wr; addr = address; data = value;
            @(negedge clk);
            $display("rst_n=%b pads=%h we=%b addr=%h data=%h main=%h new=%h",
                     rst_n,pads,we,addr,data,a,b);
        end
    endtask

    initial begin
        cycle(0,0,0);
        rst_n = 1;
        pads = 1;
        cycle(1,'h6a,'h10);
        cycle(1,'h24,'h00c3); // JMP PIN, 3
        cycle(0,'h23,0);
        if (a !== 0 || b !== 3) $fatal(1,"bit 4 control");
        rst_n = 0;
        pads = 0;
        cycle(0,0,0);
        rst_n = 1;
        cycle(1,'h6a,'h40);
        cycle(1,'h10,'ha181); // MOV EXEC, X [1]
        cycle(0,0,0);
        cycle(1,0,1);
        cycle(0,'h2d,0);
        if (a[20:16] !== 5'd0 || b[20:16] !== 5'd1) $fatal(1,"bit 6 control");
        $finish;
    end
endmodule
