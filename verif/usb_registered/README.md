# USB input split experiments

**The option is experimental and off by default.** On each digital core, the
stock program missed the original descriptor request twice in 12 of 48
low-speed trials and 21 of 48 full-speed trials. The changed program
answered on the first attempt in all 96 fixed-mask trials. With
[random delays](#random-delays-and-setup-retries), four full-speed
enumerations per core needed one SETUP retry. An additional address sweep
still found silent IN requests. A host assigns the address, so a successful
enumeration at one address does not guarantee another.

## Using the driver

Start with a cleared host and the usual four programs from
[usb_device.pio](../../sw/examples/usb_device.pio). The following calls
are alternatives.

```python
host.clear()
dev = UsbDevice(host, progs, dp=2, clk_hz=24000000, registered_input=True)
# Or, for a full-speed keyboard
host.clear()
dev = UsbDevice(host, progs, dp=3, clk_hz=48000000, full_speed=True,
                interrupt_in=1, registered_input=True)
```

* Choose three consecutive bidirectional pads numbered b, b+1, b+2,
  with b between 0 and 5. Use D+, D− at low speed and D−, D+ at full
  speed, in that order. Only the pair drives the bus. Pull the third
  pad to ground and leave it as an input. The driver checks for low
  once and sets its bit in `PAD_IN_INV` to give the decoder a constant
  high. A floating pad can pass that check by accident. Call
  `host.clear()` before reusing these resources.
* Keep all three input synchronizers enabled. The driver takes the
  whole `PIN_MATCH` register. Mask and value both equal `1 << b`,
  so pads 2 and 3 use `0x00040004` with pad 4 grounded. Virtual input
  26 is the previous lower pad. Virtual input 27 is the current OR of
  the two USB pads. The global coder still uses NRZI and stuffs after
  six ones. The CRC unit and physical transmit pins are unchanged.

| Loaded words of 32 per machine | SM0 token | SM1 data | SM2 IN | SM3 handshake |
| --- | ---: | ---: | ---: | ---: |
| Low speed | 22 | 31 | 32 | 16 |
| Full speed | 32 | 32 | 32 | 16 |
| Full speed with retry | 32 | 32 | 32 | 31 |
| Full speed with interrupt IN or keyboard | 32 | 32 | 32 | 32 |

The [driver](../../sw/mimic/drivers/usb_device.py) builds private
instruction lists. The first two receivers WAIT on 26 for sync and
decode transitions on the upper wire. Their adjacent high input keeps
a brief double low from clearing the hardware count of consecutive ones
in the middle of a byte. Without it the receiver can keep a stuffed bit
and reject a good CRC. JMP PIN still tests the real pair on 27. At low
speed these receivers follow edges. At full speed SM0 skips two leading
sync zeros, counts 30 bits and allows an extra stuffed bit. SM1 waits
for the bit-ten edge with a six-tick watchdog and samples the payload
every four clocks. This loses the stock full-speed adaptive sampling.

SM2 uses 26 and 27 directly, shortens the WAIT and runs at four ticks
per bit. At low speed that means divider four with edge tracking off
so it cannot lock to its own output. The retry listener and
[interrupt listener](../../sw/mimic/drivers/usb_reports.py) also use
26, with adjusted sampling and IRQ bit positions. Retry and interrupt
IN still require separate profiles. The final bus-reset test reads
the pair twice to reject an isolated low.

## What ran

The same [peer and checks](../../sw/tests/usb_split.py) ran against
[main](main.csv) and [E1](e1.csv). **Both are digital RTL runs without
wire delays. E1 has no finished layout.** The core uses the replay
wrapper with LATCH=0 and a direct register bus. Pad synchronizers are
active. This does not simulate analog edge behavior, metastability,
differential thresholds, routed timing, SPI service latency or a cable.

Each row uses one fixed delay mask throughout the exchange, including
the device's readback of its own drive. Bits 0 through 3 independently
delay lower fall, lower rise, upper fall and upper rise by one core
clock. Masks 0 through 15 cover every such combination, including
common delays. They do not change randomly within a run. Each mask runs
at nominal bit time and both signs of 2,500 ppm at low speed or 500 ppm
at full speed. Positive means longer host bits. The active peer rounds
accumulated bit times to clocks. The driver polls after 64 idle clocks
plus register operations. Replies must start in 2 to 6.5 low-speed or
2 to 7.5 full-speed bit times.

| Passed out of 48 per core | Stock low | Changed low | Stock full | Changed full |
| --- | ---: | ---: | ---: | ---: |
| Original descriptor request | 36 | 48 | 27 | 48 |
| Enumeration | 27 | 48 | 26 | 48 |
| IN data | 36 | 48 | 27 | 48 |
| OUT data | 27 | 48 | 27 | 48 |
| IN with ACK tracking | — | — | 36 | 48 |
| Interrupt IN | — | — | 36 | 48 |
| Keyboard | — | — | 11 | 48 |

The [model tests](../../sw/tests/test_usb_registered.py) and shared
cases came first. The first run had seven failures for the missing
option and two passing stock failure checks. Before changing the driver,
the stock RTL run passed 253 of 432 cases per core, excluding the separate
descriptor probe. Replaying those rows after the change produced identical
stock results. At mask 12 and nominal clock all stock rows fail. Mask 12
delays both edges of the upper wire. The CSV records the first failing
check per case, including turnaround failures even with no split.
`P` means every assertion in that scenario passed.

* The descriptor probe sends SETUP to address 90 with bytes
  `80 06 00 01 00 00 12 00`, checks the ACK and reads the exact
  request. It retries once after a miss with the same mask, 192 bit
  times between starts. Only this probe scores a repeat.
* Enumeration checks two resets, short and abandoned reads, address
  change to 44, full device and configuration descriptors, both
  strings, two expected stalls, configuration selection and readback.
  Reset intervals are shortened for simulation. The keyboard also reads
  the report descriptor and checks initial, press and release reports.
* Data uses `ff 00 7e f8 f0 03 fc 51`. OUT checks the ACK, ready flag,
  token and both payload words in the receive FIFO. The control API
  still only exposes empty status OUT. IN checks PID, bytes and CRC.
  After an omitted ACK, ordinary IN and interrupt IN expect NAK on
  the next poll. The keyboard loses the press ACK and can still send
  the release. Only `retry=True` must replay the identical PID and
  bytes, accept the next ACK and then NAK an empty poll.

**Remaining failures.** The extra [main](main-addresses.csv) and
[E1](e1-addresses.csv) runs check IN at every seven-bit address at
nominal speed, with masks 0, 3 and 12. Mask 3 delays both edges of
the lower pad. On each core, control IN at 126 was silent at both
speeds, and full-speed interrupt IN was silent at 125 and 126. The
other 1,148 of 1,152 checks passed. These listeners still use 26/27,
where the opposite split can clear the stuffing count. Do not assume
the option solves every token, arbitrary jitter or all host timings.

## Random delays and SETUP retries

**A full-speed SETUP can still go unanswered.** On each compiled core
the registered program completed 92 of 96 full-speed runs on the first
attempt. The host recovered all four misses by repeating the unanswered
SETUP once. This is a limit of the receiver. Keep normal host retries
enabled. A successful retry in this sample does not guarantee recovery
on a particular cable.

[Random-edge results](random-edges.csv) were identical on main and E1.
The counts below are per core. Each cell gives complete runs out of 48.
The keyboard count includes the HID descriptor, report polls and lost
report ACK check after enumeration.

| Profile | Stock | Stock with retry | Registered | Registered with retry |
| --- | ---: | ---: | ---: | ---: |
| Low speed | 0 | 0 | 48 | 48 |
| Full speed | 0 | 0 | 46 | 48 |
| Full-speed keyboard | 0 | 0 | 46 | 48 |

[The compiled test](random_edges.py) starts a fresh random generator
for each combination of seeds 0 through 7, probabilities 0.02 and 0.5,
and the three bit times for that speed above. Each actual transition
draws independently, lower pad first, including readback during device
transmission. A selected transition holds its previous value for one
clock. No fixed mask is applied. Simultaneous transitions can therefore
split either way, stay together or both arrive late. No wire delays
are included.

Each row with `retry=1` starts from the same seed as its `retry=0`
partner. After 18 idle bit times without a reply the host waits 40 more
bit times and sends the same SETUP token, three idle bit times and the
same DATA0 packet, with fresh edge draws. It keeps the device running.
It never repeats a whole enumeration to score a pass. The `missed` and
`recovered` columns give one-based SETUP numbers for first-attempt
timeouts and successful repeats. Ordinary IN polling and the deliberate
missing interrupt ACK are unchanged. The retry is a host action and
works with keyboard mode, independently of the driver's IN retry option.

### Why the third SETUP failed

At +500 ppm bit time and probability 0.02, seeds 1 and 6 each missed
one SETUP in both full-speed profiles. This was the first descriptor
read at address 44. At 0.5 all 48 registered full-speed runs passed.
These small samples do not estimate a failure rate.

SM0 locks to SYNC, then samples D+ at instruction 20 every four clocks.
The longer bit period moved a transition one clock later on the simulation
grid. Delaying that D+ fall one more clock left D+ high when D− had
already risen. SM0 saw 11 instead of 01 in D+, D− order and decoded a
one instead of a zero at address bit 6. It rejected the token before
the data receiver could request an ACK. This miss does not require
both wires to read low.

[The targeted replay](setup_trace.py) reads debug registers in unused
bus slots. The first wrong sample is at peer clock index 6026 for
control and 6024 for the keyboard, measured by the host counter before
the simulation tick. On the next tick SM0's shift register holds
`d85b0000` instead of `585b0000`. After MOV X, ISR at instruction 5,
the expected token is `d02c2d80`. Seed 1 gives `d0ec2d80`. Seed 6
also delays the next D+ rise four clocks later and gives `d16c2d80`.

Removing just those D+ delays restores the correct token and completes
both profiles. Adding just the first delay to an otherwise clean run
reproduces the miss. Moving SM0's sample one clock later with a delay
on instruction 19 also repairs these cases, but breaks fixed masks
4 through 11 at −500 ppm in both full-speed profiles. That would lose
16 passing cases. The driver retains the original sampling point.

## Reproduce

The main core was d369219d12dfeaa5d33544c8aad8f9f680310ed1.
Stage E1 from exp/design3 at 25a1fff418cd6f2331195b4dfbae7309fe1f4255.
Its final E1 tree was 7b1f0c7a9351f63507c05f35999b32d04a915a90 and
its final E1 source tree was 7239f6f45000627f9e97f9d0e987a4254d120329.
Use the same driver from this branch for both runs. The recorded runs
used Python 3.12.14 and Verilator 5.049 devel.

```sh
git fetch origin exp/design3
git worktree add --detach /tmp/e1-source 25a1fff418cd6f2331195b4dfbae7309fe1f4255
(cd /tmp/e1-source && python3 experiments/design3/stage.py /tmp/e1 --variant e1)
v=verif/usb_registered
export PYTHONPATH="$PWD/sw:$PWD/sw/tests"
bash "$v/build.sh" src /tmp/usb-main
bash "$v/build.sh" /tmp/e1/src /tmp/usb-e1
for core in main e1
do
    python3 "$v/sweep.py" "/tmp/usb-$core/chip.so" "/tmp/$core.csv"
    python3 "$v/addresses.py" "/tmp/usb-$core/chip.so" "/tmp/$core-addresses.csv"
    python3 "$v/random_edges.py" "/tmp/usb-$core/chip.so" "/tmp/$core-random.csv"
    python3 "$v/setup_trace.py" "/tmp/usb-$core/chip.so"
    diff -u "$v/random-edges.csv" "/tmp/$core-random.csv"
    diff -u "$v/$core.csv" "/tmp/$core.csv"
    diff -u "$v/$core-addresses.csv" "/tmp/$core-addresses.csv"
done
(cd sw && python3 -m pytest -q tests/test_usb_registered.py tests/test_keyboard_compare.py)
```

The fixed-mask sweep fails on a registered miss. The random test allows
the four documented first-attempt misses and requires every registered
run with retries to complete. The address experiment prints and preserves
the exceptions for comparison.

## DE10-Standard bench plan after January 4

No board measurement has been made for this comparison. The
[Pico script](../../sw/board/keyboard_compare.py) changes programs on
the same 48 MHz board image. Keep all other wiring and the host port
fixed. Disconnect any previous circuits from pads 2 through 4.

| Connection | DE10-Standard header |
| --- | --- |
| Pico GP17, GP18, GP19, GP16 | GPIO[0], [1], [2], [3] respectively for CS, SCK, MOSI, MISO at 3.3 V |
| Pico GND and test cable GND | Header GND |
| D− | GPIO[12], pin 15, pad 2 through 33 Ω near the board |
| D+ | GPIO[13], pin 16, pad 3 through 33 Ω near the board, 1.5 kΩ pull-up to 3.3 V on the cable side |
| Spare input | GPIO[14], pin 17, pad 4 through 4.7 kΩ to ground for both runs |
| Cable VBUS | Leave disconnected |

Set SW9 up and SW0 through SW4 down. Use a short pair and a powered hub.
Copy the current `sw/mimic` package and files from `sw/board` to the
Pico. With the test cable disconnected, run the following at its prompt.

```python
import keyboard_compare
keyboard_compare.run()
```

Press Enter, then plug in only when the script says ready. When it prints
configured, run the following on the computer with permission to issue
USB control transfers to the test interface. Use just one device with the
bench IDs. If the system owns the interface, release it for this trial.

```python
import time
import usb.core

dev, = usb.core.find(find_all=True, idVendor=0x1209, idProduct=1)
errors = []
for i in range(32):
    try:
        data = dev.ctrl_transfer(0x81, 6, 0x2200, 0, 256 + i, timeout=1000)
        if len(data) != 27:
            errors.append(i)
    except usb.core.USBError:
        errors.append(i)
    time.sleep(0.1)
print("attempted=32 host errors", errors)
```

Each request asks for the same short HID report descriptor with a
distinct maximum length. The Pico records unique SETUP IDs seen by
the driver, including those followed by an unsuccessful response.
It reports missing IDs after 60 seconds. Unplug, press Enter for
registered mode, reconnect on ready and repeat the same host train.
If all requests arrive once, the two summary lines should read

```text
stock planned=32 seen=32 missed=0 duplicates=0
registered planned=32 seen=32 missed=0 duplicates=0
```

A missing ID 7 would instead give `seen=31 missed=1` and
`missing IDs [7]`. Check that all 32 calls were attempted inside
each window. A host permission failure, disconnect or late start
invalidates the comparison. Failed enumeration gets no score. Compare
the host error list separately. A host retry can hide a missed first
attempt, and duplicate SETUPs do not count as new requests. This cannot
count every IN poll, force a split or attribute a miss to pin timing.
