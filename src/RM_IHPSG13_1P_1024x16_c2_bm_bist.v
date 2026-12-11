// SPDX-License-Identifier: Apache-2.0
//
// The ports of IHP's 1,024 x 16 single-port SRAM macro, as an empty module
// for synthesis, which only has to know the macro's name and pins. The
// layout, the timing and the simulation model are the PDK's own
// (libs.ref/sg13cmos5l_sram); src/mimic_store.v is the only user.
module RM_IHPSG13_1P_1024x16_c2_bm_bist (
    input         A_CLK,
    input         A_MEN,
    input         A_WEN,
    input         A_REN,
    input  [9:0]  A_ADDR,
    input  [15:0] A_DIN,
    input         A_DLY,
    output [15:0] A_DOUT,
    input  [15:0] A_BM,
    input         A_BIST_CLK,
    input         A_BIST_EN,
    input         A_BIST_MEN,
    input         A_BIST_WEN,
    input         A_BIST_REN,
    input  [9:0]  A_BIST_ADDR,
    input  [15:0] A_BIST_DIN,
    input  [15:0] A_BIST_BM
);
endmodule
