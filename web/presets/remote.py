# Challenge 2: send three commands as a Sony remote control does (SIRC, 12 bits).
#   start      high 2400 us, low 600 us
#   a bit 1    high 1200 us, low 600 us
#   a bit 0    high  600 us, low 600 us      12 bits, lowest bit first
# A real remote also blinks the light at 40 kHz while it is "high". Leave that out.
PIN = 12
COMMANDS = [0b000010010101, 0b000010010000, 0b101001101011]
prog = programs["remote"]
host.load_program(prog, 0)
cfg = SMConfig.for_program(prog)
cfg.set_set_pins(PIN, 1)              # "set pins" drives this pin
cfg.set_out_shift(True, False, 32)    # lowest bit first
cfg.set_clkdiv(10)                    # one instruction is 10 clocks, 100 microseconds
host.sm_init(0, cfg)
sim.clk_hz = 100_000                  # 1 clock is 10 microseconds
label(PIN, "remote")
host.set_enabled(0b0001)
sim.run(300)
for command in COMMANDS:
    host.put(0, command)
    sim.run(4_500)                    # a remote sends one command every 45 ms

# ---- the check: a receiver that knows only the table above -----------
parts, wave = [], sim.wave(PIN)
for level in wave:
    if parts and parts[-1][0] == level:
        parts[-1][1] += 10            # microseconds
    else:
        parts.append([level, 10])


def close(n, want):
    return abs(n - want) <= want * 0.1


got, problem, k = [], None, 1 if parts[0][0] == 0 else 0
while k < len(parts) and problem is None:
    if not close(parts[k][1], 2400):
        problem = "a start should be high for 2400 us, this one is %d" % parts[k][1]
        break
    bits, k = [], k + 1
    while k < len(parts):
        low = parts[k][1]
        k += 1
        if len(bits) == 12 and low > 2000:
            break
        if not close(low, 600):
            problem = "after %d bits it is low for %d us, it should be 600" % (len(bits), low)
            break
        if k == len(parts):
            problem = "the signal ends after %d bits" % len(bits)
            break
        high = parts[k][1]
        k += 1
        if not (close(high, 600) or close(high, 1200)):
            problem = "bit %d is high for %d us, it should be 600 or 1200" % (len(bits), high)
            break
        bits.append(1 if close(high, 1200) else 0)
    if problem is None:
        got.append(sum(b << n for n, b in enumerate(bits)))
print("sent:    ", [format(c, "012b") for c in COMMANDS])
print("received:", [format(c, "012b") for c in got])
if problem:
    print("NOT YET:", problem + ".")
elif got != COMMANDS:
    print("NOT YET: the receiver read something else.")
else:
    print("PASS. That is a remote control message, bit for bit.")
