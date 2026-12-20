# Send a full Ethernet frame with a 48 MHz board clock

A 1,514-byte frame now fits in the **existing memory**. The earlier
[48 MHz sender](../ethernet48) stored the level of the line at every
clock. It could send 117 bytes. This program stores the frame and lets
the line coder make the levels. It runs on the frozen hardware as well
as on the [two-feature version](../README.md).

## Where the timing comes from

One bit on a 10 Mbit/s line lasts 4.8 clocks at 48 MHz. A Manchester
sender needs two ticks per bit. That comes to 2.4 clocks per tick,
which the divider cannot represent exactly as a binary fraction.
Five half bits need exactly twelve clocks.

Machine 1 changes interrupt flag 7 every twelve clocks. Machine 3 sees
the flag on input 23. It uses a divider of 2.5. Each edge restarts it, so
it ticks on clocks 0, 2, 5, 7 and 10, then starts again at 12. Those
are the nearest clock edges to the ideal times. This bounds the
rounding error to 0.4 clocks (8.33 ns) without letting it build up.
The flag stays inside the chip. It needs no wire between pads.

The [two programs](pace.pio) use 2 and 19 instructions. With the
programs running, setting interrupt flag 4 requests one frame.
Machine 3 takes a bit count minus one, then sends data in groups of
16 bits. The low bit goes first. It sends the end pulse, releases the
pins and discards any padding in the last word. While waiting for a
command it can send a five-clock link pulse about every 16 ms.

## Use it

Start after reset. The [driver](paced.py) owns machines 1 and 3, flags
4 and 7, the line coder, the transmit stream and two consecutive output
pads. Give it a frame starting with the destination address. The host
adds padding, preamble, delimiter and checksum. The call returns after
requesting transmission. Check `sent()` before reusing the pins.

```python
from mimic.sim import Sim
from paced import Paced48

chip = Sim()
port = Paced48(chip.host, td=4, pulse_ticks=None)
port.send(bytes(1514))
chip.run(59000)
assert port.sent()
```

For reception at 48 MHz use the two-feature chip and supply a separate
receive pad and the directory of PIO examples. See [the full ping](ping.py).
This also uses machine 0, the receiver, its checksum unit and receive
stream. Call `listen()` to arm the receiver. A successful `poll()` takes
the frame out of the store. Read the checksum verdict before acting on it.

While listening, 761 of the 1,024 words belong to the receiver. The
remaining 263 words hold 526 bytes. The transmitter needs eight bytes
for the preamble and delimiter and four for the checksum, leaving
**514 bytes**. This allows a short answer while waiting for another
request. Send a longer reply after reading the request. Wait until
the sender finishes before listening again. Neither function queues
a second frame for later.

## Run the checks

Start in the repository root. Set `chip` to the absolute path of a
[staged two-feature checkout](../README.md) in the test environment.
Use its own replay binary. The frozen chip can run `send.py`, `phases.py`
and `lengths.py` without the receiver.

```sh
lab="$PWD/experiments/design2"
p="$lab/paced48"
make -C "$chip/verif/replay"
(
  cd "$chip/sw" || exit 1
  export PYTHONPATH="$p:$lab/ethernet48:.:tests"
  python3 "$p/assemble_both.py" pioasm
  python3 -m pytest -q "$p/send.py" "$p/ping.py" "$p/phases.py"
  PYTHONPATH="../verif/replay:$PYTHONPATH" python3 -m pytest -q -p recorder "$p/send.py" "$p/ping.py" "$p/phases.py"
  PYTHONPATH="../verif/replay:$PYTHONPATH" python3 -m pytest -q -p recorder "$p/lengths.py"
)
```

The [independent reader](../ethernet48/line48.py) samples the first
and last quarters of each bit, verifies every half-bit boundary and
checks the residue over the frame including its checksum. Stopping
the timing marks deliberately fails the reader. The size sweep sends
one deterministic payload of each length. It checks a word just below
the packet for an overrun. The phase checks try all 24 launch clocks
and 48 starts around a link pulse.

This is a digital result. It says nothing about the electrical signal,
the physical interface to a cable or an Ethernet conformance test.

## Prove the spacing

Use an unused directory `proof`. Generating the image calls the driver,
including the real assembler and register setters. Compare the resulting
hash with [the record](proof.json) before checking the two machines.

```sh
mkdir "$proof"
(
  cd "$proof" || exit 1
  cp "$p/formal/pace.sby" "$p/formal/pace_check.v" .
  ln -s "$chip/src" src
  PYTHONPATH="$chip/sw:$p" python3 "$p/formal/image.py"
  sha256sum image.vh
  for task in cadence finish drift polarity
  do
    sby -f pace.sby "$task" || exit 1
  done
)
```

[The proof](formal/pace_check.v) starts two `mimic_sm` instances
together after reset. The command can arrive on any clock. The length
field can select 1 to 65,536 bits. The checker counts how many words the
sender should take, tracks the valid bits in each and checks every write
to the two outputs and their enables against a separate clock counter.
The last word can be full or partial. The sender must finish the pulse,
release the pins and return to the wait instruction with its shifter
empty.

The `cadence` task uses induction. The two covers in `finish` require an
actual return to idle, once with a whole word and once with just one bit
from the last word. The `drift` and `polarity` tasks **must fail** their
assertions. They turn off synchronization and Manchester coding in turn.
The task file marks those failures as expected.

The proof assumes a header followed by exactly enough payload words,
available on demand. It covers one command with the idle pulse disabled.
It does not prove the memory stream's service time, calculate the
checksum or simulate the connection to a cable.

## Answer the first ping

[The live check](linux_link.py) uses the repository's TAP interface
and packet handler on Linux. It needs a fresh network namespace,
the TAP device, `ip` and `ping`. The command below creates a temporary
private link. It has no external interface. The check uses the ordinary
SPI host, with eight chip clocks per SPI bit.

```sh
(
  cd "$chip/sw" || exit 1
  export PYTHONPATH="$p:$lab/ethernet48:../verif/linux:../verif/replay:.:tests"
  unshare --user --map-root-user --net --fork --kill-child --pid --mount-proc \
    python3 -m pytest -q -p recorder "$p/linux_link.py"
)
```

The kernel sends an ARP request to learn the chip's address.
The host reads that request and arms the receiver again **before**
sending the short answer. The model places the kernel's 1,514-byte
echo request on the simulated line 9,600 ns after the end pulse of
the ARP reply. The model clock pauses while waiting for the kernel.
The test requires a reply to the first request and checks that the
kernel received it once. Only this simulation uses a live kernel.
The Verilog replay receives the same sampled input history.

## Check the pins on a maximum frame

Run [the pin test](pace_pins.py) on the two-feature version. It uses
a separate frame generator. It sends an echo request at −100 parts
per million with 6 ns of jitter and checks the echoed payload, both
addresses, both Internet checksums, the Ethernet checksum, every
half bit and the output enables. The host reads and writes through SPI.
One clock is 20,834 ps, rounded to give two equal halves.

```sh
(cd "$chip/test" && PYTHONPATH="$p:$lab/ethernet48:../sw/tests" make WAVES=0 COCOTB_TEST_MODULES=pace_pins)
```

For a routed netlist supply `test/gate_level_netlist.v` as in the
[other pin tests](../README.md), clean the simulation build and add
`GATES=yes`. These pin tests run without delay annotation.

## Can the memory feed the sender?

[The second proof](formal/service.v) uses the unmodified memory controller.
It starts a normal 16-bit transmit stream. When the transmit queue has
space and words remain, a transfer must occur within 16 clocks if the
space stays available. The proof also checks that a receive write never
reaches the transmit area. With reception enabled, transmit reads start
at word 761 or later. With it off, the lower limit is word 261.

The proof permits up to eight receive words already waiting, then up to
three more in any sixteen clocks. The FIFO model counts accepted arrivals.
The host can use the core bus for ordinary status reads on any two of
four clocks. There are no host writes during the stream, no new page and
no table lookup. The test leaves transmit backpressure free. It checks
the addresses and the time of each transfer. The memory contents and
the actual FIFO implementations are outside this proof.

A 16-bit data word occupies at least 76 clocks on the line. The two
proofs explain the spacing and the service time separately. The replay
and pin tests exercise startup and the real queues together.

Use the same `proof` directory and the `src` link above.

```sh
(
  cd "$proof" || exit 1
  cp "$p/formal/service.sby" "$p/formal/service.v" .
  for task in supply load flood overlap
  do
    sby -f service.sby "$task" || exit 1
  done
)
```

`supply` checks the bound by induction. `load` reaches the last allowed
clock with a 263-word transmission. `flood` feeds the receiver a word
every clock. `overlap` requests 264 words while listening. Both must
fail. The [record](service.json) includes their witnesses.
