# Machine 0 sends two letters as a UART; machine 1 receives them.
CLK, BAUD = 24_000_000, 1_000_000
TX, RX = 12, 1                        # two of the chip's sixteen pads
wire(TX, RX)                          # a wire on the desk from one to the other
label(TX, "TX")
label(RX, "RX")
sim.clk_hz = CLK

tx = programs["uart_tx"]              # four instructions
host.load_program(tx, 0)
cfg = SMConfig.for_program(tx)
cfg.set_out_shift(True, False, 32)    # low bit first, no automatic refill
cfg.set_out_pins(TX, 1).set_sideset_pins(TX)
cfg.set_clkdiv(CLK / (8 * BAUD))      # the program takes 8 ticks a bit
host.sm_init(0, cfg)

rx = programs["uart_rx"]
host.load_program(rx, 1)              # every machine has a memory of its own
cfg = SMConfig.for_program(rx)
cfg.set_in_pins(RX).set_jmp_pin(RX)
cfg.set_in_shift(True, False, 32)
cfg.set_clkdiv(CLK / (8 * BAUD))
host.sm_init(1, cfg)

host.set_enabled(0b0001)              # the transmitter first: its line goes high, a UART's idle level
sim.run(40)
host.set_enabled(0b0011)              # then the receiver as well
for letter in b"Hi":
    host.put(0, letter)               # into machine 0's queue; the program sends it
sim.run(600)

while not host.rx_empty(1):
    print("machine 1 received", repr(chr(host.get(1) >> 24)))
