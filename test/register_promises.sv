// SPDX-License-Identifier: Apache-2.0
// Whole package, mode 0 SPI. Run via sw/tests/test_register_claims.py.
`timescale 1ns/1ps
module register_promises;
    reg clk = 0, rst_n = 1;
    reg [7:0] ui = 1, pads = 0;
    wire [7:0] out, data, oe;
    tt_um_tor1121_mimic dut(ui, out, pads, data, oe, 1'b1, clk, rst_n);
    always #10 clk = ~clk;

    task automatic clocks(input integer n);
        repeat(n) @(negedge clk);
    endtask
    task automatic reset;
        rst_n = 0;
        clocks(6);
        rst_n = 1;
        clocks(6);
    endtask

    reg [31:0] result;
    reg [7:0] status;
    task automatic transfer(input [7:0] cmd, input [31:0] word,
                            input integer size, input integer gap);
        integer i, k, half;
        begin
            half = cmd[7] ? 3 : 4;
            ui = 0;
            result = 0;
            for (i = -8; i < size; i = i + 1) begin
                k = i ^ 7;
                ui[2] = i < 0 ? cmd[-1-i] : word[k];
                clocks(half);
                if (i < 0) status[-1-i] = out[3];
                else result[k] = out[3];
                ui[1] = 1;
                clocks(half);
                ui[1] = 0;
            end
            clocks(half);
            ui = 1;
            clocks(gap);
        end
    endtask
    task automatic wr(input [6:0] a, input [31:0] v);
        transfer({1'b1,a}, v, a == 'h10 ? 16 : 32, 4);
    endtask
    task automatic check(input [6:0] a, input [31:0] expected);
        begin
            transfer({1'b0,a}, 0, 32, 4);
            if (result !== expected)
                $fatal(1,"read %h expected %h got %h",a,expected,result);
        end
    endtask

    task automatic quad(input bit writing, input bit fast);
        integer j, h;
        reg [7:0] command;
        begin
            h = writing ? (fast ? 2 : 3) : 4;
            command = writing ? 'ha6 : 'h27;
            ui=0;
            for(j=7;j>=0;j=j-1) begin
                ui[2]=command[j];
                clocks(h);
                if(out[2:0] !== 7) $fatal(1,"pads lost in command");
                ui[1]=1;
                clocks(h);
                ui[1]=0;
            end
            for(j=0;j<2;j=j+1) begin
                ui[5:2]=j ? 5 : 10;
                clocks(h);
                if(writing && out[2:0] !== 7) $fatal(1,"pads lost in write");
                if(!writing && out[3:0] !== ui[5:2]) $fatal(1,"read nibble");
                ui[1]=1;
                clocks(h);
                ui[1]=0;
            end
            clocks(h);
            ui=1;
            repeat(fast ? 2 : 3) begin
                if(!writing && out[2:0] === 7) $fatal(1,"pads released early");
                clocks(1);
            end
            if(out[2:0] !== 7) $fatal(1,"pads released late");
            clocks(4);
        end
    endtask

    integer i;
    reg [255:0] scenario;
    initial begin
        if (!$value$plusargs("case=%s",scenario)) $fatal;
        reset();
        case (scenario)
        "timeouts": begin
            // SET high, WAIT on grounded GPIO, vector to SET low.
            wr('h10,'he001);
            wr('h10,'h2080);
            wr('h10,'he000);
            wr('h10,3);
            wr('h25,(1<<26) | (12<<5));
            wr('h35,(1<<26) | (13<<5));
            wr('h28,'h50000);
            wr('h38,'h40050000);
            wr('h3e,0);
            fork
                wr(0,3);
                begin
                    wait(out[5:4] === 3);
                    clocks(1);
                    for (i=0;i<4;i=i+1) begin
                        if (out[5:4] !== (i<2 ? 3 : i==2 ? 1 : 0)) $fatal(1,"watchdog trace");
                        $display("timeout exact/log %b",out[5:4]);
                        clocks(1);
                    end
                end
            join
            check(2,'h30000000);
            check(10,'h30f0);
            wr(2,'h10000000);
            check(2,'h20000000);
        end
        "gap": begin
            transfer('h8b,'h1234,32,2);
            check('h0e,'h4d494d43);
            check('h0b,'h1234);
        end
        "receiver": begin
            // Identical coded IN on two machines with no Manchester edges.
            wr('h1a,'h420);
            wr('h28,'h4000);
            wr('h38,'h4000);
            pads = 1;
            wr('h24,'h4001);
            wr('h34,'h4001);
            check('h2d,'h0a002000);
            check('h3d,'h2001);
            check('h3b,'h80000000);
        end
        "bank": begin
            check('h66,0);
            wr('h1c,'h1234);
            wr('h66,1);
            wr('h1b,0);
            wr('h1c,'habcd);
            reset();
            // A reset keeps RAM. Re-point before the first read.
            wr('h1b,0);
            check('h1c,'h1234);
            wr('h1b,0);
            wr('h66,1);
            check('h1c,'habcd);
            wr('h66,'h10);
            check('h66,1);
            wr('h1f,'hc0000000);
            wr('h1e,'h88000000);
            wr('h66,15);
            check('h66,9);
            check('h1e,'h88000009);
            wr('h1e,0);
            wr('h1f,0);
            wr('h66,15);
            check('h66,15);
        end
        "modes": begin
            check('h6a,0);
            check('h69,0);
            check('h63,0);
            check('h64,0);
            check('h0f,'hf00);
            check('h60,0);
            check('h67,0);
            for (i=0;i<4;i=i+1) check('h28+16*i,0);
            wr('h28,'h20000000);
            check('h28,0);
            wr('h6a,-1);
            check('h6a,'hdf);
            wr('h69,3);
            check('h69,1);
            wr('h69,6);
            check('h69,0);
            wr('h69,2);
            wr('h1a,'h420);
            wr('h69,0);
            check('h69,2);
        end
        "streams": begin
            wr('h1e,'h88010000);
            check('h1e,'h08010000);
            wr('h1e,'h80000000);
            check('h1e,0);
            wr('h1f,'h84000000);
            check('h1f,0);
            wr('h1f,'hcc000000);
            check('h1f,'hc8000000);
            wr('h1f,0);
            check('h1f,0);
            check(3,0);
        end
        "crc": begin
            // Both machines raise EN together, requesting different banks.
            wr('h10,'he001);
            wr('h10,1);
            wr('hf,'h200);
            wr('h10,'he005);
            wr('h25,(3<<26) | (24<<5));
            wr('h35,(3<<26) | (24<<5));
            wr('h28,'h1000);
            wr('h38,'h1000);
            wr('h61,'h80000001);
            wr('h62,'h12345678);
            wr('h18,'h405);
            wr(0,3);
            wr(0,0);
            check('h18,'h10405);
            check('h19,'h80000001);
            wr('h34,'he000);
            wr('h34,'h4061); // IN NULL,1 from the non-owner
            check('h18,'h10405);
            check('h19,'h80000001);
            wr('h63,2);
            check('h63,0);
            wr('h24,'he000);
            wr('h63,2);
            wr('h34,'he005);
            wr('h63,0);
            check('h63,'h50002);
            check('h64,'h12345678);
            wr('h34,'he000);
            wr('h63,0);
            check('h64,0);
        end
        "link": begin
            // SM0 waits, pushes 17, then stops. SM1 has TXLINK.
            wr(6,1);
            wr('h10,'h2080);
            wr('h10,'h8020);
            wr('h10,2);
            wr('h24,'he031);
            wr('h24,'ha0c1);
            wr('h38,'h800);
            wr(0,1);
            // Last SCK rises at 237. WAIT sees GPIO at 240,
            // PUSH at 241, link and host both want TX1 at 242.
            fork
                wr('h36,23);
                begin clocks(239); pads=1; end
            join
            check(3,'h200);
            wr('h34,'h80a0);
            check('h3c,23);
            wr('h34,'h80a0);
            check('h3c,17);
        end
        "match": begin
            wr('h60,'h10001);
            wr('h67,'h10001);
            wr('h25,(1<<26) | (12<<5) | (26<<15));
            wr('h35,(1<<26) | (13<<5) | (30<<15));
            wr('h10,'h20a0); // WAIT 1 PIN 0
            wr('h10,'he001);
            wr('h10,'h2020);
            wr('h10,'he000);
            wr('h10,0);
            wr(0,3);
            for (i=0;i<4;i=i+1) begin
                wr(0,0);
                wr(6,i & 1);
                wr('h6a,(i>>1)<<4);
                wr(0,3);
                pads=1;
                clocks(1);
                repeat(4-2*(i&1)+(i>>1)) begin
                    if(out[5:4] !== 0) $fatal(1,"early match %d",i);
                    clocks(1);
                end
                if(out[5:4] !== 3) $fatal(1,"late match %d",i);
                pads=0;
                clocks(12);
            end
        end
        "lookup": begin
            wr('h1b,1023);
            wr('h1c,'hcafe);
            wr('h1f,'hc0000000);
            wr('h25,(1<<26) | (12<<5));
            wr('h10,'ha0cb); // MOV ISR,!NULL
            wr('h10,'he001);
            wr('h10,'h8020);
            wr('h10,'h80a0);
            wr('h10,'he000);
            wr('h10,5);
            fork
                wr(0,1);
                begin
                    wait(out[4] === 1);
                    clocks(1);
                    repeat(6) begin
                        if(out[4] !== 1) $fatal(1,"early answer");
                        clocks(1);
                    end
                    if(out[4] !== 0) $fatal(1,"late answer");
                end
            join
            check('h2c,'hcafecafe);
            wr('h1b,1023);
            check('h1c,'hcafe);
        end
        "page": begin
            // Host requests page 1 on the same edge as SET requests
            // page 0. The two pages set different values of X.
            wr(6,1);
            wr('h1c,'he027);
            wr('h1c,1);
            wr('h1b,32);
            wr('h1c,'he035);
            wr('h1c,1);
            wr('h10,'h2080);
            wr('h10,'he000);
            wr('h10,2);
            wr('h25,(5<<26) | (27<<5));
            wr('h28,'h20000000);
            wr(0,1);
            fork
                wr('h1d,1);
                begin clocks(240); pads=1; end
            join
            check('h1d,1);
            check('h29,21);
            check('h1d,0);
        end
        "flush": begin
            // PUSH on the edge the join changes. The old TX and
            // the new RX word are both discarded, without an error.
            wr(6,1);
            wr('h10,'h2080);
            wr('h10,'h8020);
            wr('h10,2);
            wr('h26,1);
            wr(0,1);
            fork
                wr('h22,'h800c0000);
                begin clocks(241); pads=1; end
            join
            check(3,0);
            check(2,0);
            check('h23,2);
        end
        "edge": begin
            // With bypass an external edge on IN_BASE=1 reloads
            // INT=8 to 3. A simultaneous divider restart wins.
            wr(6,2);
            wr('h10,'he001);
            wr('h10,'he000);
            wr('h10,0);
            wr('h20,8<<16);
            wr('h25,(1<<26) | (12<<5) | (1<<15));
            wr('h28,'h2000);
            fork
                wr(0,'h101);
                begin
                    clocks(241);
                    pads=2;
                    clocks(2);
                    if(out[4] !== 1) $fatal(1,"restart lost");
                    pads=0;
                    clocks(1);
                    repeat(4) begin
                        if(out[4] !== 1) $fatal(1,"edge early");
                        clocks(1);
                    end
                    if(out[4] !== 0) $fatal(1,"edge late");
                end
            join
        end
        "narrow": begin
            wr('h28,'h100);
            transfer('ha6,'ha5,8,4);
            wr('h24,'h80a0);
            check('h2c,'ha5a5a5a5);
            wr('h28,'h200);
            transfer('ha6,'h1234,16,4);
            wr('h24,'h80a0);
            check('h2c,'h12341234);
            wr('h28,0);
            wr('h26,'habcdef01);
            wr('h24,'h80a0);
            wr('h24,'ha0c7);
            wr('h24,'h8020);
            wr('h28,'h600);
            transfer('h27,0,16,4);
            if(result !== 'habcd || status !== 'hf1) $fatal(1,"top or status");
        end
        "quad": begin
            wr('h28,'h100);
            wr('h11,'h700);
            for (i=0;i<2;i=i+1) begin
                wr(12,12+16*i);
                quad(1,i);
                wr('h24,'h80a0);
                check('h2c,'ha5a5a5a5);
                wr('h24,'ha0c7);
                wr('h24,'h8020);
                quad(0,i);
                check(3,0);
            end
        end
        "old_map": begin
            wr(6,1);
            wr('h10,'h2080);
            wr('h10,'he001);
            wr('h10,'he001);
            wr('h10,3);
            wr('h25,(1<<26) | (12<<5));
            wr(0,1);
            fork
                wr('h25,(1<<26) | (13<<5));
                begin
                    clocks(241);
                    pads=1;
                    clocks(2);
                    if(out[5:4] !== 1) $fatal(1,"wrong map on change");
                    clocks(1);
                    if(out[5:4] !== 3) $fatal(1,"wrong map after change");
                end
            join
        end
        "self": begin
            wr(6,1);
            wr('h10,'he001);
            wr('h10,'he000);
            wr('h10,0);
            wr('h20,8<<16);
            wr('h25,(1<<26) | (12<<5));
            wr('h12,1);
            if(oe[0] !== 1) $fatal(1,"OE inversion");
            wr('h28,'h2000);
            fork
                wr(0,'h101);
                begin
                    wait(out[4] === 1);
                    clocks(1);
                    pads=1;
                    repeat(8) begin
                        if(out[4] !== 1) $fatal(1,"self-driven edge");
                        clocks(1);
                    end
                    if(out[4] !== 0) $fatal(1,"missing tick");
                end
            join
        end
        "reset_store": begin
            wr('h1c,'hbeef);
            reset();
            check('h1b,0);
            check('h1c,0); // reset read-ahead latch, see audit
            wr('h1b,0);
            check('h1c,'hbeef);
        end
        "collision": begin
            // Move a harmless IRQ_FORCE write across all three stages
            // between PUSH and PULL. Only two need the register bus.
            wr(6,1);
            wr('h1c,'h1234);
            wr('h1f,'hc0000000);
            wr('h25,(1<<26) | (12<<5));
            wr('h10,'h2080);
            wr('h10,'he001);
            wr('h10,'h8020);
            wr('h10,'h80a0);
            wr('h10,'he000);
            wr('h10,5);
            wr(0,1);
            for(i=0;i<3;i=i+1) begin
                wr('h24,0);
                fork
                    wr(5,0);
                    begin
                        clocks(238-i);
                        pads=1;
                        clocks(2);
                        pads=0;
                        repeat(i==1 ? 6 : 7) begin
                            if(out[4] !== 1) $fatal(1,"early stage %d",i);
                            clocks(1);
                        end
                        if(out[4] !== 0) $fatal(1,"late stage %d",i);
                    end
                join
                check('h2c,'h12341234);
            end
        end
        "link_flush": begin
            // A change of join on the destination should defer the
            // transfer, so the source word survives the flush.
            wr(6,1);
            wr('h10,'h2080);
            wr('h10,'h8020);
            wr('h10,2);
            wr('h24,'he031);
            wr('h24,'ha0c1);
            wr('h38,'h800);
            wr(0,1);
            fork
                wr('h32,'h400c0000);
                begin clocks(240); pads=1; end
            join
            check(3,'h100);
            wr('h34,'h80a0);
            check('h3c,17);
        end
        "page_time": begin
            // MOV raises pad 12. SET asks a divider period later.
            // The new page starts with MOV driving pad 12 low.
            for(i=1;i<=3;i=i+2) begin
                reset();
                wr('h1c,'ha003);
                wr('h1c,1);
                wr('h10,'ha00b);
                wr('h10,'he000);
                wr('h25,(5<<26) | (1<<20) | (27<<5) | 12);
                wr('h28,'h20000000);
                wr('h20,i<<16);
                fork
                    wr(0,'h101);
                    begin
                        wait(out[4] === 1);
                        clocks(1);
                        repeat(i+(i==1 ? 100 : 102)) begin
                            if(out[4] !== 1) $fatal(1,"early page %d",i);
                            clocks(1);
                        end
                        if(out[4] !== 0) $fatal(1,"late page %d",i);
                    end
                join
            end
        end
        "host_gap": begin
            // A host configuration write has to wait when its last
            // bit meets a page word. Sweep all three offsets.
            wr('h1c,'he000);
            wr('h25,(5<<26) | (27<<5));
            wr('h28,'h20000000);
            wr('h10,'he000);
            wr(0,1);
            for(i=0;i<6;i=i+1) begin
                clocks(i+1);
                wr('h30,(3+i)<<16);
                check('h30,(3+i)<<16);
            end
        end
        "source_flush": begin
            wr(6,1);
            wr('h10,'h2080);
            wr('h10,'h8020);
            wr('h10,2);
            wr('h38,'h800);
            wr(0,1);
            fork
                wr('h22,'h800c0000);
                begin clocks(240); pads=1; end
            join
            check(3,0);
            check(2,0);
        end
        "stream_flush", "lookup_flush": begin
            wr(6,1);
            wr('h1c,'h1234);
            wr('h10,'h2080);
            wr('h10,'h80a0);
            wr('h10,2);
            for(i=0;i<4;i=i+1) wr('h26,i);
            if(scenario=="stream_flush") wr('h1e,'h80010000);
            else begin
                wr('h1f,'hc0000000);
                wr('h24,'h8020);
            end
            wr(0,1);
            // PULL makes room at 242. Delivery and flush meet at 243.
            fork
                wr('h22,'h400c0000);
                begin clocks(240); pads=1; end
            join
            check(3,0);
            check(2,0);
            // Distinguish the lost delivery from a missing stream.
            wr('h22,'hc0000);
            if(scenario=="stream_flush") wr('h1e,'h80010000);
            else wr('h24,'h8020);
            check(3,1);
        end
        "old_top": begin
            wr(6,1);
            wr('h10,'h2080);
            wr('h10,'h8020);
            wr('h10,2);
            wr('h26,'h12345678);
            wr('h24,'h80a0);
            wr('h24,'ha0c7);
            wr('h1f,'h80010000);
            wr(0,1);
            fork
                wr('h28,'h400);
                begin clocks(240); pads=1; end
            join
            wr('h1b,0);
            check('h1c,'h5678);
            wr('h1f,'h80010000);
            wr('h24,'ha0c7);
            wr('h24,'h8020);
            wr('h1b,0);
            check('h1c,'h1234);
        end
        "old_poly": begin
            wr(6,1);
            wr('h10,'h2080);
            wr('h10,'h4001);
            wr('h10,'h4001);
            wr('h10,3);
            wr('h25,(3<<26) | (24<<5));
            wr('h28,'h1000);
            wr('h14,1);
            wr('h24,'he001);
            wr(0,1);
            fork
                wr('h14,3);
                begin clocks(241); pads=1; end
            join
            check('h19,1); // step with 1, then (1 << 1) XOR 3
        end
        "old_side": begin
            wr(6,1);
            wr('h10,'h2080);
            wr('h10,'hb842); // NOP side 1, optional side-set
            wr('h10,'hb842);
            wr('h10,3);
            wr('h21,'h4001f000);
            wr('h25,(2<<29) | (12<<10));
            wr(0,1);
            fork
                wr('h25,(2<<29) | (13<<10));
                begin
                    clocks(241);
                    pads=1;
                    clocks(2);
                    if(out[5:4] !== 1) $fatal(1,"side on change");
                    clocks(1);
                    if(out[5:4] !== 3) $fatal(1,"side after change");
                end
            join
        end
        default: $fatal;
        endcase
        $display("PASS %s",scenario);
        $finish;
    end
    initial #2000000 $fatal(1,"timeout");
endmodule
