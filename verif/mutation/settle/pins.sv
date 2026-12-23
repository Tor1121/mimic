// SPDX-License-Identifier: Apache-2.0
// Four machines, package pins only. All SPI transfers use mode 0.
`timescale 1ns/1ps
`default_nettype none
module pins;
    reg clk = 0, rst_n = 0, cs = 1, sck = 0, mosi = 0, rx = 0;
    wire [7:0] out;
    always #10 clk = ~clk;
    tt_um_tor1121_mimic dut(.clk(clk), .rst_n(rst_n), .ena(1'b1),
        .ui_in({5'd0,mosi,sck,cs}), .uio_in({1'b0,rx,6'd0}), .uo_out(out));

    integer id, rate, length, j;
    reg [127:0] samples;
    reg [31:0] reply;
    reg want;

    task automatic clocks(input integer n);
        repeat(n) @(negedge clk);
    endtask

    task automatic spi(input [7:0] cmd, input [31:0] data);
        integer i, b;
        reg [39:0] bits;
        begin
            bits = {data,cmd};
            cs = 0;
            for (i=0; i<40; i=i+8)
                for (b=7; b>=0; b=b-1) begin
                    mosi = bits[i+b];
                    clocks(5);
                    if (i) reply[i+b-8] = out[3];
                    sck = 1;
                    clocks(5);
                    sck = 0;
                end
            clocks(5); cs = 1; clocks(8);
        end
    endtask

    task automatic write_word(input [6:0] addr, input [31:0] data);
        spi({1'b1,addr},data);
    endtask

    task automatic check(input string channel, input [31:0] actual, expected);
        if (actual !== expected) begin
            if ((^actual === 1'bx) || (^expected === 1'bx))
                $fatal(1,"unknown value");
            $fatal(1,"DIFF %0d %s %08x %08x",id,channel,expected,actual);
        end
    endtask

    task automatic read_word(input [6:0] addr, input [31:0] expected);
        begin
            spi({1'b0,addr},0);
            check($sformatf("MISO-%02x",addr),reply,expected);
        end
    endtask

    task automatic latch_check(input [6:0] addr);
        begin
            write_word(addr,8'h53);
            // A different destination must not clobber this word.
            write_word('h1a,0);
            read_word(addr,'h53);
        end
    endtask

    task automatic force0(input [15:0] word);
        write_word('h24,word);
    endtask

    task automatic pull(input [31:0] data);
        begin
            write_word('h26,data);
            force0('h80a0);
        end
    endtask

    // The last pair of samples enters the receiver two rising edges
    // after the first sample of the pair. MOV mirrors FRAME one edge later.
    task automatic frame;
        begin
            if (!$value$plusargs("rate=%d",rate) || !$value$plusargs("bits=%b",samples)
                || !$value$plusargs("n=%d",length) || !$value$plusargs("want=%b",want))
                $fatal(1,"missing line stimulus");
            write_word('h69,rate);
            write_word('h1a,'h5a0); // MANCH, PAIR_EN, pad 6
            write_word('h25,(27<<15)|(1<<20)|12);
            write_word('h21,0); // wrap at 0
            write_word('h0f,'h100);
            write_word('h10,'ha000); // MOV PINS,PINS
            write_word(0,1);
            for (j=length-1; j>0; j=j-2) begin
                #2 rx = samples[j];
                @(posedge clk); #2 rx = samples[j-1];
                @(negedge clk);
            end
            clocks(3);
            check("GPIO12",out[4],want);
        end
    endtask

    initial begin
        if (!$value$plusargs("id=%d",id)) $fatal(1,"missing id");
        clocks(4); rst_n = 1; clocks(10);
        case(id)
            17,93,94: begin
                write_word('h1a,'h5a0);
                write_word('h28,1<<14); // coded one-bit IN
                if (id == 93) begin
                    // Seven alternating midpoints, SFD, then a one.
                    // Do not take the pending bit until long after the frame.
                    repeat(6) begin rx = ~rx; clocks(4); end
                    rx = 1; clocks(2);
                    repeat(2) begin rx = 0; clocks(2); rx = 1; clocks(2); end
                    clocks(24);
                end
                force0('h4001);
                read_word('h21,id==93 ? 'h1f000 : 'h8001f000);
            end
            24,25: latch_check(6);
            28,29: latch_check('h11);
            32,33: latch_check('h12);
            36,37: latch_check('h13);
            40,41: latch_check('h60);
            44,45: latch_check('h67);
            46: begin
                write_word('h1a,'h20); // pair enabled without MANCH
                write_word('h69,2);
                read_word('h69,2);
            end
            77,80,82: begin
                write_word('h6a,1);
                write_word('h21,'hfe0000);
                write_word('h6a,id==82 ? 1 : 0);
                read_word('h21,id==82 ? 'hfe0000 : 0);
            end
            223,224,226,227: begin
                force0('he023); // SET X,3
                if (id==223) write_word('h6a,2);
                force0(id>=226 ? 'ha051 : 'ha059); // MOV Y, reverse or combined X
                read_word('h2a,id==223 ? 'h3fffffff : id==224 ? 3 : 'hc0000000);
            end
            249,278: begin
                write_word('h25,(1<<26)|(14<<5)|(2<<20)|12);
                force0('he001); // sentinel above the pair
                write_word('h1a,1<<10);
                write_word('h28,1<<14);
                if (id==249) begin
                    write_word('h6a,1);
                    write_word('h21,(2<<19)|(1<<18)); // suppress both halves
                end
                force0('h6001);
                write_word(0,1);
                read_word(7,id==249 ? 'h4000 : 'h6000);
            end
            276,277: begin
                write_word('h25,(1<<26)|(12<<5)|(1<<20));
                if (id==276) begin
                    pull(1); force0('h6001);
                end else force0('he001);
                read_word(7,id==276 ? 1 : 'h1000);
            end
            283,285,286,299,301: begin
                write_word('h25,4<<20);
                write_word('h22,0); // left shift
                write_word('h6a,1);
                write_word('h21,((id==301 ? 5 : 1)<<19)|(1<<18));
                pull('ha0000002);
                force0('h6004);
                read_word(7,id==301 ? 0 : 10);
            end
            304,305,306,307,308: begin
                write_word('h25,(2<<20)|12);
                write_word('h28,1<<14);
                write_word('h6a,1);
                write_word('h21,((id==306 || id==307 ? 2 : 1)<<19)|(1<<18));
                force0('h6001); // level zero, complementary bit one
                read_word(7,id==306 || id==307 ? 0 : 'h2000);
            end
            328: begin
                write_word('h6a,1);
                write_word('h25,1<<26);
                write_word('h21,1<<17);
                force0('he001);
                write_word('h21,0);
                force0('he000);
                write_word('h21,1<<17);
                read_word(7,0);
            end
            348: begin
                // Deliberate live mode switch, outside the usage guidance.
                // Legacy IRQ WAIT 1 has not saved an index. With flag 0
                // clear the first measured poll releases, then PC advances.
                write_word('h0f,'h100);
                write_word('h10,'hc021);
                write_word('h10,1);
                write_word(0,1);
                read_word(4,2);
                write_word('h6a,'h40);
                read_word('h23,1);
            end
            398: begin write_word('h6b,1); read_word('h6b,1); end
            413: read_word('h6b,0);
            default: frame();
        endcase
        $display("PASS %0d",id);
        $finish;
    end
endmodule
`default_nettype wire
