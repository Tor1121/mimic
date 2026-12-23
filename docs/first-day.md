# First day with Mimic on a Tiny Tapeout demo board

> **[E1 rehearsal](adopting-e1.md) · Do not merge.** The identity word is unchanged. Check the image digest before using new registers. After reset read 0x67, 0x69, 0x6A and 0x6B back as zero. Earlier build and board results belong to their recorded revisions. [E1 physical record](adopting-e1.md#physical-record).

Read the chip's identity first, then test one more part at a time so you can
locate the first fault. Nothing on this page has been done with a real Mimic chip.

**After deselection, reload the program.** The [competition FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/#faq)
says the design powers down and loses state. Select it again, reset it,
restore the settings and reload any program and store data before enabling
the machines. Steps 1 and 2 show how to start again.

## 1. Power the board, start the clock and read the identity

Power the demo board and open the MicroPython prompt on its RP2 controller.
Leave the other pins free. Keep the board's Tiny Tapeout software installed.
As [tt_demo.py](../sw/board/tt_demo.py) describes, copy `sw/mimic/` to the
board as `mimic/` and the contents of `sw/board/` beside it. Run each
Python block at that prompt.

On the computer, use a serial file-transfer tool with a device selector.
For example, from `sw/` with the same command used in the
[board walkthrough](../flow/fpga/de10_standard/README.md), run
`mpremote connect list` before and after plugging in the controller.
Choose the new port. Close other serial terminals. With a fresh target
and a port such as `/dev/ttyACM0`, run these in the computer shell.

```sh
port=/dev/ttyACM0
mpremote connect "$port" cp -r mimic :
mpremote connect "$port" cp board/*.py :
mpremote connect "$port" repl
```

Substitute the port you found. Check available storage and existing files
before copying. At `>>>` enter the Python below. If a running script has
the console, interrupt it with Ctrl-C. Ctrl-] exits the serial console.

The [ETR demo board](https://tinytapeout.com/specs/pcb-etr/) already wires the four host SPI
signals. No jumpers are needed. The RP2350 reads a **register**, a
32-bit word, over this link. Its [SPI0 pins](https://github.com/TinyTapeout/tt-demo-pcb/blob/bbf3dd1f771d5aed249b07ddf130b3ddc8261d60/README.md#rp2-pinout)
are GPIO17 to `ui_in[0]` (active-low select), GPIO18 to `ui_in[1]`
(SCK), GPIO19 to `ui_in[2]` (MOSI) and GPIO36 from `uo_out[3]` (MISO).
The [driver](../sw/board/tt_demo.py) uses software SPI. Leave the input switches off to avoid
[conflicting drives](https://github.com/TinyTapeout/tt-micropython-firmware/blob/f2e54ebe45083b6f8ddb3192c042a450c2b8809e/src/ttboard/pins/pins.py#L234-L251).

```python
import tt_demo
from mimic import regs as R
tt, host = tt_demo.connect()
print("%08X" % host.bus.read(R.ID))
```

**Pass.** The call selects Mimic, starts the project clock at 10 MHz
(ten million cycles per second), sets SCK to 500 kHz and resets the project.
Check the project clock with an oscilloscope, which shows voltage over time.
Each read of [register 0x0E](registers.md#global) should print `4D494D43`
("MIMC"). The prefix `0x` marks a hexadecimal number.

**If it fails.** No prompt or clock? Check board power, project selection
and clock generation first. With a clock but a wrong ID, suspect reset or
the SPI port. Run `tt, host = tt_demo.connect(spi_hz=100000)` and repeat
just the read. Inspect the four signals below before loading a program.

### Project clocks on the ETR board

Pass the project rate in Hz, for example `tt_demo.connect(clk_hz=48000000)`.
The [SDK](https://github.com/TinyTapeout/tt-micropython-firmware/blob/f2e54ebe45083b6f8ddb3192c042a450c2b8809e/src/ttboard/demoboard.py#L340-L392) sets the controller system clock
and drives GPIO16 with pulse-width modulation (PWM). The project clock
is separate from SPI's SCK.

| Project (MHz) | RP2350 system (MHz) | PWM divide by | High / low ticks | Duty | Divider error |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 48 | 96 | 2 | 1 / 1 | 50% | 0 ppm |
| 40 | 80 | 2 | 1 / 1 | 50% | 0 ppm |
| 24 | 96 | 4 | 2 / 2 | 50% | 0 ppm |
| 20 | 120 | 6 | 3 / 3 | 50% | 0 ppm |
| 10 | 120 | 12 | 6 / 6 | 50% | 0 ppm |

**All five rates are exact at 50% duty with a nominal 12 MHz crystal.**
The [frequency search](https://github.com/TinyTapeout/tt-micropython-firmware/blob/f2e54ebe45083b6f8ddb3192c042a450c2b8809e/src/ttboard/demoboard.py#L449-L495) starts at 133 MHz
for these rates and takes the first exact even divisor. For example,
120 MHz divided by three would give 40 MHz with unequal half cycles.
The SDK chooses 80 MHz divided by two. The PWM prescaler stays at one.
The table counts system ticks in each full period.

The crystal's own frequency error still passes through. Check
`machine.freq()` after `import machine` and `tt.auto_clocking_freq`
for the configured rates in Hz. Use a scope for the waveform.
The [clock calculations](../flow/reports/rules-check-2026-12-20.md#clock-calculations)
trace the PLL and PWM settings.

## 2. Run one instruction on machine 0

Keep the pins free. A **state machine** is a small processor that runs its
own program. Take just `set x, 21` from [the first page in store_demo.py](../sw/board/store_demo.py).
Start at address zero and return there after every instruction so the
working register X holds a known value.

```python
from mimic.host import SMConfig
from mimic.program import Program
host.clear()
p = Program("first", [0xE035], wrap_target=0, wrap=0)
host.load_program(p, 0)
print(host.read_program(0, 1) == p.instructions)
host.sm_init(0, SMConfig.for_program(p))
host.set_enabled(1)
print(host.bus.read(R.sm_reg(0, R.SM_DBG_X)))
host.set_enabled(1, False)
```

**Pass.** Expect `True` for the stored instruction, then `21` for its result.

**If it fails.** A wrong word points to SPI writes or program memory.
With the machine stopped, run `import wire_test` then `wire_test.count(host)`.
Expect zero wrong in every pair and an empty list of examples. The
[run on an FPGA](../flow/fpga/de10_standard/witness/2026-12-11-spi-link.txt)
(a programmable chip loaded with this design) had clean ID reads even
when register transfers failed. If the word was right but X was wrong,
leave the machine stopped, run `host.bus.write(0x24, 0xE035)` and read X
again. This [executes the instruction directly](registers.md#per-state-machine).
If that works, check that the machine starts and fetches its instruction.

**To see an output**, find pad 0 on your board. A **pad** is a chip
connection to the outside world. Connect the oscilloscope probe to pad 0
and its ground lead to board ground.
[The square wave program](../sw/board/programs.py) sets the direction
once, then repeats two instructions, high and low.

```python
import programs
host.clear()
host.load_program(programs.square, 0)
c = SMConfig.for_program(programs.square).set_set_pins(0, 1)
c.set_clkdiv(10)
host.sm_init(0, c)
host.set_enabled(1)
```

At 10 MHz, expect ten clocks high and ten low, a 500 kHz square wave.
If flat, check `host.bus.read(R.DBG_PADOE) & 1`. A one means the chip has
enabled the output. Check the pad mapping and probe before blaming the
output driver. Stop with `host.set_enabled(1, False)`.

## 3. Test the shared memory

Remove the probe. Keep the board powered. The **store** is a separate
memory of 1,024 words of 16 bits each. This test overwrites it.

```python
import store_demo
print(store_demo.run(host))
```

**Pass.** Look for four lines ending in `correct` and a final `True`, as in
the [store record](../flow/fpga/de10_standard/witness/2026-12-13-store.txt).
It checks every word twice with opposite bits, moves 60 words through a
machine, looks up 48 addresses and switches pages (blocks of program
words) while preserving X.

**If it fails.** Run `store_demo.run(host, parts=("memory",))`. If that
fails, suspect the store's address or data path. Try just word zero with
`store_demo.store_write(host.bus, 0, [21])` then
`store_demo.store_read(host.bus, 0, 1)` and expect `[21]`. If memory passes,
repeat only the failing part using `"streams"`, `"look-up"` or `"pages"` in
place of `"memory"` to isolate queue transfers, addressing or program loading.

## 4. Send eight bytes inside the chip

Leave pad 4 unwired. A **UART** sends bytes one bit at a time with start
and stop bits. **Loopback** routes machine 0's output straight to machine
1's input inside Mimic.

```python
import selftest
print(selftest.run(host))
```

**Pass.** [The self-test](../sw/board/selftest.py) reads back both programs.
Expect `UART loopback through two state machines: 8 bytes, all correct`
and `True`, as in the [loopback record](../flow/fpga/de10_standard/witness/2026-12-13-loopback.txt).

**If it fails.** For a program read error, check just the named memory with
the machines stopped. For machine 1 use
`host.read_program(1, 9) == selftest.programs.uart_rx.instructions`.
For missing or wrong bytes or a framing error (a missing stop bit), suspect
the loopback path or receiver. To try a different transmitter without the
UART receiver, run `import la_demo` then
`la_demo.run(host, clk_hz=10000000)`. It records pad 4 and decodes it in
software. If it reads `b'Hi Mimic'`, focus on the original UART programs
and their timing.

## 5. Try an external UART

For the remaining steps, connect one circuit at a time. The
[records](../flow/fpga/de10_standard/witness/README.md) use an FPGA board
and a separate Pico. Pad numbers below refer to Mimic. The records give no
demo board header positions. Verify the pin mapping and electrical limits
before wiring. Skip any circuit you cannot verify. The `assert` lines
check the ID at each new clock rate. If an assertion fails, stop and
return to step 1 before testing the circuit.

**Steps 5 and 6 use the separate test controller's wiring.** On ETR,
[GPIO4–7 are management pins](https://github.com/TinyTapeout/tt-micropython-firmware/blob/f2e54ebe45083b6f8ddb3192c042a450c2b8809e/src/ttboard/pins/gpio_map_dbv3.py#L123-L130).
Skip these two examples on the stock ETR board. The
[UART1 pair](architecture.md#the-pin-assignment) is wired to different
Mimic pins. The [peer script](../sw/board/peer_demo.py) assumes free
GPIO4–7 on the controller running it. Only on a compatible setup,
connect pad 0 to GP5 (receive), pad 1 to GP4 (transmit) and share ground.

```python
import peer_demo
tt, host = tt_demo.connect(clk_hz=24000000)
assert host.bus.read(R.ID) == R.ID_VALUE
print(peer_demo.run(host, parts=("uart",)))
```

**Pass.** At both 9,600 and 115,200 bits per second, the controller receives
12 bytes and Mimic receives 16. Expect `True`.

**If it fails.** Check the wire for the missing direction first, as in the
[peer record](../flow/fpga/de10_standard/witness/2026-12-13-pico-peers.txt).
Retry with `peer_demo.run(host, parts=("uart",), bauds=(9600,))`. If step 4
still passes, check pad direction and the external connection.

## 6. Add two resistors for I²C

I²C devices share a data line (SDA) and a clock line (SCL). Connect pad 4 to GP6
for SDA and pad 5 to GP7 for SCL under the same conditions as step 5.
Each line needs a **pull-up**, a resistor to 3.3 V that holds it high when
nobody pulls it low. Use 2.2 kΩ on each line as the script specifies.
The 220 Ω in the December 13 record was a mix-up.

```python
import peer_demo
tt, host = tt_demo.connect(clk_hz=24000000)
assert host.bus.read(R.ID) == R.ID_VALUE
print(peer_demo.run(host, parts=("i2c",)))
```

**Pass.** The scan finds only `0x42`. Reads and writes pass at 100 and
400 kHz, nobody answers at `0x43` and the result is `True`.

**If it fails.** Check that both lines rest high. Retry
`peer_demo.run(host, parts=("i2c",), freqs=(100000,))`. If the scan works
but reads fail, check whether pad 4 can drive low and whether the program
has queued a reply for the controller.

## 7. Let a computer find the low-speed USB device

Remove the previous wiring. Follow the [USB record](../flow/fpga/de10_standard/witness/2026-12-13-usb-pico.txt)
for the data pair. Connect pad 2 to D+ and pad 3 to D− through 33 Ω each,
share ground and put 1.5 kΩ between D− and spare pad 6. With this
[switched pull-up](../sw/board/usb_demo.py), plug into a powered hub first.
The script raises pad 6 when ready.

```python
import usb_demo
tt, host = tt_demo.connect(clk_hz=24000000)
assert host.bus.read(R.ID) == R.ID_VALUE
usb_demo.run(host, attach=6)
```

**Pass.** After `waiting for the computer`, expect a bus reset and requests
at a new address. On Linux, `lsusb` should keep listing `1209:0001`.
Stop the script with Ctrl-C before moving on.

**If it fails.** With no reset, check the pull-up control. Stop the script
with Ctrl-C, leave the cable attached and read `(host.bus.read(R.PINS) >> 3) & 1`.
D− should rest high. Repeated resets after an address point to USB timing
or replies. Check the 24 MHz clock and look for the first request at the
new address in the log. Disconnect USB before reusing pad 6.

## 8. Send Ethernet packets to a computer

**Clock accuracy for steps 8 and 9.** The examples request a clock from the
board controller. For tight accuracy such as ±100 ppm for 10BASE-T, the
[competition FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/#faq) advises driving the clock
pin from a dedicated oscillator. Its +92 ppm measurement was on one board
at 60 MHz. Check your own source. For step 9, the
[40 MHz oscillator option](external-parts.md#optional-40-mhz-oscillator-for-ethernet)
explains how to release the line before enabling an external clock.
Never drive the pin from both sources.

The [send record](../flow/fpga/de10_standard/witness/2026-12-13-ethernet-send.txt)
used a short cable to a dedicated computer adapter. There was no transformer
on the FPGA side. Keep this experiment off a live network. On a verified
bench setup, connect pads 4 and 5 through 47 Ω each to contacts 1 and 2
respectively on the RJ45 Ethernet connector. Run `nc -ul 4660` on the computer
to listen for packets, then run [the sender](../sw/board/eth_demo.py).

```python
import eth_demo
tt, host = tt_demo.connect(clk_hz=20000000)
assert host.bus.read(R.ID) == R.ID_VALUE
eth_demo.run(host)
```

**Pass.** The adapter reports a 10 Mbit/s link and the computer prints
`Hello from Mimic, packet` with a rising number about once a second.

**If it fails.** Check for a link alone. Without one, check the 20 MHz
clock and the pulses between packets on pads 4 and 5. If the link is up
but no text arrives, check the adapter's received packet count before
suspecting the transmitter.
This program only sends. Stop it with Ctrl-C before adding the receive circuit.

## 9. Add Ethernet reception and try ping

Keep the transmit pair. Follow the [receive circuit](../flow/fpga/de10_standard/witness/2026-12-13-ethernet-receive.txt).
Connect contact 6 to 3.3 V through 2.2 kΩ and to ground through both
1 kΩ and 100 nF in parallel. Put 100 Ω between contacts 6 and 3 and
330 Ω from contact 3 to pad 6. Verify the resistor values with a meter.

```python
import eth_ping
tt, host = tt_demo.connect(clk_hz=40000000)
assert host.bus.read(R.ID) == R.ID_VALUE
eth_ping.run(host)
```

On Linux, substitute the dedicated adapter's name for `eth0` in
`sudo ip addr add 169.254.77.1/16 dev eth0`, then run `ping 169.254.77.77`
to request an echo.

**Pass.** Look for `answered ping` and replies on the computer. The
[FPGA record](../flow/fpga/de10_standard/witness/2026-12-13-ethernet-ping.txt)
shows 69 of 70 replies and then 299 of 300 with the earlier FIFO path.
The [store path](../flow/fpga/de10_standard/witness/2026-12-21-ethernet-ping-store.txt) also answered 299 of 300.
The host composes the reply and supplies its CRC. With the
[current script](../sw/board/eth_ping.py) the chip can receive one frame
during a reply. It needs a host read and rearm before another. Use the
matching `board/programs.py` and `mimic/drivers/ethernet.py` files.
A standard 98-byte request fits the 100-byte reply limit before FCS.

**If it fails.** If step 8 worked, check the receive input before the
decoder. Stop the script, run `eth = eth_ping.run(host, count=0)` and
check `(host.bus.read(R.PINS) >> 6) & 1` at rest. Expect zero. A steady
one in the FPGA session came from a 220 Ω resistor in place of 2.2 kΩ.
If low, try `eth.poll()` during traffic to see whether any packet arrives.
The receiver needs 40 MHz to sample each bit eight times,
once on each clock edge.

## What to measure

- **Logic analyser** (records digital levels). Capture the four SPI signals
  during step 1. With select low, look for command `0E`, then reply bytes
  `43 4D 49 4D` in that order. Ignore the status byte returned during the
  command. [SPI reads](registers.md#spi-framing) require at least four
  project clocks per half of SCK, so at 10 MHz the limit is 1.25 MHz.
  At 40 MHz it is 5 MHz.
- **Oscilloscope.** Check the project clock at each setting. Expect 100 ns
  between rising edges at 10 MHz and 25 ns at 40 MHz. The FPGA runs at
  20, 24 and 40 MHz do not establish a maximum for manufactured chips.
- **Output delay.** Probe SCK and MISO together on a changing bit.
  The [register map](registers.md#spi-framing) says MISO changes three
  project clocks after the chip sees SCK fall. At 10 MHz that is 300 ns.
  Measure the actual pin-to-pin interval and check that MISO settles before
  the next rising SCK edge. The cycle count gives no guaranteed electrical
  delay at the board connector. Also measure from a rising project clock
  edge to the corresponding pad 0 change in step 2. These sources give
  no maximum in nanoseconds for that output.

## What remains unchecked

The [bench records](../flow/fpga/de10_standard/witness/README.md) are
printouts. On a computer, run `python3 check.py chip` from the repository
root to [simulate the chip through its pins](../check.py). A result of
`LEFT OUT` means the check did not run. Neither the printouts nor the
simulation check the demo board software, pin voltages, clock limits or
output delays on manufactured silicon.
