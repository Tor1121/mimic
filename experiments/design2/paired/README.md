# Send and receive a full frame together

An outgoing Ethernet reply and a new request can both be 1,514 bytes
before the checksum. The trick is to **read a word long before the
incoming frame needs to write it**. This uses the same 1,024 words as
the rest of the chip. It cannot store two full frames for later.

Start with the [two-feature chip](../README.md) at 48 MHz, freshly
reset. Supply the directory with the example programs. The sender
uses machines 1 and 3, the receiver uses machine 0. Leave the fourth
machine idle. This example uses one pin for receive and two pins for
transmit.

```python
from mimic.peers_eth import Cable
from mimic.sim import Sim
from pair48 import Pair48
from util import EXAMPLES

line = Cable(sample_ns=500 / 48)
def sample():
    return line.sample() << 6

chip = Sim(mid=sample, pads=sample)
pair = Pair48(chip.host, bytes([37]) * 1514, td=4, rd=6, examples=EXAMPLES)
pair.start()
line.send(bytes([114]) * 1514)
chip.run(61000)
assert pair.poll() == (bytes([114]) * 1514, True)
```

## Why the order matters

1. [Prepare](pair48.py) loads the end of the store with the outgoing
   frame and supplies its length. It starts both memory streams with
   their programs still waiting. The sender gets a head start of at
   least two words in its queue.
2. `start()` sets interrupt flags 4 and 5 with **one bus write**.
   The receiver can now take the next complete frame. The sender
   begins immediately. No packet already under way is promised.
3. Call `poll()` until it returns a frame and a checksum verdict.
   Discard a bad frame. Until both directions finish, the driver reads
   only interrupt status and the two program counters. It leaves three
   clocks free before each read. The driver needs an idle callback or
   an SPI bus slow enough to give these gaps between accesses. The pin
   check uses eight chip clocks per SPI bit and explicit waits.

There is one frame per direction. The host cannot read a partial
result, arm the receiver separately or touch the memory during a
transfer. With no incoming packet the receiver can keep waiting.
Reset before using this driver again, or to abandon a transfer.
This mode keeps idle link pulses off. For a receiver already listening,
use [the separate buffers](../paced48) and the 514-byte limit instead.

## Why this fits

The largest outgoing frame takes 763 words starting at 261. The
incoming frame can take 761 words starting at zero. That makes
500 shared addresses. The [timing proofs](../schedule) leave at
least 18,608 clocks between using an outgoing word and writing its
replacement. The [test](check_pair.py) watches decisions in the
memory controller to check every address in a transfer. It excludes
the read-ahead done for the host. An early start for the receiver
breaks the bound and corrupts the outgoing checksum.

## Run the tests

Use an absolute path for the two-feature checkout in `chip`. Run the
model first and then repeat its inputs on the Verilog. The tests
also check an odd final byte, bad checksums, a late packet and all
24 launch phases of the [timing marks](../paced48/pace.pio).

```sh
lab="$PWD/experiments/design2"
p="$lab/paired"
make -C "$chip/verif/replay"
(
    cd "$chip/sw" || exit 1
    export PYTHONPATH="$p:$lab/paced48:$lab/ethernet48:.:tests"
    python3 -m pytest -qs "$p/check_pair.py" "$p/paired_phases.py"
    PYTHONPATH="../verif/replay:$PYTHONPATH" python3 -m pytest -qs -p recorder "$p/check_pair.py" "$p/paired_phases.py"
)
(
    cd "$chip/test" || exit 1
    export PYTHONPATH="$p:$lab/paced48:$lab/ethernet48:../sw/tests"
    make WAVES=0 COCOTB_TEST_MODULES=pair_pins
)
```

For gates, place the routed netlist in `test/gate_level_netlist.v`
and add `GATES=yes` to the last command. The [pin test](pair_pins.py)
reads a reply and sends the next request on independent lines.
It checks the data in both directions, including the checksums.
It does not establish link negotiation, pad timing or electrical
compliance.
