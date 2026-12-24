// SPDX-License-Identifier: Apache-2.0
// Address and stop generators. t=0 at the first enabled instruction.
// BOOT distinguishes the first two edges from later laps.
module address(input clk, input [11:0] time_in, input [2:0] branch,
               input [31:0] pins);
    localparam BOOT=0, IDLE=1, HIGH=2, ACTIVE=3, DONE=4, PARK=5;
    reg second = 0;
    reg [11:0] next_time;
    reg [2:0] next_branch;
    reg [31:0] next_x;
    reg [4:0] next_flags;
    wire [11:0] t = second ? next_time : time_in;
    wire [2:0] path = second ? next_branch : branch;
    wire [1:0] phase = t[1:0];
    wire reload = t[6:2]==31;
    wire first = path==BOOT;
    wire active = path==ACTIVE;
    wire parked = path==PARK;
    wire final_write = path==DONE;
    wire look = (active || path==IDLE) && phase==0 && !reload;
    wire low = active && phase==1 && !reload;
    wire issue = phase==2 && !parked;
    wire trigger = final_write && phase==3;
    // The first bank clear is harmless on a cold start. On subsequent
    // laps it is the one-bit change from Gray 31 to Gray 0.
    function [4:0] gray(input [4:0] group);
        gray = group ^ (group >> 1);
    endfunction
    wire [11:0] prior = t-1;
    wire [4:0] before_bank = first && t==0 ? 5'b0 : gray(prior[11:7]);
    wire [4:0] after_bank = gray(t[11:7]);
    wire [4:0] bank_op = t[11:7]+(|t[6:0]);
    wire [6:0] remaining = -t[6:0];
    wire [4:0] least = t[6:2]+5'd1;
    wire [31:0] target_y = reload && phase==0 ? 32'hffffffff : 31-least;
    wire [4:0] target =
        first ? t[0] :
        path==HIGH ? 8 : parked ? 17 : final_write ? (phase==2 ? 15 : 16) :
        phase==2 ? (active ? 9 : 2) : phase==3 ? (active ? 10 : 3) :
        (active ? 11 : 4) + (reload ? 0 : 2) + phase;
    wire reachable = (first && t<=1) || path==IDLE || active ||
                     (path==HIGH && phase==1 && !reload) ||
                     (final_write && phase>=2 && !reload) || parked;
    wire [4:0] pc, bank_pc, delay, bank_delay;
    wire [15:0] cycles, bank_cycles;
    wire [31:0] mask, level, bank_mask, x, y;
    wire [7:0] up, down, bank_up, bank_down;
    wire quiet, passive, pop, push, stall, bquiet, bpassive, bpop, bpush, bstall;
    unit2 counter(.clk(clk), .pins(pins), .tx_count(4'd0), .rx_count(4'd0), .tx(32'd0),
        .pc(pc), .x(x), .y(y), .delay(delay), .period(cycles),
        .up(up), .down(down), .mask(mask), .level(level),
        .quiet(quiet), .passive(passive), .pop(pop), .push(push), .stall(stall));
    unit3 bank(.clk(clk), .pins(pins), .tx_count(4'd0), .rx_count(4'd0), .tx(32'd0),
        .pc(bank_pc), .delay(bank_delay), .period(bank_cycles),
        .up(bank_up), .down(bank_down), .mask(bank_mask),
        .quiet(bquiet), .passive(bpassive), .pop(bpop), .push(bpush), .stall(bstall));

    wire valid_counter = pc==target && quiet && cycles==0 && delay==0
        && (parked || (first && t==0) || y==target_y) && (!active || x<=15);
    wire valid_bank = bank_pc==bank_op && bquiet && bank_delay==remaining[6:2]
        && bank_cycles==remaining[1:0];
    wire valid = reachable && valid_counter && valid_bank;
    always @(posedge clk) begin
        second <= 1;
        next_time <= t+1;
        next_branch <= path;
        if (first && t==1) next_branch <= IDLE;
        if (look && pins[2]) next_branch <= HIGH;
        if (path==HIGH) next_branch <= ACTIVE;
        if (low && x==0) next_branch <= DONE;
        if (trigger) next_branch <= PARK;
        next_x <= path==HIGH ? 15 : low ? x-1 : x;
        next_flags <= (before_bank & ~bank_down[4:0]) | bank_up[4:0];
    end
    always @* if (!second) begin
        assume(valid);
        assert(passive && bpassive && !pop && !push && !stall && !bpop && !bpush && !bstall);
        assert(mask==(issue ? 32'h1f0 : 0));
        assert(!issue || level[8:4]==least);
        assert(up==(trigger ? 8'h40 : 0) && down==0);
        assert(bank_mask==0 && bank_up[7:5]==0 && bank_down[7:5]==0);
        assert((bank_up & bank_down)==0);
        assert(((before_bank & ~bank_down[4:0]) | bank_up[4:0])==after_bank);
        assert((t[6:0]==0) || (bank_up==0 && bank_down==0));
    end else begin
        assert(valid);
        assert(x==next_x && next_flags==before_bank);
    end
endmodule
