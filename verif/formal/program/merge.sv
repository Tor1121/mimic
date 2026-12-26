// SPDX-License-Identifier: Apache-2.0
// Reference for the action shared by the four machines. Start at the
// requests, leaving all combinations of simultaneous writers possible.
module pair(
    input [63:0] f_pins_mask, f_pins_val,
    input [31:0] f_dirs_mask, f_dirs_val, f_irq_set, f_irq_clr,
    input [15:0] pad_out, out_inv, phys,
    input [31:0] pin_match, pin_match_b,
    input [1:0] match_irq,
    input match_q, match_b_q,
    input [6:0] h_addr, input h_we, input [31:0] h_wdata,
    input [7:0] pad_oe, oe_inv, irq,
    input [3:0] dbg_rxstall, dbg_rxunder, dbg_txstall, dbg_txover, dbg_wdt,
                sm_txstall, sm_rxstall, sm_wdt_fire, tx_full, rx_empty,
    input [6:0] bus_addr, input bus_we, bus_re, input [31:0] bus_wdata
);
    wire [15:0] next_pad_out, pads_out;
    wire [7:0] next_pad_oe, next_irq, pads_oe;
    wire [3:0] next_dbg_rxstall, next_dbg_rxunder, next_dbg_txstall,
               next_dbg_txover, next_dbg_wdt;
    wire [1:0] next_match_irq;
    wire next_match_q, next_match_b_q;
    edge_core dut(.*);

    function automatic matches(input [31:0] pattern, input [15:0] pads);
        integer bitno;
        begin
            matches = |pattern[31:16];
            for (bitno=0; bitno<16; bitno=bitno+1)
                if (pattern[16+bitno] && pattern[bitno] != pads[bitno])
                    matches = 0;
        end
    endfunction
    wire a = matches(pin_match, phys);
    wire b = matches(pin_match_b, phys);
    wire [7:0] capture = {6'd0, match_irq[1] && b && !match_b_q,
                                match_irq[0] && a && !match_q};
    always @* begin
        assert (next_match_q == a && next_match_b_q == b);
        assert (next_match_irq == ((h_we && h_addr == 7'h6c && h_wdata < 4)
                                   ? h_wdata[1:0] : match_irq));
    end

    wire [31:0] clear = bus_we && bus_addr == 2 ? bus_wdata : 0;
    wire [7:0] set_irq = bus_we && bus_addr == 5 ? bus_wdata[7:0] : 0;
    wire [7:0] clr_irq = bus_we && bus_addr == 4 ? bus_wdata[7:0] : 0;
    always @* begin
        assert (pads_out == (pad_out ^ out_inv));
        assert (pads_oe == (pad_oe ^ oe_inv));
    end
    genvar i;
    generate for (i=0; i<16; i=i+1) begin
        // Independent priority encoder. On any unshared bit this reduces
        // to the selected writer's value, or to the old bit when idle.
        always @* assert (next_pad_out[i] == (
            f_pins_mask[48+i] ? f_pins_val[48+i] :
            f_pins_mask[32+i] ? f_pins_val[32+i] :
            f_pins_mask[16+i] ? f_pins_val[16+i] :
            f_pins_mask[i] ? f_pins_val[i] : pad_out[i]));
    end
    for (i=0; i<8; i=i+1) begin
        wire raised = capture[i] || set_irq[i] || f_irq_set[i] || f_irq_set[i+8] ||
                      f_irq_set[i+16] || f_irq_set[i+24];
        wire cleared = clr_irq[i] || f_irq_clr[i] || f_irq_clr[i+8] ||
                       f_irq_clr[i+16] || f_irq_clr[i+24];
        always @* begin
            assert (next_irq[i] == (raised ? 1 : cleared ? 0 : irq[i]));
            assert (next_pad_oe[i] == (
                f_dirs_mask[24+i] ? f_dirs_val[24+i] :
                f_dirs_mask[16+i] ? f_dirs_val[16+i] :
                f_dirs_mask[8+i] ? f_dirs_val[8+i] :
                f_dirs_mask[i] ? f_dirs_val[i] : pad_oe[i]));
        end
    end
    for (i=0; i<4; i=i+1) begin
        wire overrun = bus_we && bus_addr == 7'h26+16*i && tx_full[i];
        wire underrun = bus_re && bus_addr == 7'h27+16*i && rx_empty[i];
        always @* begin
            assert (next_dbg_rxstall[i] == (sm_rxstall[i] || (!clear[i] && dbg_rxstall[i])));
            assert (next_dbg_rxunder[i] == (underrun || (!clear[8+i] && dbg_rxunder[i])));
            assert (next_dbg_txover[i] == (overrun || (!clear[16+i] && dbg_txover[i])));
            assert (next_dbg_txstall[i] == (sm_txstall[i] || (!clear[24+i] && dbg_txstall[i])));
            assert (next_dbg_wdt[i] == (sm_wdt_fire[i] || (!clear[28+i] && dbg_wdt[i])));
        end
    end endgenerate
endmodule
