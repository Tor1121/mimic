# Watch a two-bit address bus

One machine can keep **80 requests** while also holding four
transmit words. If it uses both queues for input it keeps **144**.
No host service or store access is needed while the bus is active.
Each entry is just the two address bits. There are no timestamps
or individual queue level flags for the entries.

Two machines can answer addresses 1 and 2 and the last machine
can receive a 10 Mbit/s frame at the same time on the combined
chip. The [logger](observe.pio) itself runs on the frozen chip too.

## Use

Put the low address bit on pad 2, the next on pad 3 and the active
low strobe on pad 7. Use the default synchronizers. Reserve one
machine, its queues and its program space. Keep the three pins as
inputs. Start after reset with the strobe high.

```python
from addresses import Recorder

capture = Recorder(host, sm=3, joined=False)
capture.arm()
# Run the bus transactions here.
values, excess = capture.stop()
```

Use `joined=True` for 144 requests. Keep the strobe high until
`arm()` returns. Leave the machine running without interference.
Make sure each strobe is low for at least two chip clocks with the
address stable, then high for at least six clocks. Leave it high
throughout `stop()`. On the example bus with two responders, use
12 clocks low and 12 clocks high to allow time to read each reply.

The driver gives the complete ordered prefix. The loss flag is
true if any later request arrived. It does not count how many
were lost. Arming clears both queues, so put transmit data in
after arming if the queues are separate. The logger leaves those
words alone.

## Why the limit is 80 or 144

The machine waits for low, takes two bits and waits for high.
After every 16 pairs it reads the receive queue level. If there is
room, it pushes one full word. Otherwise the last 16 pairs stay
in the input shift register. The next request sends the program to
a loop the host can recognize. No saved word is overwritten.

A partial last word stays in the same shift register. The driver
uses the hardware bit count to recover its length. After the bus
is idle, it waits ten clocks, stops the machine and reads the
queue and that last word. When all five or nine words are full,
the last word has 32 valid bits.

## Reproduce

Set `chip` to the absolute path of a prepared chip, and `pioasm`
to the other assembler. From the experiment checkout run the
following on both chips.

```sh
p="$PWD/experiments/design2/addresses"
make -C "$chip/verif/replay"
(
    cd "$chip/sw" || exit 1
    export PYTHONPATH="$p:.:tests"
    python3 "$p/assemble_log.py" "$pioasm"
    python3 -m pytest -q "$p/check_addresses.py" "$p/short_strobes.py"
    PYTHONPATH="../verif/replay:$PYTHONPATH" python3 -m pytest -q -p recorder "$p/check_addresses.py" "$p/short_strobes.py"
)
```

[These tests](check_addresses.py) try every length from zero to
one past the limit. They also try each machine through the SPI
host, long pauses and stopping during a strobe. [Two short
strobes](short_strobes.py) show how a wrong address can be recorded
after a full word if one of the minimum times is shortened.

On the combined chip, also run the frame and responder tests.

```sh
(
    cd "$chip/sw" || exit 1
    export PYTHONPATH="$p:.:tests"
    python3 -m pytest -q "$p/record_bus.py"
    PYTHONPATH="../verif/replay:$PYTHONPATH" python3 -m pytest -q -p recorder "$p/record_bus.py"
)
(
    cd "$chip/test" || exit 1
    PYTHONPATH="$p:../sw/tests" make WAVES=0 COCOTB_TEST_MODULES=capture_pins
)
```

[The combined exercise](record_bus.py) uses the address responders
on pads 0 and 1 and the frame input on pad 6. It uses direct and
SPI register access. [The pin test](capture_pins.py) uses SPI only.
To check a routed netlist put it at `test/gate_level_netlist.v` and
add `GATES=yes` to make. The tests do not change the programs used
by the existing address and Ethernet examples.

## Check every legal strobe sequence

Use a fresh empty directory `work` for each chip.

```sh
cp "$p"/formal/{capture.v,capture.sby,image.py} "$work"
ln -s "$chip/src" "$work/src"
cd "$work" || exit 1
PYTHONPATH="$p:$chip/sw" python3 image.py
for job in always wide early examples
do
    sby -f capture.sby "$job" || exit 1
done
```

[The proof](formal/capture.v) starts with an empty queue after
reset and takes the synchronized inputs as given. It allows both
queue depths, every address and arbitrarily long pauses. It counts
falling strobes independently. It compares each push, the partial
word, its bit count and the final loss indication. The machine must
never pop a transmit word or write a pin. Queue contents after a
push and host reads are outside the proof.

The `wide` job takes three bits by mistake. The `early` job tests
for three receive words where the program needs four. Both must
fail. Only the latter and the two examples use a fixed stream of
two clocks low and six high. The examples reach the first extra
request at both capacities. [The results](results.json) identify
the tested sources, recordings, proof steps and netlists.
