# Two live Modbus checks on the frozen chip

The chip can receive two Modbus RTU requests at the same time.
A good checksum on either line stays good if a bit flips on the other.
Neither checksum is calculated by the host. There is no new register
and no need for the store.

The first line uses machine 0 with the original receive program and
the hardware CRC unit. Machine 1 runs a second CRC-16/MODBUS in
31 instructions. Machine 2 takes the same samples and saves the
bytes in nine instructions. Machine 3 is free.

## Try it

Start after reset with both input lines high. At a 48 MHz board
clock there are 2,500 clocks per bit at 19,200 baud. Pass the
directory containing the example programs as `examples`.

```python
from twolines import TwoLines

reader = TwoLines(host, examples, first=4, second=5, cycles=2500)
a, b = reader.poll()
```

Each list holds the complete frames since the last call. Each entry
has the bytes without the checksum and a flag saying whether the
checksum passed. Check the flag and the expected length before
acting on a message. Keep polling as bytes arrive. The two byte
queues can each hold eight words. The end marker takes one word too.
If a receiver overruns, the call raises an error. Reset before
using the receivers again.

Use the same eight data bits, no parity and one stop bit as the
shipped example. The two lines can carry different messages and
start at different times. They share a nominal baud rate. Input
pads shared with SPI are unavailable while the host is using them.

## How it works

The [program](second.pio) holds the 16-bit remainder in the output
shift register, initially all ones. It takes one low bit out. If
that bit equals the wire value, the shift alone gives the next
remainder. Otherwise it must also invert bits 0, 13 and 15. These
are the set bits of `0xA001`, the reflected polynomial.

The machine copies groups of 1, 12, 1, 1 and 1 bits into the input
shift register. It changes polarity between groups. It supplies a
one for the last group, since inverting the zero at the top of a
right shift always gives a one. It shifts the result down by 16
and copies it back. All three paths take 32 ticks per data bit.
The first sample is at tick 48 from the start bit.

After the stop bit, the wait for the next start can stall. Once the
watchdog counts 1,024 stalled ticks, one more stalled tick sends
both programs to their end instructions. The byte reader pushes
a marker. The checker pushes a remainder. It is zero for a correct
frame including its two checksum bytes. A timeout on an empty line
produces neither word.

## Tests and proof

Run from the repository root. Use absolute paths for `chip` and the
assembler `pioasm`. The tests run on both the frozen chip and the
[two-feature chip](../README.md).

```sh
lab="$PWD/experiments/design2"
p="$lab/line_crc"
make -C "$chip/verif/replay"
(
    cd "$chip/sw" || exit 1
    export PYTHONPATH="$p:.:tests"
    python3 "$p/disjoint.py"
    python3 "$p/assemble_second.py" "$pioasm"
    python3 -m pytest -q "$p/check_both.py" "$p/positions.py"
    PYTHONPATH="../verif/replay:$PYTHONPATH" python3 -m pytest -q -p recorder "$p/check_both.py" "$p/positions.py"
)
(
    cd "$chip/test" || exit 1
    PYTHONPATH="$p:../sw/tests" make WAVES=0 COCOTB_TEST_MODULES=dual_pins
)
```

[The pin test](dual_pins.py) uses the whole chip. The host runs SPI
at eight chip clocks per bit. Two transmitters have their own bit
times. They send clean frames, then one bad checksum, two bad
checksums and clean frames again. For gates, put the final netlist
in `test/gate_level_netlist.v` and pass `GATES=yes` to the last command.

To prove the two new programs, use an empty directory `work` for
each chip. Keep assertions enabled. Compare hashes and the steps
reached with [the results](results.json).

```sh
cp "$p"/formal/* "$work"
ln -s "$chip/src" "$work/src"
cd "$work" || exit 1
PYTHONPATH="$p:$chip/sw" python3 image.py
for job in stream tap skew examples
do
    sby -f two.sby "$job" || exit 1
done
for job in crc0 crc1 crc2 crc3 bytes
do
    sby -f divider.sby "$job" || exit 1
done
```

The [stream proof](formal/two.v) starts the actual machines at
instruction 3. It lets the input change on every tick, including
the one when a timeout is due. After each start, the expected
byte and its CRC are calculated from samples on ticks 48, 80,
112, 144, 176, 208, 240 and 272. The proof checks the data and time
of every push, the independent calculation and the absence of writes
to the CRC unit. It assumes there is room at every push. The `tap`
and `skew` jobs require the proof to catch a wrong inversion and a
wrong sample time. The [examples](formal/show.v) choose particular
inputs to show that both checksum verdicts are possible.

[The divider check](formal/divider.v) compares one clock from
arbitrary matching states during a program. With a nonzero integer
part and any fractional part, a divider either advances the program
by exactly one tick or holds its state. It also checks the next
divider count and fraction. A common start and equal settings keep
the byte and checksum programs together. The comparison covers
each of the 16 input choices. It excludes forced instructions,
machine restarts and writes to configuration during a frame.

These digital checks omit pad delays, serial transceivers, framing
errors and compliance testing. A correct checksum does not establish
that a frame was intended for this device.
