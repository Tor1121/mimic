// SPDX-License-Identifier: Apache-2.0
// Machine port bits are arbitrary, even when the corresponding mask is zero.
// Inputs [32*i+:32] come from the full ports of SM i before core wiring.
module merge_proof(
    input clk, rst_n, ena, input [7:0] ui_in, uio_in,
    input [127:0] pins_val, pins_mask, dirs_val, dirs_mask,
    input sw_setup, sw_go, input [6:0] sw_addr, input [31:0] sw_data,
    input miso, dq_out_en, input [2:0] dq_out,
`ifdef EDITED
    input [3:0] damage,
`endif
    input [`OTHER-1:0] other,
    output [15:0] raw_out, inv_out, core_out,
    output [7:0] raw_oe, inv_oe, core_oe, uio_out, uio_oe, uo_out,
    output core_n, meta, irq_pin, irq
);
    pad_dut dut(
        .clk(clk), .rst_n(rst_n), .ena(ena), .ui_in(ui_in), .uio_in(uio_in),
        .pins_val(pins_val), .pins_mask(pins_mask), .dirs_val(dirs_val), .dirs_mask(dirs_mask),
        .sw_setup(sw_setup), .sw_go(sw_go), .sw_addr(sw_addr), .sw_data(sw_data),
        .miso(miso), .dq_out_en(dq_out_en), .dq_out(dq_out),
`ifdef EDITED
        .damage(damage),
`endif
        .other(other), .raw_out(raw_out), .inv_out(inv_out), .core_out(core_out),
        .raw_oe(raw_oe), .inv_oe(inv_oe), .core_oe(core_oe),
        .uio_out(uio_out), .uio_oe(uio_oe), .uo_out(uo_out),
        .core_n(core_n), .meta(meta), .irq_pin(irq_pin), .irq(irq)
    );

    // One 16-row truth table per lane. Pick by the set of writers,
    // independently of the actual loop of successive masked updates.
    function automatic winner(input [3:0] mask, input [3:0] data, input prior);
        case (mask)
            0: winner = prior;
            1: winner = data[0];
            2,3: winner = data[1];
            4,5,6,7: winner = data[2];
            default: winner = data[3];
        endcase
    endfunction

    wire [15:0] level;
    wire [7:0] direction;
    genvar j;
    generate
        for (j = 0; j < 16; j = j+1) begin : l
            assign level[j] = winner(
                {pins_mask[96+j], pins_mask[64+j], pins_mask[32+j], pins_mask[j]},
                {pins_val[96+j], pins_val[64+j], pins_val[32+j], pins_val[j]}, raw_out[j]);
        end
        for (j = 0; j < 8; j = j+1) begin : d
            assign direction[j] = winner(
                {dirs_mask[96+j], dirs_mask[64+j], dirs_mask[32+j], dirs_mask[j]},
                {dirs_val[96+j], dirs_val[64+j], dirs_val[32+j], dirs_val[j]}, raw_oe[j]);
        end
    endgenerate

    reg sampled = 0;
    reg [15:0] expected_out, expected_inv;
    reg [7:0] expected_oe, expected_oe_inv;
    reg expected_meta, expected_core;
    always @(posedge clk) begin
        sampled <= 1;
        expected_meta <= rst_n;
        expected_core <= rst_n && meta;
        expected_out <= core_n ? level : 0;
        expected_oe <= core_n ? direction : 0;
`ifdef LATCH
        // A transparent latch keeps the last observed value when closed.
        expected_inv <= inv_out;
        expected_oe_inv <= inv_oe;
`else
        expected_inv <= !core_n ? 0 :
            sw_setup && sw_addr == 7'h11 ? sw_data[15:0] : inv_out;
        expected_oe_inv <= !core_n ? 0 :
            sw_setup && sw_addr == 7'h12 ? sw_data[7:0] : inv_oe;
`endif
    end

    always @* begin
        // The external reset can be asserted on either sampled clock.
        if (!rst_n) assert (!meta && !core_n);
        if (sampled) begin
            assert (meta == (rst_n && expected_meta));
            assert (core_n == (rst_n && expected_core));
        end
        if (!core_n) begin
            assert (raw_out == 0 && raw_oe == 0);
            assert (inv_out == 0 && inv_oe == 0);
        end else begin
            if (sampled) begin
                assert (raw_out == expected_out);
                assert (raw_oe == expected_oe);
            end
`ifdef LATCH
            if (sw_go && sw_addr == 7'h11) assert (inv_out == sw_data[15:0]);
            else if (sampled) assert (inv_out == expected_inv);
            if (sw_go && sw_addr == 7'h12) assert (inv_oe == sw_data[7:0]);
            else if (sampled) assert (inv_oe == expected_oe_inv);
`else
            if (sampled) assert (inv_out == expected_inv);
            if (sampled) assert (inv_oe == expected_oe_inv);
`endif
        end
        assert (core_out == (raw_out ^ inv_out));
        assert (core_oe == (raw_oe ^ inv_oe));
        // A disabled bidirectional pin still has a digital level register.
        assert (uio_out == core_out[7:0]);
        assert (uio_oe == core_oe);
        assert (uo_out[7:4] == core_out[15:12]);
        assert (uo_out[3] == miso);
        assert (uo_out[2] == (dq_out_en ? dq_out[2] : irq_pin ? irq : core_out[10]));
        assert (uo_out[1:0] == (dq_out_en ? dq_out[1:0] : core_out[9:8]));
    end
endmodule
