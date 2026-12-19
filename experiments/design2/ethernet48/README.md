# Answer an Ethernet frame at 48 MHz

The [receiver trial](../extension/rxfast.patch) can read 10BASE-T
with the board clock at 48 MHz. This example can reply at the same
clock rate. It needs no further hardware change. It tests the digital
signals only. Keep the board clock at 40 MHz for the original program
that sends and receives.

Machine 0 runs the shipped store receiver with clock tracking on.
Machine 3 runs [tx48](tx48.pio). Machines 1 and 2 sit idle. Use the
[driver](exchange.py) after reset. Its `listen`, `poll`, `send` and
`sent` methods use the same calling convention as `StoreEthernet`.
A send can start while a frame is arriving.

| Operation | Store addresses | Frame bytes before checksum |
| --- | --- | ---: |
| Receive | 0 to 760 | Up to 1,514 |
| Send | 761 to 1,020 | 60 to 117 after padding |

A Manchester bit has two halves. The sending program writes the two
levels on the pair of output pins together, once per half bit. The
host computes the checksum and packs **four bits of the frame into one
16-bit word**. Five words hold 20 bits, four trips around the loop.
The host adds three bit times with the positive pin high and pads
the last group of words with both pins low. The end pulse needs at
least one word. The preamble, start delimiter and checksum take 24
words. That leaves 235 words for at most 117 complete bytes.

At 48 MHz, half a bit lasts 2.4 clocks. The loop rounds the time of
each write to the nearest whole clock. The ten intervals are
2, 3, 2, 3, 2, 2, 3, 2, 3, 2. The jump takes the last clock.
That is exactly 24 clocks for five bits. Each change is within 0.4
clock (8.33 ns) of the ideal time on this digital grid. The watchdog
sends a five-clock link pulse after 768,000 stalled clocks (16 ms).

## Try it

In the [tool environment](../../../docs/check-it-yourself.md), start at
the repository root and choose an unused path for the trial. The
example lives outside its checkout so the exact same Verilog,
software suite and built-in pin tests are available for comparison.

```sh
lab="$PWD/experiments/design2"
demo="$lab/ethernet48"
python3 "$lab/prepare.py" rxfast ../receiver
cd ../receiver
make -C verif/replay
PYTHONPATH="sw:sw/tests:verif/replay" python3 -m pytest -q -p recorder \
    "$demo/exercise.py" "$demo/check_timing.py"
PYTHONPATH="$demo" make -C test COCOTB_TEST_MODULES=exchange_pins
```

The [peer](line48.py) samples the first and last quarters of each
bit and checks every pad value, the end pulse and the checksum. One
negative test moves a midpoint by one clock. Another reverses a bit
without disturbing the timing or updating the checksum. The peer
must reject both. [The pin test](exchange_pins.py) writes through SPI,
connects the transmit level on pad 4 to receive pad 6 and reads the
full reply and checksum verdict through SPI. The simulation counts
clocks. It does not measure pad delay or electrical compliance.
