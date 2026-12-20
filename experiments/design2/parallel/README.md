# Five to fifteen UART outputs from one machine

One machine can send up to 15 different messages at the same time.
The lines share a baud rate, a start bit and a stop bit. The other
three machines stay free. To put each line on its own schedule,
use a machine per line.

## Use

Start after reset. Choose consecutive outputs starting at `first`.
The driver skips output 11 because the chip uses it for SPI MISO.
While using 8 to 10, leave the host interrupt pin and four-bit
reads off. The driver rejects a conflict at launch. Leave the pin
settings alone while sending. The host may use ordinary SPI.

```python
from lanes import ParallelTx

tx = ParallelTx(host, first=0, count=5, cycles=417)
tx.send([b"Hi", b"42", b"AB", b"OK", b"XY"])
```

At 48 MHz this takes 417 clocks per bit, within 0.1% of 115,200 baud.
The driver sets each line high before starting. A port listens for
a low start bit, then takes eight data bits in order from the least
significant, then checks for a high stop bit. Leave time for the
receiver to see idle before the first start.

Use one nonempty message per output. The messages must have equal
lengths. The eight-word queue holds two bytes per output. For more,
pass `address=0` to `send` and reserve eight 16-bit words per byte
position in the store. The largest transfer takes 128 bytes per
output and starts at address zero. It needs the entire store and
its transmit stream. Set up the receiver and other uses of memory
so they do not overwrite this region.

Wait for `tx.done()` before calling `send` again. It reports that
the stop bit has begun. Keep the lines high for at least one whole
bit before reassigning them. The machine enforces that interval for
the next transmission. If it has to wait for data, the interval
can be longer.

## Why the queue cannot run dry in a character

[The driver](lanes.py) takes bit 0 of every byte into the first row,
bit 1 into the second and so on. Two rows fit in one queue word.
The program sends a row with one instruction. Output 11 has a gap
in the row. The SPI port still drives its own bit there.

[The program](parallel_tx.pio) holds the first word before it asks
how many words are left. Three more must be ready. Only then does
it send the start bit. This makes it safe for the host to pause
without warning. The whole character is already on the chip.

At four ticks per bit the 14 instructions include the check for a
short queue. While data is ready, the four ticks of the stop bit
are enough to set the pins high, get a word if needed, count the
queue and jump. With an integer number of chip clocks per bit, the
divider needs at most quarters of a clock. Four ticks always take
the requested number of clocks.

## Test and prove

Run from the repository root. Use absolute paths for `chip` and
the second assembler `pioasm`. Use either the frozen chip or the
[two-feature chip](../README.md).

```sh
lab="$PWD/experiments/design2"
p="$lab/parallel"
make -C "$chip/verif/replay"
(
    cd "$chip/sw" || exit 1
    export PYTHONPATH="$p:.:tests"
    python3 "$p/assemble_tx.py" "$pioasm"
    python3 -m pytest -q "$p/check_lanes.py" "$p/five.py"
    PYTHONPATH="../verif/replay:$PYTHONPATH" python3 -m pytest -q -p recorder "$p/check_lanes.py" "$p/five.py"
)
(
    cd "$chip/test" || exit 1
    PYTHONPATH="$p:../sw/tests" make WAVES=0 COCOTB_TEST_MODULES=lanes_pins
)
```

[The pin test](lanes_pins.py) checks five outputs and then all
15. While all 15 are sending, it reads the ID through SPI. To use
the routed chip put the final netlist at `test/gate_level_netlist.v`
and add `GATES=yes` to the last command.

Use an empty directory `work` for each proof.

```sh
cp "$p"/formal/* "$work"
ln -s "$chip/src" "$work/src"
cd "$work" || exit 1
PYTHONPATH="$p:$chip/sw" python3 image.py
for job in always early shift examples
do
    sby -f lanes.sby "$job" || exit 1
done
```

[The proof](formal/lanes.v) uses the actual machine with a queue
model. It checks the times and values of all pin writes against the
words taken from the queue. The initial number of queued words can
be zero through eight. Data can arrive at any time. A full queue
ignores a write. Only this machine can take words. The divider and
the output range are free within the limits of the driver. The
check assumes a running machine with fixed settings and no host
instructions.

The `early` and `shift` jobs require a failure. The first changes the
test for three waiting words to two. The second takes only eight bits
from one row. The examples show that a slow refill and two successive
characters are both possible. [The record](results.json) lists the
inputs, steps, recordings and layouts.

The proof starts at the machine's input and ends at its requests to
write the pins. It does not prove the host packing, external receivers
or the electrical limits of 15 outputs switching at once.
