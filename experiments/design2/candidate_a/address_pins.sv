`timescale 1ps/1ps
`default_nettype none
module bench;
    reg clk = 0, rst_n = 1;
    reg cs = 1, sck = 0, mosi = 0;
    reg [7:0] request = 8'h80;
    reg [1:0] a = 0, b = 0;
    wire [7:0] ui = {1'b0, a, b, mosi, sck, cs};
    wire [7:0] reply, drive, enable;
    `DUT dut(.clk(clk), .rst_n(rst_n), .ena(1'b1), .ui_in(ui), .uio_in(request),
             .uo_out(reply), .uio_out(drive), .uio_oe(enable));

    integer clocks = 0;
    task automatic tick;
        begin
            #10417 clk = 1;
            clocks = clocks + 1;
            #10417 clk = 0;
        end
    endtask

    task automatic write_spi(input integer n, input [39:0] command);
        integer i;
        begin
            if (command[n-1] != 1) $fatal(1, "not a write");
            cs = 0;
            repeat (8) tick();
            for (i = n-1; i >= 0; i = i-1) begin
                mosi = command[i];
                repeat (4) tick();
                sck = 1;
                repeat (4) tick();
                sck = 0;
            end
            cs = 1;
            mosi = 0;
            repeat (8) tick();
        end
    endtask

    reg [95:0] samples;
    integer phase, which, width, address, j, started;
    wire [1:0] sel = reply[5:4];
    wire [1:0] data = reply[1:0];
    task automatic sample;
        begin
            tick();
            if (^{ui, request, reply, drive, enable} === 1'bx || enable !== 0 ||
                {cs, sck, mosi} !== 3'b100 || sel == 3)
                $fatal(1, "unsafe bus at %0d", clocks);
            samples = {samples[91:0], sel, sel == 0 ? 2'b00 : data};
        end
    endtask

    initial begin
        rst_n = 0;
        repeat (96) tick();
        rst_n = 1;
        `include "setup.vh"
        repeat (24) tick();
        if (clocks != 32768) $fatal(1, "wanted the same start on all chips");
        for (phase = 0; phase < 24; phase = phase+1) begin
            if (phase != 0) begin
                sample();
                if (sel) $fatal(1, "late selection");
            end
            for (which = 1; which <= 6; which = which+1) begin
                width = which == 6 ? 8 : which;
                for (address = 0; address < 128; address = address+1) begin
                    started = clocks - 32768 + 1;
                    a = (address + phase + width) % 4;
                    b = (a + 1 + phase/8) % 4;
                    samples = 0;
                    request = address;
                    repeat (width) sample();
                    // Change to a different selected address as soon as
                    // the strobe goes high. Leave the two readings stable.
                    request = 128 + (address < 64 ? 84 : 42);
                    repeat (24-width) sample();
                    $display("BUS %0d %0d %0d %024h", started, address, {a,b}, samples);
                end
            end
        end
        $display("DONE %0d", clocks);
        $finish;
    end
endmodule
`default_nettype wire
