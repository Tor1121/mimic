// The core with its ports brought out, for verif/replay: a compiled
// simulation that is given, clock by clock, what a test gave the reference
// model, and must drive the pads and answer the host as the model did.
`default_nettype none

module replay_top (
    input  wire        clk,
    input  wire        rst_n,
    input  wire [6:0]  bus_addr,
    input  wire        bus_we,
    input  wire        bus_re,
    input  wire [31:0] bus_wdata,
    output wire [31:0] bus_rdata,
    input  wire [15:0] pads_in,
    output wire [15:0] pads_out,
    output wire [7:0]  pads_oe
);
    wire        host_irq, irq_pin_en;
    wire [7:0]  fifo_status;
    wire [11:0] hostw;
    wire [1:0]  hostnib;

    mimic_core #(.N_SM(4), .LATCH(0)) dut (
        .clk(clk), .rst_n(rst_n),
        .h_addr(bus_addr), .h_we(bus_we), .h_re(bus_re), .h_hold(1'b0), .h_got(1'b1),
        .h_wdata(bus_wdata), .h_rdata(bus_rdata),
        .pads_in(pads_in), .pads_out(pads_out), .pads_oe(pads_oe),
        .host_irq(host_irq), .irq_pin_en(irq_pin_en),
        .fifo_status(fifo_status), .hostw(hostw), .hostnib(hostnib)
    );
endmodule

`default_nettype wire
