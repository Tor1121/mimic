// SPDX-License-Identifier: Apache-2.0
// The store with one of its internal labels given another number, beside
// the store as it is. Both get the same inputs and the same word from the
// memory (prove.py cuts `m_dout` out of each and makes it an input here),
// and every output must agree on every clock, the four lines to the
// memory among them. Same word from the memory and same lines to it on
// every clock means the two memories hold the same words for ever.
module compare(input clk, rst_n,
               input [6:0] h_addr, input h_we, h_re, input [31:0] h_wdata, c_rdata,
               input seq_idle, seq_target, seq_setup,
               input [6:0] seq_addr, input [31:0] seq_data,
               input [3:0] tx_full, rx_empty, rx_top, sm_enable,
               input [127:0] rx_head, input [19:0] page_val, page_mask,
               input [15:0] m_dout);
    wire [31:0] h_rdata, c_wdata;
    wire [6:0]  c_addr;
    wire [4:0]  eng_ptr;
    wire [3:0]  eng_mask, pages_en, hold;
    wire [9:0]  m_addr;
    wire [15:0] m_din;
    wire        c_we, c_re, eng_imem, m_wen, m_ren;
    wire [117:0] other;
    wire        ren;
    mimic_store gold(.*);
    variant changed(.h_rdata(other[117:86]), .c_wdata(other[85:54]), .c_addr(other[53:47]),
                    .eng_ptr(other[46:42]), .eng_mask(other[41:38]), .pages_en(other[37:34]),
                    .hold(other[33:30]), .m_addr(other[29:20]), .m_din(other[19:4]),
                    .c_we(other[3]), .c_re(other[2]), .eng_imem(other[1]), .m_wen(other[0]),
                    .m_ren(ren), .*);

    initial assume (!rst_n);
    always @(posedge clk) if (rst_n)
        assert ({h_rdata, c_wdata, c_addr, eng_ptr, eng_mask, pages_en, hold, m_addr, m_din,
                 c_we, c_re, eng_imem, m_wen, m_ren} == {other, ren});
endmodule
