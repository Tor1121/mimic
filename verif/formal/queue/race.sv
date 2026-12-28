// SPDX-License-Identifier: Apache-2.0
// Drive only package pins. Internal probes identify each transfer.
module race;
 reg clk=0, reset_n=0, cs=1,sck=0,mosi=0,go=0;
 reg stream, reading=0;
 reg [31:0] taken, popped;
 always @(posedge clk) begin
   if (dut.u_core.link_move[1] || dut.u_core.u_store.eng == dut.u_core.u_store.E_RX)
     taken <= dut.u_core.rx_head[31:0];
   if (dut.bus_re) popped <= dut.u_core.rx_head[31:0];
 end
 wire [7:0] out;
 tt_um_tor1121_mimic dut({5'd0,mosi,sck,cs},out,{7'd0,go},,,1'b1,clk,reset_n);
 always #5 clk=~clk;
 integer cycle=0;
 always @(posedge clk) begin
   cycle=cycle+1;
   if (dut.u_spi.load_read || dut.bus_re || dut.u_core.link_move[1] || dut.u_core.g_sm[1].sm_pop || dut.u_core.u_store.eng == dut.u_core.u_store.E_RX)
     $display("%0d engine=%d sample=%b pop=%b move=%b pull=%b RX0=%d front=%h TX1=%d",cycle,dut.u_core.u_store.eng,dut.u_spi.load_read,dut.bus_re,dut.u_core.link_move[1],dut.u_core.g_sm[1].sm_pop,dut.u_core.g_sm[0].rxl,dut.u_core.rx_head[31:0],dut.u_core.g_sm[1].txl);
 end
 task tick4; repeat(4) @(negedge clk); endtask
 reg [7:0] result;
 task octet(input [7:0] data);
 integer i;
 begin
   for(i=7;i>=0;i=i-1) begin
     mosi=data[i]; tick4; sck=1; result[i]=out[3];
     if (reading && stream && i==0) go=1;
     tick4; sck=0;
   end
 end endtask
 task wr(input [6:0] addr,input [31:0] data);
 begin
   cs=0; octet({1'b1,addr}); octet(data); octet(data>>8);
   if(addr!=16) begin octet(data>>16);octet(data>>24);end
   tick4;cs=1;tick4;
 end endtask
 initial begin
   tick4;reset_n=1;tick4;
   stream=$test$plusargs("stream");
   if (stream) begin
     // WAIT GPIO0, PUSH 1, MOV ISR,X, PUSH 2, loop.
     wr('h0f,'h100);wr(16,'h2080);wr(16,'h8020);wr(16,'ha0c1);wr(16,'h8020);wr(16,4);
     wr('h28,'h100);
     wr('h24,'he021);wr('h24,'ha0c1);wr('h24,'he022);
     wr('h1f,'h80010000); // one word to store address 0
     wr(0,1);
   end else begin
   // WAIT GPIO0, PULL, loop. Hold the link off with TX1 full.
   wr('h0f,'h200);wr(16,'h2080);wr(16,'h80a0);wr(16,2);
   repeat(4) wr('h36,'h55);
   wr('h38,'h800);wr('h28,'h100);
   wr('h24,'he021);wr('h24,'ha0c1);wr('h24,'h8020);
   wr('h24,'he022);wr('h24,'ha0c1);wr('h24,'h8020);
   wr(0,2);
   end
   reading=1;cs=0;octet('h27);go=1;octet(0);tick4;cs=1;tick4;
   $display("MISO=%h taken=%h popped=%h remaining=%d",result,taken,popped,dut.u_core.g_sm[0].rxl);
   // The host returns word 1 and removes it. The other reader gets word 2.
   if ({result,taken,popped,dut.u_core.g_sm[0].rxl} !== {8'd1,32'd2,32'd1,4'd0})
     $fatal(1,"a word went to two readers or to none");
   $finish;
 end
endmodule
