# Two readers of one RX FIFO

From the repository root with Icarus Verilog on PATH, run

```sh
iverilog -g2012 -Isrc -s race -o /tmp/race verif/formal/queue/race.sv src/*.v
vvp /tmp/race
vvp /tmp/race +stream
```

Success **reproduces the fault**. The bench drives only pins from reset,
with four chip clocks per SCK half and HOSTW set to one byte. Internal
probes show who took each word. GPIO0 releases a waiting machine.

* TXLINK case. SPI samples 1 at clock 5265. A PULL makes room in TX1
  at 5268. The link takes 1 at 5269. The host pops 2 at 5273.
* STREAM_RX case. SPI samples 1 as the one-word stream takes it at
  3369. The host pops 2 at 3377.

Both return 01 on MISO and leave RX0 empty. The host never sees 2.
