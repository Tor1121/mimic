// SPDX-License-Identifier: Apache-2.0
//
// Mimic: a PIO-compatible protocol emulator. Tiny Tapeout top level.
//
//   ui_in[0]  HOST_CSN   in     uo_out[0]  GPIO8  out     uio[7:0]  GPIO0..7
//   ui_in[1]  HOST_SCK   in     uo_out[1]  GPIO9  out               (bidirectional)
//   ui_in[2]  HOST_MOSI  in     uo_out[2]  GPIO10 out, or HOST_IRQ
//   ui_in[3]  GPIO11     in     uo_out[3]  HOST_MISO
//   ui_in[4]  GPIO12     in     uo_out[4]  GPIO12 out
//   ui_in[5]  GPIO13     in     uo_out[5]  GPIO13 out
//   ui_in[6]  GPIO14     in     uo_out[6]  GPIO14 out
//   ui_in[7]  GPIO15     in     uo_out[7]  GPIO15 out
//
// State machines also see ui_in[2:0] as input pins 8..10 (the host SPI lines).
// The host pins line up with a hardware SPI port of the RP2 on the Tiny
// Tapeout demo board; ui_in[3]/uo_out[4] are its usual UART pins.

`default_nettype none

module tt_um_tor1121_mimic (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
    // overridable from the build for size experiments (see .github/workflows/explore.yaml)
`ifndef MIMIC_N_SM
`define MIMIC_N_SM 4
`endif
// Host-written state is kept in latches when the build names the cell
// library (the chip), in flip-flops otherwise (FPGA, plain simulation). The
// two behave identically; see mimic_cfg.v.
`ifdef MIMIC_IHP_CELLS
    localparam LATCH = 1;
`else
    localparam LATCH = 0;
`endif
    localparam N_SM = `MIMIC_N_SM;

    // reset: asserted asynchronously, released on a clock edge
    reg rst_meta, rst_ni;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            rst_meta <= 1'b0;
            rst_ni   <= 1'b0;
        end else begin
            rst_meta <= 1'b1;
            rst_ni   <= rst_meta;
        end
    end

    wire [6:0]  bus_addr;
    wire        bus_we, bus_re, rd_hold, rd_got;
    wire [31:0] bus_wdata, bus_rdata;
    wire [15:0] pads_out;
    wire [7:0]  pads_oe;
    wire        host_irq, irq_pin_en, miso;
    wire [7:0]  fifo_status;
    wire [3*N_SM-1:0] hostw;
    wire [1:0]  hostnib;
    wire        hostfilt;
    wire [2:0]  host_dq;
    wire        host_dq_en;

    mimic_spi #(.N_SM(N_SM)) u_spi (
        .clk(clk), .rst_n(rst_ni),
        .sck(ui_in[1]), .csn(ui_in[0]), .mosi(ui_in[2]), .miso(miso),
        .dq_in(ui_in[5:3]), .dq_out(host_dq), .dq_out_en(host_dq_en), .hostnib(hostnib),
        .filter(hostfilt),
        .bus_addr(bus_addr), .bus_we(bus_we), .bus_re(bus_re),
        .rd_hold(rd_hold), .rd_got(rd_got),
        .bus_wdata(bus_wdata), .bus_rdata(bus_rdata),
        .fifo_status(fifo_status), .hostw(hostw)
    );

    mimic_core #(.N_SM(N_SM), .LATCH(LATCH)) u_core (
        .clk(clk), .rst_n(rst_ni),
        .h_addr(bus_addr), .h_we(bus_we), .h_re(bus_re), .h_hold(rd_hold), .h_got(rd_got),
        .h_wdata(bus_wdata), .h_rdata(bus_rdata),
        .pads_in({ui_in, uio_in}), .pads_out(pads_out), .pads_oe(pads_oe),
        .host_irq(host_irq), .irq_pin_en(irq_pin_en),
        .fifo_status(fifo_status), .hostw(hostw), .hostnib(hostnib), .hostfilt(hostfilt)
    );

    assign uio_out = pads_out[7:0];
    assign uio_oe  = pads_oe;
    // uo_out[2:0] are pins 10..8 (pin 10 or the host's interrupt), except
    // while the host reads FIFO data four bits at a time: then they carry
    // the three low bits and MISO the top one (SYSCFG.HOSTNIB_R).
    wire [2:0] uo_low = {irq_pin_en ? host_irq : pads_out[10], pads_out[9:8]};
    assign uo_out  = {pads_out[15:12], miso, host_dq_en ? host_dq : uo_low};

    wire _unused = &{ena, 1'b0};
endmodule

`default_nettype wire
