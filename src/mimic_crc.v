// SPDX-License-Identifier: Apache-2.0
//
// mimic_crc: one bit-serial CRC unit, shared by the state machines.
//
// The register shifts left. For each data bit,
//     fb  = reg[31] ^ bit
//     reg = (reg << 1) ^ (fb ? POLY : 0)
// A CRC of width W lives in the top W bits, with its polynomial written
// left-aligned, so one register serves every width up to 32. Bits arrive in
// the order they are on the wire, which covers both the "reflected" CRCs
// (USB, Ethernet, 1-Wire) and the plain ones (CAN, SD card, XMODEM).
//
// A machine with SMx_EXTCTRL.CRC set is attached: each one-bit IN or OUT it
// executes is a data bit for the unit, and its SET PINS and side-set, with
// a base of 24, 25 or 26, write three virtual output pins that are the
// unit's controls:
//     pin 24  EN    0: the register holds its start value   1: it runs
//     pin 25  SEND  a one-bit OUT takes its bit from the top of the register
//                   (through the SEND_INV option) instead of from the OSR,
//                   and the register shifts with zeros coming in
//     pin 26  SET   which of the two parameter sets (A or B) is in use
// Every machine can read two virtual input pins:
//     pin 24  OK    the register equals the residue of the selected set
//     pin 25  BIT   the bit SEND would put on the wire next
// Both read 0 while EN is 0, and only attached machines drive the controls,
// so with EXTCTRL = 0 everywhere the pin map is what it was without the unit.
//
// With USE_INIT the start value is the selected bank's CRC_INIT word.
// Otherwise it is zero or ones across the CRC's width. The width is not
// stored: a W-bit polynomial written left-aligned has its constant term (always
// 1) at bit 32 - W, so "ones from the lowest set bit of POLY upward" is the
// start value. The register takes the start value of the set selected *now*
// until EN has been high for a whole clock, so a single SET PINS can pick the
// set and start the unit.
//
// The unit belongs to the machine that switched it on (raised EN), until EN
// is low again: only that machine's shifts step it and only that machine's
// writes change the controls. Machines that merely listen to the same line
// are attached too and keep shifting, on other clocks, while the owner's CRC
// runs; and a listener that gives up must not switch off a unit whose
// verdict another machine is waiting for. If two machines raise EN in the
// same clock the lower-numbered one gets it. sw/mimic/model.py (the "CRC
// unit" part of step()) is the specification; verif/lockstep compares the two.

`default_nettype none

module mimic_crc #(
    parameter N_SM = 4,
    parameter LATCH = 1
) (
    input  wire              clk,
    input  wire              rst_n,

    // configuration: the write sequencer's word, for a global register
    input  wire              sw_setup,
    input  wire              sw_go,
    input  wire [6:0]        sw_addr,
    input  wire [31:0]       sw_data,

    // from the state machines
    input  wire [N_SM*3-1:0] vpin_val,     // the attached machines' writes to pins 24..26
    input  wire [N_SM*3-1:0] vpin_mask,
    input  wire [N_SM-1:0]   step,         // executed a one-bit IN, or OUT of its own data
    input  wire [N_SM-1:0]   step_bit,
    input  wire [N_SM-1:0]   sent,         // executed a one-bit OUT that took the unit's bit

    // to the state machines
    output wire [N_SM-1:0]   send,         // to its owner: enabled and in send mode
    output wire              send_bit,     // virtual input pin 25
    output wire              ok,           // virtual input pin 24

    // to the host
    output wire [31:0]       value,        // CRC_REG: the register as stored
    output wire [31:0]       ctrl_rd       // CRC_CTRL
);
`include "mimic_regs.vh"

    // ------------------------------------------------------- configuration
    wire [31:0] poly_a, poly_b, res_a, res_b, seed_a, seed_b;
    wire [10:0] ctrl;
    mimic_cfg #(.LATCH(LATCH)) u_poly_a (
        .clk(clk), .rst_n(rst_n), .d(sw_data), .q(poly_a),
        .setup(sw_setup & (sw_addr == A_CRC_POLY_A)), .go(sw_go & (sw_addr == A_CRC_POLY_A)));
    mimic_cfg #(.LATCH(LATCH)) u_res_a (
        .clk(clk), .rst_n(rst_n), .d(sw_data), .q(res_a),
        .setup(sw_setup & (sw_addr == A_CRC_RES_A)), .go(sw_go & (sw_addr == A_CRC_RES_A)));
    mimic_cfg #(.LATCH(LATCH)) u_poly_b (
        .clk(clk), .rst_n(rst_n), .d(sw_data), .q(poly_b),
        .setup(sw_setup & (sw_addr == A_CRC_POLY_B)), .go(sw_go & (sw_addr == A_CRC_POLY_B)));
    mimic_cfg #(.LATCH(LATCH)) u_res_b (
        .clk(clk), .rst_n(rst_n), .d(sw_data), .q(res_b),
        .setup(sw_setup & (sw_addr == A_CRC_RES_B)), .go(sw_go & (sw_addr == A_CRC_RES_B)));
    mimic_cfg #(.LATCH(LATCH)) u_seed_a (
        .clk(clk), .rst_n(rst_n), .d(sw_data), .q(seed_a),
        .setup(sw_setup & (sw_addr == A_CRC_INIT_A)), .go(sw_go & (sw_addr == A_CRC_INIT_A)));
    mimic_cfg #(.LATCH(LATCH)) u_seed_b (
        .clk(clk), .rst_n(rst_n), .d(sw_data), .q(seed_b),
        .setup(sw_setup & (sw_addr == A_CRC_INIT_B)), .go(sw_go & (sw_addr == A_CRC_INIT_B)));
    mimic_cfg #(.W(11), .MASK(CRC_CTRL_WMASK[10:0]), .LATCH(LATCH)) u_ctrl (
        .clk(clk), .rst_n(rst_n), .d(sw_data[10:0]), .q(ctrl),
        .setup(sw_setup & (sw_addr == A_CRC_CTRL)), .go(sw_go & (sw_addr == A_CRC_CTRL)));

    // ----------------------------------------------------------- controls
    localparam OW = $clog2(N_SM);
    reg [2:0]    vpin;              // latches of virtual output pins 24..26
    reg [OW-1:0] owner;             // the machine that switched the unit on
    reg [2:0]    vpin_n;
    reg [OW-1:0] owner_n;
    reg [2:0]    mk;
    integer m;
    always @* begin
        vpin_n = vpin;
        owner_n = owner;
        for (m = 0; m < N_SM; m = m + 1) begin
            mk = vpin_mask[3*m +: 3];
            if (vpin_n[0] && owner_n != m[OW-1:0])
                mk = 3'd0;                      // on, and somebody else's
            if (!vpin_n[0] && mk[0] && vpin_val[3*m])
                owner_n = m[OW-1:0];            // this write switches it on
            vpin_n = (vpin_n & ~mk) | (vpin_val[3*m +: 3] & mk);
        end
    end
    wire en   = vpin[VPIN_CRC_EN   - VPIN_CRC_LSB];
    wire snd  = vpin[VPIN_CRC_SEND - VPIN_CRC_LSB];
    wire setb = vpin[VPIN_CRC_SET  - VPIN_CRC_LSB];

    wire [31:0] poly      = setb ? poly_b : poly_a;
    wire [31:0] residue   = setb ? res_b  : res_a;
    wire        init_ones = setb ? ctrl[8] : ctrl[0];
    wire        send_inv  = setb ? ctrl[9] : ctrl[1];

    // Fill from the lowest term upwards, doubling the reach on each pass.
    reg [30:0] span;
    integer i;
    always @* begin
        span = poly[30:0];
        for (i = 0; i <= 4; i = i + 1)
            span = span | (span << (1 << i));
    end
    wire        use_init = setb ? ctrl[10] : ctrl[2];
    wire [30:0] init = use_init ? (setb ? seed_b[30:0] : seed_a[30:0])
                                : init_ones ? span : 31'd0;

    // ----------------------------------------------------------- register
    reg [31:0] crc;
    reg        was_en;
    wire [31:0] now;
    assign now[30:0] = (en & was_en) ? crc[30:0] : init;
    // only the owner's shifts count; in send mode only the bits it takes from the unit
    wire        data_bit = step_bit[owner];
    wire        shift = snd ? sent[owner] : step[owner];
    wire        fb    = ~snd & (now[31] ^ data_bit);
    wire [31:0] next  = {now[30:0], 1'b0} ^ (fb ? poly : 32'd0);

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            vpin <= 3'd0;
            owner <= {OW{1'b0}};
            crc <= 32'd0;
            was_en <= 1'b0;
        end else begin
            vpin <= vpin_n;
            owner <= owner_n;
            was_en <= en;
            if (en)
                crc <= shift ? next : now;
        end
    end

    assign send     = (en & snd) ? ({{(N_SM-1){1'b0}}, 1'b1} << owner) : {N_SM{1'b0}};

    // On the first clock the initial top bit only depends on whether
    // the polynomial has a term anywhere or the custom seed sets it.
    wire first_a = ctrl[2] ? seed_a[31] : ctrl[0] && |poly_a;
    wire first_b = ctrl[10] ? seed_b[31] : ctrl[8] && |poly_b;
    assign now[31] = (en && was_en) ? crc[31] : setb ? first_b : first_a;

    assign send_bit = en & (now[31] ^ send_inv);

    // To match the ones mask, residue[0] must equal poly[0]. Then
    // each next bit must equal the previous residue bit OR the new
    // polynomial bit. These comparisons can all run at the same time.
    wire [31:0] check_fill = {residue[30:0], 1'b0} | poly;
    wire [31:0] check_init = use_init ? (setb ? seed_b : seed_a)
                                      : init_ones ? check_fill : 32'd0;
    assign ok = en & (was_en ? crc == residue : check_init == residue);
    // the host reads the stored register: what a run left there stays
    // readable after EN falls, until the next run begins
    assign value    = crc;
    assign ctrl_rd  = {13'd0, vpin, 5'd0, ctrl};
endmodule

`default_nettype wire
