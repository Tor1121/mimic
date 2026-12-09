// EXPERIMENT (branch exp/sram-spike). The ports of IHP's 1024x16 single-port
// SRAM macro, as an empty module for synthesis: the layout, the timing and
// the simulation model come from the PDK (libs.ref/sg13cmos5l_sram).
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
