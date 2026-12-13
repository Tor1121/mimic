// SPDX-License-Identifier: Apache-2.0
// Check only pins, including host-visible register reads. A disabled SM
// executes forced instructions, so no program clock races the SPI master.
module host;
    reg clk = 0, rst_n = 0, cs = 1, sck = 0, mosi = 0;
    wire [7:0] out;
    always #5 clk = ~clk;
    tt_um_tor1121_mimic dut(.clk(clk), .rst_n(rst_n), .ena(1'b1),
        .ui_in({5'd0,mosi,sck,cs}), .uio_in(8'd0), .uo_out(out));

    task clocks(input integer n);
        repeat (n) @(negedge clk);
    endtask

    task reset_chip;
        begin
            cs = 1; sck = 0; mosi = 0;
            rst_n = 0; clocks(4); rst_n = 1; clocks(2);
        end
    endtask

    task send_byte(input [7:0] data, input integer last_high, output [7:0] answer);
        integer i;
        begin
            for (i = 7; i >= 0; i = i-1) begin
                mosi = data[i]; clocks(5);
                answer[i] = out[3];
                sck = 1; clocks(i == 0 ? last_high : 5); sck = 0;
            end
        end
    endtask

    reg [7:0] status_byte;
    reg [31:0] value;
    task transfer(input [7:0] command, input [31:0] data, input integer last_high);
        integer i;
        begin
            cs = 0;
            send_byte(command, last_high, status_byte);
            for (i = 0; i < 32; i = i+8)
                send_byte(data[i+:8], 5, value[i+:8]);
            clocks(5); cs = 1; clocks(8);
        end
    endtask

    task write_reg(input [6:0] addr, input [31:0] data);
        transfer({1'b1,addr}, data, 5);
    endtask

    task check_reg(input [6:0] addr, input [31:0] expected, input string label_text);
        begin
            transfer({1'b0,addr}, 0, 5);
            if (value !== expected)
                $fatal(1,"%s expected %h got %h",label_text,expected,value);
        end
    endtask

    task pages(input integer other_page);
        begin
            reset_chip; clocks(8);
            write_reg('h1b,0);
            write_reg('h1c,'he021); // page 0 starts with SET X,1
            write_reg('h1b,32*other_page);
            write_reg('h1c,'he022); // distinguish the page bit under test
            write_reg('h28,1<<29);  // PAGES
        end
    endtask

    initial begin
        reset_chip; clocks(8);
        write_reg('h25,(2<<20) | 12); // OUT pair on output-only pads
        write_reg('h28,1<<14);        // CODER, STUFF still zero
        write_reg('h24,'ha0eb);       // MOV OSR, ~NULL
        repeat (8) write_reg('h24,'h6001); // OUT PINS,1
        check_reg('h2c,'h00ffffff,"initial shifts");
        write_reg('h1a,7<<1);
        write_reg('h24,'h6001);       // stuff bit leaves OSR alone
        check_reg('h2c,'h00ffffff,"stuffing");

        pages(8);
        write_reg('h25,(3<<26) | (27<<5));
        write_reg('h24,'he008); // SET PINS,8 with only three mapped
        clocks(120);
        check_reg('h24,'he021,"SET page");

        pages(16);
        write_reg('h25,(5<<26) | (27<<5));
        write_reg('h24,'he010); // SET PINS,16 needs the fifth page bit
        clocks(120);
        check_reg('h24,'he022,"SET high bit");

        pages(2);
        write_reg('h21,1<<30); // optional side-set
        write_reg('h25,(2<<29) | (27<<10));
        write_reg('h24,'hf020); // SET X,0 SIDE 0, enable is not data
        clocks(120);
        check_reg('h24,'he021,"side page");

        // Beyond the specified SPI timing, but reachable at the pins.
        reset_chip; clocks(8);
        write_reg('h0c,16); // filter off, no previous read
        transfer(0,0,1);   // last command high lasts only one sample
        if (value !== 0) $fatal(1,"short high got %h",value);

        reset_chip;
        // CS low/high/low starting at the very first internal sample.
        // A phantom selection counts an extra rising edge before the byte.
        // Clean CS becomes active after the rise. The fall thus loads
        // zero (still in command, bitcnt zero) instead of shifting F0.
        cs = 0; sck = 1; clocks(1);
        cs = 1; clocks(1);
        cs = 0; clocks(4); sck = 0;
        send_byte(0,5,status_byte);
        if (status_byte !== 8'h00) $fatal(1,"early select got %h",status_byte);
        $display("PASS host");
        $finish;
    end
endmodule
