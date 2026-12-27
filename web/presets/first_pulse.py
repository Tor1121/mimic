# Challenge 1: 3 microseconds high, 5 low. Change only the program above.
PIN = 12
prog = programs["first_pulse"]
host.load_program(prog, 0)
cfg = SMConfig.for_program(prog)
cfg.set_set_pins(PIN, 1)              # "set pins" drives this pin
cfg.set_clkdiv(1)
host.sm_init(0, cfg)
sim.clk_hz = 1_000_000                # a slow clock, so that 1 clock is 1 microsecond
label(PIN, "your pin")
host.set_enabled(0b0001)
sim.run(200)

# ---- the check -------------------------------------------------------
parts, wave = [], sim.wave(PIN)
for level in wave:
    if parts and parts[-1][0] == level:
        parts[-1][1] += 1
    else:
        parts.append([level, 1])
parts = parts[2:-1]                   # the first and the last may be cut off
high = sorted({n for level, n in parts if level})
low = sorted({n for level, n in parts if not level})
print("high for", high, "microseconds, low for", low)
if high == [3] and low == [5]:
    print("PASS. On to challenge 2.")
else:
    print("NOT YET: it should be high for [3] and low for [5].")
