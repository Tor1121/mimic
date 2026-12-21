// Independent check of the change from the previous pad to an idle line.
module check(input wire clk, old_line, old_sync, live_line, live_sync, take);
  (* anyconst *) reg [1:0] rate;
  always @* assume(rate != 3);
  reg phase=0;
  reg [5:0] step=0;
  localparam RUN=32;
  wire on=(step>=3);
  wire idle=(step>=6 && step<RUN);
  wire live=(step>=RUN);
  wire frame0, frame1, valid0, valid1, bit0, bit1;
  wire seen0,seen1,last0,last1,d0,d1,half0,half1,prev0,prev1;
  wire [1:0] st0,st1;
  wire [2:0] q0,q1,hi0,hi1,alt0,alt1;
  // No reset in the first copy. Any initial state, two rising clock
  // edges with the receiver off, then a possible old sample at turn-on.
  mimic_mrx old(.clk(clk),.rst_n(1'b1),.on(on),.rate48(rate),
      .line(live ? live_line : (idle ? 1'b0 : old_line)),
      .line_s(live ? live_sync : (idle ? 1'b0 : old_sync)),
      .take(take),.frame(frame0),.valid(valid0),.bit_o(bit0),
      .n0(d0),.n1(half0),.prev(prev0),.seen(seen0),.st(st0),.q(q0),
      .last(last0),.phase_hi(hi0),.alt(alt0));
  // A fresh receiver, on a low line from reset. No constraints on
  // either sample stream after the common quiet time.
  mimic_mrx reference(.clk(clk),.rst_n(on),.on(on),.rate48(rate),
      .line(live ? live_line : 1'b0),.line_s(live ? live_sync : 1'b0),
      .take(take),.frame(frame1),.valid(valid1),.bit_o(bit1),
      .n0(d1),.n1(half1),.prev(prev1),.seen(seen1),.st(st1),.q(q1),
      .last(last1),.phase_hi(hi1),.alt(alt1));

  always @($global_clock) begin
    phase<=!phase;
    assume(clk==phase);
    if (!live) step<=step+1;
    if (step>=4) begin
      assert(frame0==frame1);
      assert(valid0==valid1);
      if (valid0) assert(bit0==bit1);
      if (!live) assert(!frame0 && !valid0);
    end
    if (live) begin
      assert({prev0,d0,half0,st0}=={prev1,d1,half1,st1});
      if (st0!=0) assert({q0,hi0,alt0,last0,seen0}=={q1,hi1,alt1,last1,seen1});
    end
    cover(step==8 && st0==1 && st1==0);
    cover(live && frame0 && valid0 && bit0 && rate==0);
    cover(live && frame0 && valid0 && bit0 && rate==1);
    cover(live && frame0 && valid0 && bit0 && rate==2);
  end
endmodule
