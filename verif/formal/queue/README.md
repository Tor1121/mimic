# Two readers of one RX FIFO

From the repository root with Icarus Verilog on PATH, run

```sh
iverilog -g2012 -Isrc -s race -o /tmp/queue_race verif/formal/queue/race.sv src/*.v
vvp /tmp/queue_race
vvp /tmp/queue_race +stream
```

The host returns word 1 and the other reader gets word 2. The bench drives
only pins from reset, with four chip clocks per SCK half and HOSTW set to
one byte. Internal probes show who took each word. GPIO0 releases a waiting
machine.

**In the chip before December 27 both readers got word 1, and word 2 was
lost.** Run the same bench on `src/` of commit `8878345` to see it fail.

* TXLINK case, older chip. SPI samples 1 at clock 5265. A PULL makes room in
  TX1 at 5268. The link takes 1 at 5269. The host pops 2 at 5273.
* STREAM_RX case, older chip. SPI samples 1 as the one-word stream takes it
  at 3369. The host pops 2 at 3377.
