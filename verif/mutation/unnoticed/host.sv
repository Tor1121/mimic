// SPDX-License-Identifier: Apache-2.0
// Only the external pins are driven or sampled. SM0 stays disabled so
// forced instructions and SM_INSTR reads use a stationary PC.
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
            rst_n = 0; clocks(4);
            rst_n = 1; clocks(2); // top-level reset synchronizer
        end
    endtask

    task spi_byte(input [7:0] data, output [7:0] reply);
        integer i;
        for (i = 7; i >= 0; i = i-1) begin
            mosi = data[i]; clocks(5);
            reply[i] = out[3];
            sck = 1; clocks(5); sck = 0;
        end
    endtask

    reg [7:0] status;
    reg [31:0] value;
    task transfer(input [7:0] command, input [31:0] data);
        integer i;
        begin
            cs = 0;
            spi_byte(command, status);
            for (i = 0; i < 32; i = i+8)
                spi_byte(data[i+:8], value[i+:8]);
            clocks(5); cs = 1; clocks(8);
        end
    endtask

    task page(input [4:0] number, input [15:0] marker);
        begin
            transfer(8'h9b, 32*number); // STORE_PTR
            transfer(8'h9c, marker);    // STORE_DATA
        end
    endtask

    initial begin
        reset_chip; clocks(8);
        page(8, 16'he028); // SET X,8
        page(9, 16'he029);
        page(1, 16'he021);
        transfer(8'ha8, 1<<29); // EXTCTRL.PAGES
        transfer(8'ha5, (4<<26) | (27<<5));
        transfer(8'ha4, 16'he008); // SET PINS,8
        clocks(120);
        transfer(8'h24, 0);
        if (value !== 32'he028) $fatal(1,"page setup got %h", value);

        transfer(8'ha5, (3<<26) | (27<<5));
        transfer(8'ha4, 16'he001); // change low bits, preserve bit 3
        clocks(120);
        transfer(8'h24, 0);
        if (value !== 32'he029) $fatal(1,"page retention expected 0000e029 got %h", value);
        $display("PASS page retention %h", value);

        // Outside mode 0 timing. Present CS low and SCK high together
        // on the first active sample, then observe the shifted status.
        reset_chip;
        cs = 0; sck = 1; clocks(5);
        sck = 0;
        spi_byte(0, status);
        if (status !== 8'he0) $fatal(1,"startup SCK expected e0 got %h", status);
        $display("PASS startup SCK %h", status);
        $finish;
    end
endmodule
