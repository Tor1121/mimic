`timescale 1ps/1ps
`default_nettype none
module saved_crc #(parameter integer HALF = 10417);
    reg clk = 0, rst_n = 1, cs = 1, sck = 0, mosi = 0, line = 0, watch = 0;
    wire ena = 1;
    wire [7:0] ui = {5'd0, mosi, sck, cs};
    wire [7:0] pads = {1'b0, line, 6'd0};
    wire [7:0] outputs, drive, enable;
    `include "connections.vh"
    integer transfers = 0, poll_start = 0, rises = 0, packets = 0;
    integer written = 0, fetched = 0, refresh = 0;
    always #HALF clk = !clk;

    // Watch every value change after reset takes effect. Inject an X for
    // just 100 ps in each control. Both controls end before a falling edge.
    wire bad_pin = ^{clk, rst_n, ena, ui, pads, outputs, drive, enable} === 1'bx;
    wire bad_state = ^saved === 1'bx;
    always @(bad_pin, watch) if (watch && bad_pin) $fatal(1, "unknown pin after rise %0d", rises);
    always @(bad_state, watch) if (watch && bad_state) $fatal(1, "unknown state after rise %0d", rises);
    initial begin
        repeat (150) @(posedge clk);
        #100;
        if ($test$plusargs("pin")) force outputs[3] = 1'bx;
        if ($test$plusargs("state")) force saved[0] = 1'bx;
        #100;
        release outputs[3];
        release saved[0];
    end

`ifdef RTL
    `define RAM chip.u_core.u_store.u_sram
`else
    `define RAM chip.\u_core.u_store.u_sram
`endif
    wire access = `RAM .A_MEN;
    wire reading = `RAM .A_REN;
    wire writing = `RAM .A_WEN;
    wire [9:0] addr = `RAM .A_ADDR;
    wire [15:0] data = `RAM .A_DIN;
    `undef RAM

    always @(posedge clk) begin
        rises = rises + 1;
        if (^{access, reading, writing} === 1'bx) $fatal(1, "unknown SRAM command");
        if (access) begin
            if (reading == writing || ^addr === 1'bx) $fatal(1, "bad SRAM command");
            if (writing) begin
                if (addr != written || ^data === 1'bx || (addr == 33 && data != 0))
                    $fatal(1, "unexpected write at %0d", addr);
                written = written + 1;
            end else begin
                // Even a fetch of last frame's data is an error here.
                if (addr >= written || addr != (fetched == 0 ? refresh : fetched - 1))
                    $fatal(1, "unexpected read at %0d with %0d words", addr, written);
                fetched = fetched + 1;
            end
        end
    end

    task automatic spi(input integer width, input [39:0] bits,
                       input [31:0] expected, input [31:0] mask);
        integer b;
        reg [31:0] reply;
        begin
            cs = 0;
            #100000;
            transfers = transfers + 1;
            reply = 0;
            for (b = width; b > 0; b = b - 1) begin
                mosi = bits[b-1];
                #100000;
                sck = 1;
                reply = {reply[30:0], outputs[3]};
                #100000;
                sck = 0;
            end
            #100000;
            cs = 1;
            #200000;
            if ((reply & mask) !== (expected & mask))
                $fatal(1, "SPI %0d returned %h expected %h under %h", transfers, reply, expected, mask);
        end
    endtask

    task automatic start_packet(input integer pointer);
        begin
            refresh = pointer;
            written = 0;
            fetched = 0;
        end
    endtask

    task automatic end_packet(input integer length, input integer good);
        begin
            if (written != 34 || fetched != 2 + (length+1)/2 ||
                transfers - poll_start != 7 + (length+1)/2)
                $fatal(1, "extra read, write or transfer");
            packets = packets + 1;
            $display("PACKET bytes=%0d ok=%0d poll=%0d writes=%0d reads=%0d",
                     length, good, transfers - poll_start, written, fetched);
        end
    endtask

    initial begin
        rst_n = 0;
        #1000 watch = 1;
        #1999000 rst_n = 1;
        repeat (10) @(posedge clk);
        #5000;
        `include "requests.vh"
        if (packets != 3 || !watch) $fatal(1, "incomplete run");
        $display("PASS saved bit rises=%0d transfers=%0d state=%0d", rises, transfers, $bits(saved));
        $finish;
    end
endmodule
`default_nettype wire
