# When the host stops

> **[E1 rehearsal](adopting-e1.md) · Do not merge.** Examples assume reset settings unless stated otherwise. Earlier build and board results belong to their recorded revisions. [E1 physical record](adopting-e1.md#physical-record).

Each experiment starts from reset. The host loads programs over SPI.
Its last write enables the machines. **Keep the 40 MHz clock running.**
Mimic then serves the controller or answers frames, with no SPI polling,
reload, readback or reset between requests. The Pico can keep acting as
the independent peer after its SPI work ends.

These are digital simulations. The Windows bench below uses a real
24LC02B and a digital Ethernet peer. It has not been run on hardware.

## Read the evidence

One row per change, plus the final sample. Cycle 0 is the first monitored
clock after reset. Each row holds until the next one, in 25 ns steps.
`stopped` rises after the final SPI exchange and before the first challenge.
Count falling edges of `cs_n` from there to the end. Even one low sample or
one high `sck` fails. The trace includes `mosi` and `miso` through setup and
service. Decode MOSI on rising SCK, most significant bit first in each byte.

| Run | Last MOSI bytes | First stopped cycle | SPI transactions before | After |
| --- | --- | ---: | ---: | ---: |
| I²C model | 80 0F 00 00 00 | 194361 | 572 | 0 |
| I²C Verilog and routed | 80 0F 00 00 00 | 194087 | 572 | 0 |
| Ethernet model | 80 0B 00 00 00 | 133441 | 421 | 0 |
| Ethernet Verilog and routed | 80 0B 00 00 00 | 133136 | 421 | 0 |

The simulations use nominal 5 MHz SPI. The model serializes the bytes
of each actual exchange onto its approximate SPI timeline. The [whole-chip monitor](../test/no_host.py) samples the four
SPI pins and peer pins together once per clock. The two compressed CSVs
under [traces](../sw/no_host/traces) hold the routed run. Compare the
uncompressed CSVs to repeat the Verilog comparison. From the repository root
run the independent [audit](../sw/no_host/audit.py) with Python assertions on.

```powershell
py sw/no_host/audit.py sw/no_host/traces/i2c.csv.gz sw/no_host/traces/ethernet.csv.gz
```

### Watch and replace

The [loader](../sw/no_host/demo.py) runs `i2c_watch` and `i2c_listen` through
`I2CListener.buffer()`. It drives neither wire. The store records STARTs,
bytes and ninth clocks. The host drains it after the controller stops.
The listener omits STOP. A separate decoder checks the capture against
`sda` and `scl`. In simulation `eeprom_low` and `mimic_low` show who pulled
SDA down. The latter must stay zero while listening. The former stays
zero after the original is disconnected.

* **Observed** at seven-bit address `50` (wire bytes `A0/A1`), pointer
  `10` followed by `DE AD BE`, and pointer `13` followed by `EF FF`.
  Both reads end with a controller NACK. The existing clone driver's
  `transfers` and `learn` supply address, keys and answers. Only acknowledged
  pointer/read pairs from one address qualify. Conflicts, missing final
  NACKs, overruns and ambiguous captures fail before takeover.
* **Assumed** one byte selects a location, successive bytes advance modulo
  256, and reads are stable. Under that rule locations `10..14` are known.
  The other 251 start at `FF`. Location `14` was seen as `FF`. Location
  `15` was never seen, so it reads `FF` even though the original holds
  `42`. No contents are inferred from the part number. The optional full
  read covers all 256 locations.
* **Programmed** the host clears the listener and loads the learned
  address and 256 bytes into [I2CMemory](../sw/mimic/drivers/i2c_memory.py).
  Store word `255 - index` holds each byte. Four machines handle START,
  address, clocks and data. The data machine makes store lookups and
  addressed writes. Only SDA may be driven, only low. No host-serviced
  clone runs during takeover.

The same controller pauses while the original is removed, then continues.
Every random read writes a pointer, repeats START, reads and ends with
NACK and STOP. The first read combines two observed runs and one unseen byte.

| After cutoff, hex | Expected result |
| --- | --- |
| Read five at 11 | AD BE EF FF FF |
| Write 12 31 A2 | Address and all three bytes ACK |
| Read five at 10 | DE AD 31 A2 FF |
| Call 58 for write and for read | Both address bytes B0 and B1 NACK |
| Read two at 12 | 31 A2 |

This is volatile RAM. Writes take effect immediately. EEPROM busy time,
page-write wrap, write protection, power retention and address aliases
are outside the replacement. The 24LC02B ignores the three low device
selection bits. The target accepts only the observed address. Use `58`
outside the original's `50..57` range. The simulated original uses the
existing byte-pointer peer at `50`, limited to random and sequential reads.

### An address answer and a fixed ping

[The programs](../sw/no_host/answer.pio) recognize **two exact requests**
from `02 00 01 02 03 04`, 169.254.77.1, for `02 00 4D 69 6D 63`,
169.254.77.77. The first is a broadcast Ethernet/IPv4 ARP request with
zero target hardware address and zero padding. The second is a unicast
IPv4 ICMP echo request with identifier 1234 hex, sequence 1 and payload
00 through 11 hex. Both have 60 bytes before FCS. A normal Windows ping
can vary several fields and will be ignored.

Before cutoff the loader uses the existing reply builder, pads the ARP
reply and calculates all checksums. ARP itself has no checksum. Each
stored reply includes seven 55 bytes, D5, the body and the four Ethernet
FCS bytes in wire order. The FCS is `B9 BF 07 1D` for ARP and `59 EA 87 4B`
for echo. IPv4 and ICMP checksums are `4C 7D` and `A5 79`. Changing one
stored ARP FCS bit changes that bit on both transmissions in the model.

| Store words, decimal | Use |
| --- | --- |
| 0–31 and 992–1023 | ARP request descending, echo request ascending, including FCS |
| 32–63 and 64–95 | Pages 1 and 2 prepare the reply |
| 128–159 | Page 4 restores the comparator |
| 160–191 and 192–223 | Pages 5 and 6 transmit from the selected bank |
| 256–291 and 320–355 | Two 36-word replies, descending |

* SM0 takes Manchester bits, checks the incoming CRC and requires exactly
  512 bits after D5. It links each 16-bit group to SM1. A delayed marker
  closes the frame even on truncation. It waits for SM1 before rearming.
* SM1 at divide by two has 32 ticks per incoming group. Between linked
  words its FIFO receives two lookup results, at X and the complement of X.
  A mismatch latches independently for each template. The comparator
  and transmitter each use all 32 instruction slots in different pages.
  SM1 selects a preparation page, then a transmit page, through side-set.
  It fetches the next word during the current word and emits one bit
  every two ticks, including across word boundaries. It returns to page 4
  after releasing the pair. New traffic during this turnaround can be lost.
* SM3 sends idle link pulses with a 2^18 tick watchdog. A match restarts
  its wait. SM2 is unused. The store holds 296 words including page padding.
  Neither response consumes a finite queue of copies.

The [bench](../sw/no_host/bench.py) decodes both halves of every bit on
`td_p` and `td_n` while `td_oe` is 3, then checks the preamble, body, CRC-32
and both Internet checksums independently. From the end of the request on
`rd` to output enable takes 456 clocks for ARP and 458 for echo on the
chip simulations (455 and 457 on the model). The minimum gap is 384 clocks.
The two replies repeat. Wrong target, damaged FCS, wrong opcode, short
and long frames, changed peer and a different valid echo sequence get
no reply. A varying echo would require a way to retain variable fields
and update the checksums. This experiment establishes only the fixed pair.

## Simulate first

In Windows PowerShell, from the repository root, use a recent Python 3.
The first command installs the test runner and the Pico transfer utility.
The [model tests](../sw/tests/test_no_host.py) include the board capture
and probe calls for a full read, the Pico half-bit patterns, setup replay
against the recorded MISO and MOSI bytes, and faults in the SPI trace
and stored FCS that the checks must detect.

```powershell
py -m pip install pytest mpremote
cd sw
$env:PYTHONPATH = ".;board;tests;no_host"
py -m pytest -q tests/test_no_host.py
py no_host/bench.py
py no_host/audit.py model/i2c.csv.gz model/ethernet.csv.gz
py no_host/assemble_demo.py
```

Expect seven passes, the transactions above and two zero counts. The
[assembler script](../sw/no_host/assemble_demo.py) produces `demo_code.py`
for the Pico. Stop on a mismatch. Keep this shell in the software directory.

For the whole chip, use the existing [simulation setup](check-it-yourself.md)
with the software test runner available to the simulator. In Bash from the
repository root run the following. For gates use the [routed circuit](check-it-yourself.md#routed-circuit)
and process models, with `PDK_ROOT` set. The netlist in the submission
archive for run 50136308829 also matches the digest below. Use an unused
simulation directory for each build.

```bash
cd test
export PYTHONPATH="$PWD/../sw/no_host:$PWD/../sw/tests:$PWD/../sw/board"
TRACE_DIR=rtl-traces make COCOTB_TEST_MODULES=no_host SIM_BUILD=sim_build/no-host COCOTB_PLUSARGS=-none
# Put the matching netlist at gate_level_netlist.v first.
echo '7ab2068a74899718942b8e8e1afea06298339c79c871d1ae9240031b08699bf7  gate_level_netlist.v' | sha256sum -c - &&
  TRACE_DIR=gate-traces make GATES=yes COCOTB_TEST_MODULES=no_host SIM_BUILD=sim_build/no-host-gl COCOTB_PLUSARGS=-none
python3 ../sw/no_host/audit.py {rtl,gate}-traces/*.csv.gz
for name in i2c ethernet; do zcmp {rtl,gate}-traces/$name.csv.gz || exit 1; done
```

## Windows bench

Read the wiring sections before powering up. Use the **40 MHz** image
for both experiments. Reload it after a board power cycle. In a separate working copy
of the [DE10-Standard build](../flow/fpga/de10_standard/README.md), open
`de10_mimic.qpf`, select the base revision and set its default CLOCK parameter
to `"40.000000 MHz"` in the board wrapper. Compile, verify a 25 ns generated
clock and positive setup and hold margins. Program the FPGA with
`output_files/de10_mimic.sof` over USB. Leave SW9 down, check LEDR0 and
LEDR2 are on and LEDR1 blinks. Press and release KEY0 before each experiment.
A reset during a run invalidates it.

Use a spare Raspberry Pi Pico with current RP2040 MicroPython firmware supporting
`rp2.DMA`. To install firmware, hold BOOTSEL while plugging in the Pico
and copy its matching UF2 to the new drive. Use a spare with no startup
script driving pins. In Device Manager find its COM number. From the same
PowerShell window copy to an empty Pico filesystem, substituting that port.

```powershell
$p = "COM5"
py -m mpremote connect $p fs mkdir :mimic
py -m mpremote connect $p fs mkdir :mimic/drivers
py -m mpremote connect $p fs cp mimic/__init__.py mimic/host.py mimic/spi.py mimic/regs.py mimic/isa.py mimic/program.py :mimic/
py -m mpremote connect $p fs cp mimic/drivers/__init__.py mimic/drivers/_capture.py mimic/drivers/i2c_target.py mimic/drivers/i2c_clone.py mimic/drivers/i2c_memory.py mimic/drivers/ethernet.py :mimic/drivers/
py -m mpremote connect $p fs cp board/pico_fpga.py board/programs.py board/eth_ping.py no_host/demo.py no_host/pico_demo.py demo_code.py :
py -m mpremote connect $p repl
```

### Breadboard rows

Wire with power off. Use short jumpers from the Pico headers. A–E in a row
are connected, F–J form a separate strip. Numbers in the DE10 column are
**physical pins** of the 40-pin header. Verify orientation, ground and
3.3 V against your board and a meter before wiring. Leave pin 11 (5 V)
clear. Power the boards separately, join grounds and keep the two 3.3 V
outputs separate. Use DE10 pin 29 for the positive rail and pin 30 for the
negative rail. Check rail breaks. Use 3.3 V probes.

| Row | Pico at A, physical pin | DE10 at B | Other connections |
| --- | --- | --- | --- |
| 1 | GP17, 22 | 1 | CS, 10 kΩ pull-up from C1 to positive |
| 2 | GP18, 24 | 2 | SCK, keep away from MOSI |
| 3 | GP19, 25 | 3 | MOSI |
| 4 | GP16, 21 | 4 | MISO |
| 5 | Ground, 23 | 12 | C5 to negative, analyser ground |
| 6 | GP9, 12 | Leave open | Marker for the end of setup |
| 8 | GP6, 9 | 15, pad 2 | SDA, 2.2 kΩ from C8 to positive |
| 9 | GP7, 10 | 16, pad 3 | SCL, 2.2 kΩ from C9 to positive |
| 11 | GP8, 11 | 19, pad 6 | Ethernet RD, 10 kΩ to negative |
| 12 | Leave open | 17, pad 4 | TD+, 10 kΩ to negative |
| 13 | Leave open | 18, pad 5 | TD−, 10 kΩ to negative |

Use rows 1–6 throughout. Add rows 8–9 for memory or 11–13 for Ethernet.
Probe D1–D4, D6 and the active signal rows **in one recording**. Include
the initial EEPROM reads and the handoff in the I²C recording. Use a
streaming or transition-recording analyser for the manual pause. Sample
at 100 MS/s or faster for Ethernet. Trigger on D6 rising with enough
pretrigger memory for the final SPI write. Capture through the last
response. Keep the Pico connected. On the trace check the last command,
then count every falling CS edge and SCK transition after D6 rises.
Both counts must be zero. Fail a run if CS is already low at the marker.
Save the raw capture, settings and decoded bytes together.

After reset, start each experiment at the Pico prompt with these lines.
The board uses 1 MHz SPI for setup. The marker follows the final transfer.
Check the small interval from the last CS rise to the marker too.

```python
import machine, time, pico_fpga, pico_demo, demo
from machine import Pin, I2C
from demo_code import code
machine.freq(120000000)
mark = Pin(9, Pin.OUT, value=0)
h = pico_fpga.connect(spi_hz=1000000, clk_hz=40000000)
```

### Memory

With power off fit the eight-pin 24LC02B across the trench, notch toward
row 20. Use just the following memory connections in addition to rows 1–9.

| Holes | Connection |
| --- | --- |
| E20, E21, E22, E23 | Pins 1–4, each to negative via A20–A23 |
| F20 | Pin 8 to positive at J20, 100 nF from G20 to negative |
| F21 | Pin 7 WP to negative at J21 for the spare used below |
| F22 | Pin 6 SCL, removable jumper from G22 to E9 |
| F23 | Pin 5 SDA, removable jumper from G23 to E8 |

Check both wires idle high. **Only on expendable memory**, seed six bytes
within one page before arming the listener. For read-only use tie WP high,
omit the write and use your own read results. The capture itself makes
only pointer selections and reads.

```python
port = I2C(1, sda=Pin(6), scl=Pin(7), freq=400000)
port.writeto(0x50, b"\x10\xde\xad\xbe\xef\xff\x42")
time.sleep_ms(10)
heard = pico_demo.capture(h, code, port)
address, data, seen = demo.image(heard)
print(address, seen)
```

Expect address 80 decimal and locations 16 through 20. For all contents
repeat from reset with `full=True` in the capture call. That run includes
location 21, so expect 42 hex there. After STOP, with the bus idle, open
**both** removable signal jumpers at E9 and E8. Leave power, ground,
controller and pulls in place. Insulate loose ends. Verify both bus lines
high. With the original isolated, check that it no longer acknowledges
before enabling Mimic.

```python
print(port.scan())
```

Require `[]`. If any address responds, stop. Arm the analyser and run
the following as one block in paste mode (Ctrl-E, paste, Ctrl-D).

```python
known = demo.replace(h, code, heard)
mark.on()
print(known)
pico_demo.probe(port)
```

Compare with the table above. The two address errors require actual
ninth-clock NACKs on the analyser. A timeout alone is inconclusive.
Power down before restoring the jumpers or changing the wiring.

### Ethernet

Use the digital input after slicing. Do not attach a cable or a network
port to these rows. After a fresh reset and the common prompt lines,
arm the analyser, then paste the following as one block.

```python
demo.ethernet(h, code, pico_demo.PEER, pico_demo.SOURCE)
mark.on()
pico_demo.send()
```

The [Pico peer](../sw/no_host/pico_demo.py) uses PIO0 machine 0 and DMA
on GP8. Check 50 ns half-bits on row 11. The wrong IP and bad FCS come
first and must get no frame. Expect ARP, echo, ARP, echo replies on rows
12–13 with approximately 1 ms between requests. A 100 ns link pulse
during idle is normal. In each 100 ns data bit the pair is complementary.
TD+ rising at mid-bit means one. Assemble bytes low bit first, check
the 72 bytes including the FCS and the three-bit positive end pulse.
If the input has a gap inside a packet, the Pico stimulus failed. If the
pair stays idle on valid frames, check the 40 MHz image, ground, row 11
and the preamble. To stop, reset the FPGA and power off before rewiring.

The pin runs use functional cell models. Physical timing, analogue
signalling, a live cable, arbitrary network traffic and the real
EEPROM handoff remain unchecked.
