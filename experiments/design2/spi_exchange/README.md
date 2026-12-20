# A 20-byte SPI exchange on one machine

Use [this program](spi_burst.pio) for a burst whose reply is known
in advance. In mode 0 it can send and receive up to **160 bits**
with no host service between the ends of the transfer. Each queue
holds four 32-bit words, and each shift register holds another.
There is no use of the memory or of the other three machines.

The ordinary SPI target puts each byte in a separate word. It can
stay armed across transfers. This one needs the host after every
transfer, including a short one. With a 48 MHz chip clock, allow
at least eight chip clocks each for SCK high and SCK low. That
gives a maximum of 3 MHz with equal halves.

## Using it

[The driver](burst.py) defaults to machine 0 and pads 0, 1, 2 and
3 for MOSI, SCK, active-low select and MISO. Reserve the machine and
the pins, turn off other writers to them and use the default input
synchronizers. Start from a reset machine with empty queues.

```python
from burst import Burst

device = Burst(host)
device.arm(b"OK")
# The external controller can now make one transfer.
result = device.poll()
```

1. Hold SCK low and select high until arming finishes. The driver
   loads the first reply word by instruction and queues the rest.
   Unused reply bytes are 0xff.
2. Lower select at least 12 chip clocks before the first rising SCK
   edge. Send the high bit first. Change MOSI while SCK is low, hold it
   through SCK high and read MISO on each rising edge. You can pause
   with SCK in either state. Give an empty selection at least 12 clocks.
3. Raise select on or after the last falling edge. Leave SCK low
   and select high for 32 clocks before another device takes the
   wire. The watchdog makes the machine check for the end of the
   transfer even if the controller stops in the middle of a byte.
4. Poll until the result is available. Only poll between transfers
   if you want to leave the host bus idle during the transfer. A
   result of `None` means that the machine is still waiting. A
   finished result gives the complete bytes, the number of extra
   bits and those bits in the low end of an integer. A 161st clock
   raises `BufferError` at collection. Arm again for another transfer.

## Checking it

Set `chip` to an absolute path to a prepared chip and `pioasm` to
the second assembler. Run once on each chip from the repository root.

```sh
p="$PWD/experiments/design2/spi_exchange"
make -C "$chip/verif/replay"
(
    cd "$chip/sw" || exit 1
    export PYTHONPATH="$p:.:tests"
    python3 "$p/assemble_burst.py" "$pioasm"
    python3 -m pytest -q "$p/check_burst.py" "$p/edges.py"
    PYTHONPATH="../verif/replay:$PYTHONPATH" python3 -m pytest -q -p recorder "$p/check_burst.py" "$p/edges.py"
)
(
    cd "$chip/test" || exit 1
    PYTHONPATH="$p:../sw/tests" make WAVES=0 COCOTB_TEST_MODULES=burst_pins
)
python3 "$p/timing.py"
```

[The controller tests](check_burst.py) use the same controller as
the existing SPI target tests. [The edge cases](edges.py) check
every transfer length at the minimum period and include the two
earlier programs. The [pin test](burst_pins.py) loads the chip over
its host SPI port and clocks the target through separate pins. It
checks MISO a chip clock before each rising edge and again at the
edge. To check a routed netlist put it at
`test/gate_level_netlist.v` and add `GATES=yes` to the make command
in the test directory.

## Why a pause matters

A wait that lasts long enough sends the machine to a short routine
to check select. An SCK edge can arrive while the machine is there.
[The search](formal/sweep.py) starts with one word already loaded
and four in the queue. For each high or low part of the bit it
follows every possible pause until no more states appear. It checks
which bit is on the wire, when MOSI is sampled and when each word
moves between a queue and a shift register. It tries a stop after
each length, even just as SCK falls.

The search counts at the machine inputs. With eight clocks per half
it needs each reply bit ready at least three clocks before the
machine sees the rising edge. Two clocks account for the input
synchronizers. One remains for the controller in this digital model.
Seven clocks per half can lose that last clock. The latest release
takes 28 machine clocks after select reaches the machine. Allow
another two to reach it through the synchronizers.

Use a fresh empty directory `work` to check the transition rules.

```sh
cp "$p"/formal/*.py "$p"/formal/burst.v "$p"/formal/burst.sby "$work"
ln -s "$chip/src" "$work/src"
cd "$work" || exit 1
PYTHONPATH="$p:$chip/sw" python3 image.py
for job in transfer bit refill
do
    sby -f burst.sby "$job" || exit 1
done
```

[The machine check](formal/burst.v) compares the real machine
against [one step of the pause search](formal/steps.py) with free
data, pin inputs, watchdog count and queue levels. It checks the
requests this clock and the state at the next clock. It assumes a
running machine with no forced instruction, a populated output
register when shifting, space for the input bit or word, and the
default pins. The search checks the space and refill conditions for
the whole transaction. The other two jobs must fail. One sends the
wrong end of the word and one disables automatic refill.

[The results](results.json) record the program, proofs, recordings,
pins and layout hashes. This is a digital timing check. It does not
model analog input uncertainty, pad delays or a shared bus with a
second device driving too soon.
