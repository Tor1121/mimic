# Read eight channels across one wire

Download [Pulse link](link.html) and open it in a recent browser.
The initial view shows a recording. Select **Load both chips** to
run two copies of E1 locally. Enter a model number from 1 to 63
and eight channel values from 1 to 2046. Send a frame, then vary
any channel and send another without resetting the chips. The
browser can save the samples and the serial readback for each frame.

## Try the last two zeros

Select model 62 and leave every channel at 1024. The check ends in
`BDDF`, so the sender inserts a zero after the last five one bits.
Pulse numbers start at zero. Reading eight pulses at 153 gives
`3F`. Reading at 154, the start of the actual closing flag, gives
`7E`. The [independent annotation](../tx/evidence/clean/native.txt)
flags that ending. Both our direct pulse reader and the receiving
chip account for the inserted zero. The receiver reports IRQ
`18` in hex, and the check residue is zero.

Reset and select **One bit changed** before booting. The sender
runs the same serial program with one instruction bit changed.
With the same inputs, the payload now starts with `FE`, the
transmitted check remains `BDDF`, and the receiver returns
IRQ `1C` and residue `E53A`. You can read the received bytes even
when the receiver rejects a message.

## What runs together

Each [simulated package](chips.js) starts at reset. The machines
load through the serial port. The clocks align at the beginning
of the first slot, after the two independent startup sequences.
For each subsequent 432,000 clocks the sender sees four data
pins and a strobe during the first 2,048 clocks. Its serial host
stays idle. Each cycle the receiver sees the value of GPIO 5 at
the sender on its own GPIO 0. Both run at 48 MHz.

The receiver finishes the check before its host reads anything.
At clock 240,000 in each slot, the host spends 5,796 clocks
[reading and rearming](receive.js). Twelve reads include the
interrupts, program counters and five FIFO words. Seven writes
arm the next message. The same commands run for correct and
altered frames. The receiver does need this service between
messages. The browser stops simulated time between slots.

The offline page runs the compiled digital circuit in a worker.
The [wire decoder](line.js) reads the pin samples independently
of [the receiver](../rx) and compares them with the five words
read over SPI. No decoded payload passes from the user interface
to the receiving chip. The exercise does not cover electrical
noise, unrelated oscillators, real-time throughput of a host
or the RF link.

## Repeat the comparison

The [paired results](evidence/pair.json) cover two boots and six
messages. Compare every sampled sender byte against the independent
package simulation and all 936 returning receiver transactions
against the separate receiver runs. The same 468 outgoing serial
transactions gave 18 different replies after the instruction change.
The additional 63-message replay checks the pin decoder separately.

Build `model` in a new `work` directory using the
[package build instructions](../../boot/bench/README.md#reproduce).
Keep the two variables and run the following in
`experiments/design3/pulse/live`. Use Node 24, Python 3.11 or
newer and the same compiler versions to reproduce the model digest.
For browser coverage install Playwright and Chromium.

```sh
node check_data.cjs --both --series
node check_tx.cjs "$model" >"$work/sender.json"
cmp "$work/sender.json" evidence/sender.json
node pair.cjs stimulus ../rx/evidence >"$work/control.json"
node run_both.cjs "$model" "$work/control.json" >"$work/pair.json"
cmp "$work/pair.json" evidence/pair.json
node pair.cjs verify ../rx/evidence "$work/pair.json"
python3 -BS pack.py "$model" ../rx/evidence "$work/pair.json" "$work/link.html"
cmp "$work/link.html" link.html
for mode in record clean changed
do
    python3 -B browser.py "$work/link.html" "$work/$mode" "$mode"
done
```
