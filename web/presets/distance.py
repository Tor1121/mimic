# Challenge 3: measure how long the sensor's answer lasts.
# Push one number for each measurement. The script reads it as a count DOWN from
# 0xFFFFFFFF in steps of 2 microseconds (two instructions a turn): after 100 us
# it should be about 0xFFFFFFFF - 50.  "mov x, ~null" fills x with ones.
TRIGGER, ECHO = 12, 1
LENGTHS = [580, 1160, 2900, 238]      # microseconds: 10, 20, 50 and 4 centimetres
prog = programs["distance"]
host.load_program(prog, 0)
cfg = SMConfig.for_program(prog)
cfg.set_set_pins(TRIGGER, 1)          # "set pins" drives the trigger
cfg.set_in_pins(ECHO)                 # "wait 1 pin 0" looks at the answer
cfg.set_jmp_pin(ECHO)                 # and so does "jmp pin"
cfg.set_clkdiv(1)
host.sm_init(0, cfg)
sim.clk_hz = 1_000_000                # 1 clock is 1 microsecond
label(TRIGGER, "trigger")
label(ECHO, "answer")
host.set_enabled(0b0001)
sim.run(50)

# ---- the sensor, and the check ---------------------------------------
good = 0
for length in LENGTHS:
    host.put(0, 0)                    # ask for a measurement
    started = high = 0
    for _ in range(200):              # the sensor waits for the trigger to end
        sim.run(1)
        if sim.out[-1] >> TRIGGER & 1:
            high += 1
        elif high:
            break
    if not 10 <= high <= 12:
        print("NOT YET: the trigger is high for %d us, it should be 10." % high)
        break
    sim.run(450)
    sim.pads_in = 1 << ECHO
    sim.run(length)
    sim.pads_in = 0
    sim.run(100)
    if host.rx_empty(0):
        print("NOT YET: nothing was pushed for an answer of %d us." % length)
        break
    us = 2 * (0xFFFFFFFF - host.get(0))
    print("answer of %4d us, you measured %d us, %.1f cm" % (length, us, us / 58))
    if abs(us - length) > 8:
        print("NOT YET: it may be at most 8 us off.")
        break
    good += 1
if good == len(LENGTHS):
    print("PASS. Now pick a protocol of your own.")
