// docs/registers.md, CRC unit. The machine interface is unconstrained:
// other machines can step, send or write during any owner's run.
`default_nettype none
module crc_check(input wire clk, rst_n, setup, input wire [6:0] addr,
    input wire [31:0] data, input wire [11:0] val, mask,
    input wire [3:0] step, bits, sent);
    wire [31:0] pa, pb, ra, rb, sa, sb, value, ctrl;
    wire [1:0] owner;
    wire [3:0] send;
    wire was_en, send_bit, ok;
    mimic_crc dut(.clk(clk), .rst_n(rst_n), .sw_setup(setup), .sw_go(1'b0),
        .sw_addr(addr), .sw_data(data), .vpin_val(val), .vpin_mask(mask),
        .step(step), .step_bit(bits), .sent(sent), .send(send),
        .send_bit(send_bit), .ok(ok), .value(value), .ctrl_rd(ctrl),
        .owner(owner), .was_en(was_en), .poly_a(pa), .poly_b(pb),
        .res_a(ra), .res_b(rb), .seed_a(sa), .seed_b(sb));

    wire [2:0] pins = ctrl[18:16];
    wire en = pins[0], sending = pins[1], bank = pins[2];
    wire [31:0] poly = bank ? pb : pa;
    // Isolate the lowest term and negate to fill the width with ones.
    wire [31:0] legacy = ctrl[bank ? 8 : 0] ? -(poly & -poly) : 0;
    wire [31:0] seed = ctrl[bank ? 10 : 2] ? (bank ? sb : sa) : legacy;
    wire [31:0] current = was_en ? value : seed;
    wire feedback = current[31] != bits[owner];
    wire [31:0] shifted = (current << 1) ^ (feedback ? poly : 0);
    wire [31:0] result = sending ? (sent[owner] ? current << 1 : current)
                                 : (step[owner] ? shifted : current);
    wire [3:0] claim = {val[9],val[6],val[3],val[0]} &
                       {mask[9],mask[6],mask[3],mask[0]};
    wire [1:0] winner = claim[0] ? 0 : claim[1] ? 1 : claim[2] ? 2 : 3;
    wire [2:0] own_mask = mask[3*owner +: 3];
    wire [2:0] written = (pins & ~own_mask) | (val[3*owner +: 3] & own_mask);

    wire [2:0] win_mask = mask[3*winner +: 3];
    wire [2:0] win_data = val[3*winner +: 3];
    wire [3:0] higher = 4'b1110 << owner;

    reg live = 0;
    initial assume (!rst_n);
    always @(posedge clk) begin
        live <= 1;
        if (live) begin
            assume (rst_n);
            assert ((ctrl & ~32'h00070707) == 0);
            assert (ok == (en && current == (bank ? rb : ra)));
            assert (send_bit == (en && (current[31] ^ ctrl[bank ? 9 : 1])));
            assert (send == (en && sending ? 4'b1 << owner : 0));
            if (!$past(rst_n)) begin
                assert ({ctrl,value,pa,pb,ra,rb,sa,sb,was_en} == 0);
            end else begin
                assert (pa == $past(setup && addr == 'h14 ? data : pa));
                assert (ra == $past(setup && addr == 'h15 ? data : ra));
                assert (pb == $past(setup && addr == 'h16 ? data : pb));
                assert (rb == $past(setup && addr == 'h17 ? data : rb));
                assert (sa == $past(setup && addr == 'h61 ? data : sa));
                assert (sb == $past(setup && addr == 'h62 ? data : sb));
                assert (ctrl[10:0] == $past(setup && addr == 'h18 ?
                                          data[10:0] & 11'h707 : ctrl[10:0]));
                assert (was_en == $past(en));
                assert (value == $past(en ? result : value));
                if (!$past(en)) begin
                    assert (en == $past(|claim));
                    if (en) assert (owner == $past(winner));
                end else if ($past(written[0])) begin
                    assert (owner == $past(owner));
                    assert (pins == $past(written));
                end
                // A release can be followed by a higher-index claimant
                // in the same clock. With no claimant the unit must stop.
                if ($past(en && !written[0] && !(|(higher & claim))))
                    assert (!en);
                if ($past(!en && |claim))
                    assert ((pins & $past(win_mask)) == $past(win_data & win_mask));
                cover ($past(!en && claim == 4'b1111) && en);
                cover (en && !was_en && !bank && ctrl[2] && sa != legacy && step[owner]);
                cover (en && !was_en && bank && ctrl[10] && sb != legacy && ok);
                cover (bank && sending && |send && value != 0 && sent[owner]);
                cover (!en && value != 0);
            end
        end
    end
endmodule
