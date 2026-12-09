# The smallest program there is: three instructions, a square wave on pad 12.
prog = programs["square"]
host.load_program(prog, 0)            # into machine 0's memory

cfg = SMConfig.for_program(prog)      # wrap points and side-set from the program
cfg.set_set_pins(12, 1)               # the program's SET instructions drive pad 12
cfg.set_clkdiv(4)                     # one instruction every 4 clocks
host.sm_init(0, cfg)
host.set_enabled(0b0001)              # machine 0 runs

label(12, "square")
sim.run(200)                          # let 200 clocks pass
print("try: change set_clkdiv(4) to 2.5 and run again")
