// Drive every chip input before the first rising edge. No pull devices.
`timescale 1ps/1ps
`default_nettype none
module receive_check;
    reg clk = 0, rst_n = 1;
    reg cs = 1, sck = 0, mosi = 0, line = 0, previous_pad = 0;
    wire [7:0] ui = {5'b0, mosi, sck, cs};
    wire [7:0] pads = {1'b0, line, 5'd0, previous_pad};
    wire [7:0] outputs, drive, enable;
    wire ena = 1;
    integer rises = 0;
    reg history = 0;
    `include "connections.vh"

    always #10417 clk = ~clk;
    always @(posedge clk) rises = rises + 1;

    // The SRAM has no reset pin. Prove that every read in this test is
    // of a word already written, including the SPI port's read-ahead.
    wire memory_on = chip.\u_core.u_store.u_sram .A_MEN;
    wire writing = chip.\u_core.u_store.u_sram .A_WEN;
    wire reading = chip.\u_core.u_store.u_sram .A_REN;
    wire [9:0] address = chip.\u_core.u_store.u_sram .A_ADDR;
    wire [15:0] data = chip.\u_core.u_store.u_sram .A_DIN;
    integer writes = 0;
    reg [1023:0] written = 0;
    always @(posedge clk) begin
        if (!history) begin
            if (^{memory_on, writing, reading} === 1'bx)
                $fatal(1, "unknown memory control");
            if (memory_on) begin
                if (^address === 1'bx || (reading && !written[address]))
                    $fatal(1, "uninitialized memory access at %d", address);
                if (writing) begin
                    if (^data === 1'bx || address != writes)
                        $fatal(1, "bad write %h at %d", data, address);
                    if (address == 33 && !data[14])
                        $fatal(1, "missing good CRC");
                    written[address] = 1;
                    writes = writes + 1;
                end
            end
        end
    end

    // Let the zero-delay library settle. Check both half clocks. A single
    // unknown in even a disabled output or a stored bit must fail the test.
    always @(clk) begin : check
        integer k;
        #1;
        if (rises > 0) begin
            if (history) begin
                if (pads[0] !== 1'bz || chip.\u_core.u_mrx.line !== 1'bx ||
                    chip.rst_ni !== (rises >= 98) ||
                    chip.\u_core.u_mrx.n0 !== (rises > 98 || (rises == 98 && !clk) ? 1'bx : 1'b0) ||
                    chip.\u_core.u_mrx.b[10] !== (rises >= 99 ? 1'bx : 1'b0) ||
                    chip.\u_core.u_mrx.prev !== (rises >= 100 ? 1'bx : 1'b0) ||
                    chip.\u_core.u_mrx.seen !== (rises >= 100 ? 1'bx : 1'b0))
                    $fatal(1, "floating-input chronology at rise %0d clock %b", rises, clk);
            end else begin
                if (^{clk, rst_n, ena, ui, pads} === 1'bx)
                    $fatal(1, "input at rise %0d clock %b", rises, clk);
                if (^{outputs, drive, enable} === 1'bx)
                    $fatal(1, "output at rise %0d clock %b", rises, clk);
                if (^saved === 1'bx) begin
                    for (k = 0; k < $bits(saved); k = k + 1)
                        if (saved[k] === 1'bx || saved[k] === 1'bz)
                            $display("unknown state bit %0d", k);
                    $fatal(1, "state at rise %0d clock %b", rises, clk);
                end
            end
            if (rises <= 2 || (rises >= 96 && rises <= 102))
                $display("edge %0d %b %0t pad=%b line=%b rst=%b n0=%b n1=%b prev=%b seen=%b frame=%b",
                    rises, clk, $time - 1, pads[0], chip.\u_core.u_mrx.line , chip.rst_ni,
                    chip.\u_core.u_mrx.n0 , chip.\u_core.u_mrx.b[10] , chip.\u_core.u_mrx.prev ,
                    chip.\u_core.u_mrx.seen , chip.\u_core.mrx_frame );
        end
    end

    // Negative controls are separate runs of the same compiled test.
    initial begin
        if ($test$plusargs("broken")) begin
            repeat (150) @(posedge clk);
            force chip.\u_core.u_mrx.seen = 1'bx;
        end
    end

    task automatic exchange(input integer width, input [39:0] bits,
                            input [31:0] expected);
        reg [31:0] reply;
        integer b;
        begin
            cs = 0;
            #100000;
            reply = 0;
            for (b = width-1; b >= 0; b = b-1) begin
                mosi = bits[b];
                #100000;
                sck = 1;
                reply = {reply[30:0], outputs[3]};
                #100000;
                sck = 0;
            end
            #100000;
            cs = 1;
            #200000;
            if (!bits[width-1] && reply !== expected)
                $fatal(1, "read %h at %0d got %h want %h", bits, rises, reply, expected);
        end
    endtask

    initial begin
        history = $test$plusargs("history");
        if (history) previous_pad = 1'bz;
        else if ($test$plusargs("high")) previous_pad = 1;
        rst_n = 0;
        #2000000;
        rst_n = 1;
        repeat (10) @(posedge clk);
        #5000;
        if (history) begin
            if (chip.\u_core.u_mrx.n0 !== 1'bx || chip.\u_core.u_mrx.seen !== 1'bx)
                $fatal(1, "missing floating-input witness");
            $display("CONTROL floating");
            $finish;
        end
        `include "traffic.vh"
        if (writes != 34) $fatal(1, "%d writes, expected 34", writes);
        $display("PASS 48 MHz store reception, pad0=%b, %0d rises, %0d bits", previous_pad, rises, $bits(saved));
        $finish;
    end
endmodule
