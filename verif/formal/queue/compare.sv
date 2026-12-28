// SPDX-License-Identifier: Apache-2.0
module compare;
    reg clk=0, rst=0, flush=0;
    reg [1:0] mode=0;
    reg [3:0] ops=0;
    reg [31:0] a=0,b=0;
    wire [31:0] t,r;
    wire te,tf,re,rf,et,ft,er,fr;
    wire [3:0] nt,nr,tn,rn;
    wire [255:0] tl,rl;
    mimic_fifo dut(clk,rst,flush,mode[0],mode[1],ops[0],a,ops[1],t,te,tf,nt,
                   ops[2],b,ops[3],r,re,rf,nr);
    queue_ref tx(clk,!rst||flush,mode[0],mode[1],ops[0],ops[1],a,tn,et,ft,tl);
    queue_ref rx(clk,!rst||flush,mode[1],mode[0],ops[2],ops[3],b,rn,er,fr,rl);
    integer i;
    initial begin
        #1 clk=1; #1 clk=0; rst=1;
        for(i=0;i<2048;i=i+1) begin
            mode=i/128;
            flush=(i%128==127);
            ops=$random;
            a=$random; b=$random;
            #1;
            if ({nt,nr,te,tf,re,rf} !== {tn,rn,et,ft,er,fr} ||
                (!et && t !== tl[31:0]) || (!er && r !== rl[31:0]))
                $fatal(1,"queue mismatch at %0d",i);
            clk=1; #1 clk=0;
        end
        $display("clean");
        $finish;
    end
endmodule
