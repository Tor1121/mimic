**Follow-up on the frozen chip.** The rows and sweep below retain the
original programs. [The new runs](../../docs/program-limits.md) use
`I2C48` at 48 MHz. Both pads stay released during setup. The 400 kbit/s
clock is low for 65 clocks and high for 55 before rise delay, and the
100 kbit/s clock uses 228 low and 252 high, with 12 high clocks to
spare after a 1 µs digital rise. At 40 MHz `I2C40` meets both rates,
with exactly 1,300 ns low at 400 kbit/s before rise delay. The new Maple sender preloads the
latches before clock 268, with **zero** simultaneous changes and the
same 7,020 driven-high clocks. Wiegand's optional open-drain reader
releases highs. The original reader still drives them.

| Program | Lines | Clocks checked | Clocks driving high | Clocks where data and enable change together |
|---|---|---:|---:|---:|
| i2c_watch, i2c_target, i2c_answer (`target.0`) | SDA 0, SCL 1 | 3697 | 0 | 0 |
| i2c, set_scl_sda (same run) (`target.1`) | SDA 4, SCL 5 | 3697 | 5 | 0 |
| i2c_watch, i2c_listen then i2c_watch, i2c_target, i2c_answer_wait (`clone.0`) | SDA 0, SCL 1 | 254496 | 0 | 0 |
| i2c_watch, i2c_listen (`clone-fast.0`) | SDA 0, SCL 1 | 36656 | 0 | 0 |
| i2c_watch, i2c_target, i2c_answer_wait (`clone-fast.1`) | SDA 0, SCL 1 | 60256 | 0 | 0 |
| i2c, set_scl_sda (standard, 0 ns) (`standard-0`) | SDA 2, SCL 3 | 50006 | 5 | 0 |
| i2c, set_scl_sda (standard, 100 ns) (`standard-100`) | SDA 2, SCL 3 | 50006 | 5 | 0 |
| i2c, set_scl_sda (standard, 300 ns) (`standard-300`) | SDA 2, SCL 3 | 50006 | 5 | 0 |
| i2c, set_scl_sda (standard, 1000 ns) (`standard-1000`) | SDA 2, SCL 3 | 51254 | 5 | 0 |
| i2c, set_scl_sda (fast, 0 ns) (`fast-0`) | SDA 2, SCL 3 | 12227 | 5 | 0 |
| i2c, set_scl_sda (fast, 100 ns) (`fast-100`) | SDA 2, SCL 3 | 12227 | 5 | 0 |
| i2c, set_scl_sda (fast, 300 ns) (`fast-300`) | SDA 2, SCL 3 | 12827 | 5 | 0 |
| i2c, set_scl_sda (fast, 1000 ns) (`fast-1000`) | SDA 2, SCL 3 | 13393 | 5 | 0 |
| onewire_cmd, onewire_rom, onewire (`rom.0`) | DQ device 5, master 3 | 14779 | 0 | 0 |
| onewire (`onewire.0`) | DQ 3 | 4901 | 0 | 0 |
| search_cmd, onewire_search, onewire_rom (`search.0`) | DQ 3 | 60608 | 0 | 0 |
| ps2_rx (`ps2-rx.0`) | data 2, clock 3 | 3000 | 0 | 0 |
| ps2_tx, ps2_rx (`ps2.0`) | data 2, clock 3 | 6762 | 0 | 0 |
| dht11 (`dht11.0`) | data 3 | 23837 | 0 | 0 |
| am2302 (`am2302.0`) | data 4 | 6694 | 0 | 0 |
| am230x_sensor, am230x_host (`am230x.0`) | data 2, 5 | 287680 | 0 | 0 |
| cec_tx, cec_start, cec_rx (`cec.0`) | CEC 0, 1 | 12557 | 0 | 0 |
| swim_entry, swim_reset, swim (`swim.0`) | SWIM 0, NRST 1 | 411815 | 0 | 0 |
| swim (tool) (`swim-link.0`) | SWIM 0, NRST 1 | 28045 | 0 | 0 |
| swim_listen, swim_route, swim_answer (`swim-link.1`) | SWIM 0 | 28045 | 0 | 0 |
| sdq_host, sdq_command, sdq_address, sdq_select, sdq_reply (`sdq-read.0`) | SDQ 0, 1 | 338844 | 0 | 0 |
| sdq_host, sdq_command, sdq_address, sdq_select, sdq_check, sdq_buffer (`sdq-write.0`) | SDQ 0, 1 | 402981 | 0 | 0 |
| sle_ifd, sle_card, sle_read, sle_update, sle_compare, sle_busy (`sle.0`) | I/O 0, 3 | 428231 | 0 | 0 |
| sle_ifd, sle_card, sle_read, sle_update, sle_busy (protected) (`sle-compare.0`) | I/O 0, 3 | 82008 | 0 | 0 |
| sda2506_mem_read, sda2506_mem_prog (`sda2506.0`) | D 0 | 248182 | 0 | 0 |
| sda2506 (controller) (`sda2506.1`) | D 0 | 247046 | 121860 | 0 |
| gpib_source, gpib_acceptor (`gpib-link.0`) | DIO 0–7, control 8–15 | 267 | 266 | 0 |
| gpib_source, gpib_device, gpib_ppoll (`gpib-poll.0`) | DIO 0–7, control 8–15 | 867 | 866 | 0 |
| gpib_source, gpib_device (`gpib-device.0`) | DIO 0–7, control 8–15 | 1764 | 1763 | 0 |
| mdio (`mdio.0`) | MDIO 2 | 2789 | 1720 | 0 |
| wiegand_tx, wiegand_rx (`wiegand.0`) | D0 0, D1 1 | 112248 | 112232 | 0 |
| maple_tx, maple_rx (`maple.0`) | SDCKA 0, SDCKB 1 | 9883 | 7020 | 1 |
| cjtag, cjtag_target (`cjtag.0`) | TMSC 1, 2 | 2766 | 885 | 0 |
| avr_pdi (`pdi.0`) | PDI_DATA 0 | 12948 | 5752 | 0 |
| pdi_device (`pdi-device.0`) | PDI_DATA 0 | 9863 | 960 | 0 |
| pjdl_tx, pjdl_busy, pjdl_rx, pjdl_reply (`pjdl.0`) | data 0, 1 | 134512 | 30980 | 0 |
| pd_encode, pd_bmc_tx, pd_bmc_rx (send) (`pd.0`) | CC 0 | 31697 | 12592 | 0 |
| pd_encode, pd_bmc_tx, pd_bmc_rx (receive) (`pd.1`) | CC 0 | 29077 | 0 | 0 |
| lin_tx (`lin.0`) | TX 0 | 9840 | 5236 | 0 |
| lin_rx, uart_tx (`lin-node.0`) | TX 0, RX 1 | 16679 | 14131 | 0 |
| dali_tx, dali_rx (`dali.0`) | TX 0, 2 and RX 1, 3 | 48108 | 48026 | 0 |
| dali_tx, dali_rx (unconnected) (`dali.1`) | TX 0, RX 1 | 1167 | 733 | 0 |
| can_tx, can_arb, can_rx (`can.0`) | TXD 4, RXD 5 | 13412 | 1000 | 0 |
| can_tx, can_arb, can_extended_rx, can_ack (`can-extended.0`) | TXD 4, RXD 5 | 5574 | 888 | 0 |
| can_checked_tx, can_runs, can_finish, can_extended_rx, can_recover (`can-errors.0`) | TXD 4, RXD 5 | 80067 | 720 | 0 |
| vpw_rx then vpw_tx (`vpw.0`) | TX and sense 14 | 108181 | 19920 | 0 |

## How to read the measurements

**Expected finding — I²C controller setup drives SDA and SCL high.**
The table and clock list show the restored driver. The checker counts
clocks 95–99 in all eight timing runs and 344–348 in `target.1`. The
tests mark these traces as expected failures only when both pads drive
high on exactly those clocks and data and enable never change together.
The target, listener, stand-in, 1-Wire, PS/2, humidity sensors, CEC, SWIM,
SDQ and SLE44xx showed neither violation. The only simultaneous data and
enable changes were on both Maple pads at clock 268.

The first column includes the pytest trace ID. Each row counts the union of
offending clocks across its listed pads. The two target rows partition one
capture by endpoint. Programs sharing pads or running in succession share a
row, including setup, idle, host operations, stalls and turnarounds. Each
independent model has its own clock 1, the first step after reset. The two
SDA2506 chips have different totals because their host accesses advance
their own models. The interval list below preserves every offending pad
and clock, including overlaps.

I checked the 42 PIO files in `sw/examples` and 39 in `verif/heldout/runs*`
on main at `ac3ebee` against the protocol pages, reports, pin assignments
and tests. `verif/heldout/second/` is absent at this revision. Neither ADB
nor Joybus appears in this tree. I included the external I²C and 1-Wire
programs used by the repository tests. The rows from MDIO onward extend
the same predicate to shared serial data, active-low pulse outputs and
logic signals for shared buses. A high in these rows means the pad cannot
be used directly as an open drain. Several of these interfaces require
active highs or a transceiver. This test makes no claim of a protocol
violation in those cases. Ordinary parallel buses, differential pairs,
one-way signals such as a radio envelope, and tri-state outputs with a
separate select were outside the open-drain survey.

Run from the repository root with `PIO_EXAMPLES` pointing to the `pio`
directory of pico-examples (tested at `0d62f75`).

```sh
python -m pytest -q -s -rx sw/tests/test_open_drain.py
```

[The replay list](../../verif/pads/cases.py) gives each test function,
seed or parameter and pad group. The checker retains the original Sim
recordings, stopping before external protocol decoding where applicable.
It uses `Sim.out` and `Sim.oe` sampled by `ModelBus._step` after the model
step, through both invert registers. For pads 8–15 the output always
drives and the input is separate. No resolved input is substituted for
output data. Starting from reset, the two masks are `data & enable` and
`(data ^ previous_data) & (enable ^ previous_enable)`, restricted to the
pads under test. The second flags possible skew even on release. A clock
can appear in both columns. The tests include synthetic opposing edges,
different-pad changes, inverted outputs and a cancelled rise.

For example, this prints the complete post-inversion Maple recording.
The same call accepts any key in `CASES`. The simulation index follows
creation order. The two target groups share simulation 0.

```sh
PYTHONPATH=sw:sw/tests:verif python - <<'PYTHON'
from pads.cases import CASES, replay
sim, = replay(*CASES["maple"][:4])
for clock, (data, oe) in enumerate(zip(sim.out, sim.oe), 1):
    for pin in (0, 1):
        print(clock, pin, data >> pin & 1, oe >> pin & 1)
PYTHON
```

## Findings and remedies

* **I²C controller setup** — From the host, a pad’s direction and its
  output-enable inversion cannot change in the same clock. They require
  separate writes, so the pad drives one level in between. The number of
  clocks depends on how fast the host writes. In these runs the gap was
  five clocks (125 ns at 40 MHz).
  * The [restored driver](../../sw/mimic/drivers/i2c.py#L90-L94) from
    `5ec9e49` drove SDA and SCL high for five clocks. It sets the latches
    high, sets direction, inverts the enables to release the pads, then
    clears the latches. Driving high preserves the idle bus level but
    violates open-drain operation and can contend with another device
    pulling low.
  * Clearing the latches first (`9de0d58`) drove both wires low for the
    same five clocks, 95–99 in the bench and 344–348 with the target.
    Every device on the bus sees that pulse. At 1000 ns delay in Fast-mode
    the target missed the first START and the first write failed.
* **SDA2506** — Only the controller sources D. The memory switches
  directions with data zero. The controller uses `out pins, 1` while
  enabled, including during programming. The report specifies an open
  drain on the memory side. For that property on both sides, change
  the controller to shift sink enables with a zero latch and release
  on ones. Static inversion cannot convert both driven levels.
* **IEEE 488** — All eight DIO pads pass in all three runs. Control
  outputs 8–15 (EOI, ATN, IFC, REN, DAV, NRFD, NDAC, SRQ) are dedicated.
  Their inverted idle highs actively drive. Neither a pad setting nor
  a program alone can float them. The [interface report](../../verif/heldout/runs2/ieee488/REPORT.md)
  calls for external bus drivers and sense feedback. Moving control to
  bidirectional pads would also need a different pin allocation and program.
* **Maple** — `set pindirs, 3 side 0b11` takes both lines high as it
  enables them on clock 268. Both go from (data, OE) = (0, 0) to
  (1, 1). Skew can briefly pull a line low. Preloading data a clock
  earlier removes that coincidence alone. To remove both findings,
  the program would need to leave data zero and side-set directions
  with inverted bit encoding. Inverting a pad cannot separate edges.
* **MDIO, Wiegand, cJTAG and both PDI roles** — MDIO drives preamble
  and data ones, Wiegand holds the inactive line high, and TMSC and
  PDI_DATA drive ones during their ownership intervals. For pulled-up
  operation each sender would need to encode lows as enables and release
  highs, including idle and turnaround. No fixed inversion suffices.
  A keeper alone on TMSC cannot supply the required pull-up.
* **PJDL and USB PD** — PJDL sends active highs on a pulled-down
  wire. The CC transmitter drives both BMC levels. No pad inversion
  preserves those waveforms while removing high drive. A different
  electrical interface and drive program would be required.
* **LIN, DALI and CAN** — TX sends idle or recessive ones and data
  ones. The receive pads contribute no findings. Their benches combine
  signals externally. Retain the bus interface for those levels.
  Direct sink-only signaling would need program changes to drive OE
  with zero data and a compatible pull-up, including the UART used by
  the LIN node. No static invert setting does this.
* **J1850 VPW** — Output 14 actively requests dominant pulses from a
  transceiver. This dedicated output has no OE control. Neither inversion
  nor a program alone makes it an open drain.

## I²C threshold sweep

I opened and read [NXP UM10204, Rev. 7.0, 1 October 2021](https://www.nxp.com/docs/en/user-guide/UM10204.pdf).
Table 10 on page 43 gives the I/O characteristics. The timing rows in
this revision are in **Table 11 on page 44**. In ns the minima for
tLOW, tHIGH and tSU;DAT are **4700, 4000, 250** for standard and
**1300, 600, 100** for fast. The same table gives a **300 ns** maximum
Fast-mode rise time for both SDA and SCL.

### High and low during controller setup

Both runs used the same bench. **High** is the restored setup and **low**
is the clear-first variant. Times are minima in ns, ordered **SCL low /
SCL high / SDA setup**. Transfers are **write status / combined read /
separate read**, with data bytes in hex. A dash means the read returned
`None`.

| Mode | Delay (ns) | Times (high) | Times (low) | Transfers (high) | Transfers (low) |
|---|---:|---|---|---|---|
| Standard | 0 | 4875 / 5200 / 2600 | 4875 / 5200 / 2600 | 0 / AD BE / 00 | 0 / AD BE / 00 |
| Standard | 100 | 4975 / 5100 / 2600 | 4975 / 5100 / 2600 | 0 / AD BE / 00 | 0 / AD BE / 00 |
| Standard | 300 | 5175 / 4900 / 2600 | 5175 / 4900 / 2600 | 0 / AD BE / 00 | 0 / AD BE / 00 |
| Standard | 1000 | 5875 / 4200 / 2600 | 5875 / 4200 / 2600 | 0 / AD BE / 00 | 0 / AD BE / 00 |
| Fast | 0 | 1150 / 1250 / 625 | 1150 / 1250 / 625 | 0 / AD BE / 00 | 0 / AD BE / 00 |
| Fast | 100 | 1250 / 1150 / 625 | 1250 / 1150 / 625 | 0 / AD BE / 00 | 0 / AD BE / 00 |
| Fast | 300 | 1450 / 950 / 625 | 1450 / 950 / 625 | 0 / AD BE / 00 | 0 / AD BE / 00 |
| Fast | 1000 | 2150 / 550 / 225 | 2175 / 550 / 225 | 0 / — / BE | -1 / — / 00 |

All seven cases through the respective rise-time limits matched exactly.
At 400 kbit/s the 0 and 100 ns cases still fall short of the low-time
minimum by 150 and 50 ns respectively. The 1000 ns Fast-mode stress case
still falls 50 ns short of the high-time minimum.

[The timing bench](../../verif/pads/timing.py) runs the same controller
and `set_scl_sda` sequence words at 40 MHz. Standard uses the driver's
standard option and divider 13 (96.15 kHz nominal). Fast uses the normal
sequence with divider 3.125 (400 kHz nominal). The controller in the
clone test is a software peer and has no chip output pads to time.

The stimulus follows `test_i2c._three_transfers` at address 0x50. Write
10 DE AD BE, write 11 followed by a repeated START and two-byte read,
then read one byte separately. Each wire starts high, falls immediately
when either endpoint sinks, and stays low for 0, 4, 12 or 40 samples
after the last sink releases. A fresh low cancels the rise. Both the
target and the model see the delayed levels, so the controller can wait
for SCL. The test's `bus_times` measures falling-to-rising and
rising-to-falling intervals and the time since the last SDA transition
at each SCL rise during transfers. START and STOP have separate high
intervals in that helper. The timing window begins after initialization.
Each column is an independent minimum.

### Why the first write fails with low setup at 1000 ns in Fast-mode

The transfer window starts at sample 0, clock 112 with high setup and
104 with low setup, counting from 1 at reset. Both pads are released.
With high setup both wires are already high. SDA falls at sample 23
while SCL is high, so the target sees START and the first write succeeds.

With low setup only three samples have elapsed since release. Both wires
still read low, with 37 of the 40 delay clocks left. The controller sinks
SDA at sample 24, cancelling its pending rise. SCL rises at sample 37
with SDA already low. The target sees no START and does not acknowledge
the address. The write returns -1 and never stores DE AD BE.

In both runs the target misses the repeated START and decodes 0x50 as data
after 0x11. The combined read fails. The separate read at 0x12 returns BE
with high setup and the initial 00 with low setup. The minima include
the malformed traffic.

This out-of-spec stress case uses a digital release-to-threshold delay.
The bench samples one threshold every 25 ns and cannot measure the
analog 30%–70% rise time specified in UM10204.

### Fastest measured Fast-mode rate with immediate rise

With the restored driver, **360.767 kbit/s nominal** at divider
**887/256 = 3.46484375** was the fastest setting that kept SCL low for
at least 1300 ns on this bench. The bit rate is 40 MHz / (32 × divider).
With zero delay on both wires, the three transfers succeeded and the
shortest low was 52 chip clocks.

| Setup | Divider | Nominal kbit/s | Minimum low (ns) | Minimum high (ns) | Minimum SDA setup (ns) |
|---|---|---:|---:|---:|---:|
| High | 883/256 | 362.401 | 1275 | 1375 | 675 |
| High | 886/256 | 361.174 | 1275 | 1375 | 675 |
| High | 887/256 | 360.767 | 1300 | 1375 | 675 |
| High | 888/256 | 360.360 | 1300 | 1375 | 675 |
| Low | 882/256 | 362.812 | 1275 | 1375 | 675 |
| Low | 883/256 | 362.401 | 1300 | 1375 | 675 |
| Low | 884/256 | 361.991 | 1275 | 1375 | 675 |

Starting at 800/256 (400 kbit/s), all 87 faster settings fell short with
high setup. With low setup (`9de0d58`), the fastest passing setting was
**362.401 kbit/s** at **883/256 = 3.44921875**, with all 83 faster
settings falling short. Setup changes when transfers begin. Fractional
ticks span different numbers of chip clocks, so the shortest low can
lose a clock even at the next slower setting. These results apply to
the reset phase and traffic above.

To reproduce the sweep from the repository root with `PIO_EXAMPLES` set,
vary only the divider passed to the bench at construction.

```sh
PYTHONPATH=sw:sw/tests:verif python - <<'PYTHON'
from pads import timing

class Sweep(timing.DelayedBus):
    def __init__(self, mode, ns):
        self.clock, self.data = timing.Wire(ns), timing.Wire(ns)
        timing.bus.I2CBench.__init__(self, standard_mode=False, clkdiv=d / 256)

timing.DelayedBus = Sweep
for d in range(800, 889):
    _, times, outcome = timing.measure("fast", 0)
    assert outcome == (0, [0xad, 0xbe], [0])
    print(d, 40_000_000 / (32 * d / 256), times)
PYTHON
```

## Every flagged clock

Ranges are inclusive and keyed by the trace IDs above. Each line gives
the predicate, pad number and clocks. All other samples passed both checks.

**target.1**

- high p4 — 344-348
- high p5 — 344-348

**standard-0**

- high p2 — 95-99
- high p3 — 95-99

**standard-100**

- high p2 — 95-99
- high p3 — 95-99

**standard-300**

- high p2 — 95-99
- high p3 — 95-99

**standard-1000**

- high p2 — 95-99
- high p3 — 95-99

**fast-0**

- high p2 — 95-99
- high p3 — 95-99

**fast-100**

- high p2 — 95-99
- high p3 — 95-99

**fast-300**

- high p2 — 95-99
- high p3 — 95-99

**fast-1000**

- high p2 — 95-99
- high p3 — 95-99

**sda2506.1**

- high p0 — 183-212, 303-332, 393-422, 943-1002, 1033-1092, 1243-1272, 1363-1392, 1423-61562,
  121943-122032, 122063-122182, 122213-122302, 182533-242872, 242903-242932, 243023-243052,
  243113-243142, 243613-243762, 243793-243852, 243883-243912, 244423-244662, 244693-244722,
  245243-245272, 245363-245392, 245453-245482, 245513-245542, 246053-246112, 246323-246352

**gpib-link.0**

- high p8 — 2-251
- high p9 — 2-267
- high p10 — 2-267
- high p11 — 2-267
- high p12 — 2-199, 211-219, 231-239, 251-259
- high p13 — 2-181, 183-203, 216-223, 236-243, 256-263
- high p14 — 2-181, 207-214, 227-234, 247-254, 267
- high p15 — 2-267

**gpib-poll.0**

- high p8 — 2-516, 549-713, 756-867
- high p9 — 2-867
- high p10 — 2-867
- high p11 — 2-867
- high p12 — 2-451, 473-492, 516-526, 548-669, 687-700, 713-727, 755-867
- high p13 — 2-867
- high p14 — 2-364, 407-582, 625-790, 833-867
- high p15 — 2-867

**gpib-device.0**

- high p8 — 2-1684, 1714-1764
- high p9 — 2-1764
- high p10 — 2-1764
- high p11 — 2-1764
- high p12 — 2-1074, 1093-1120, 1137-1158, 1186-1198, 1213-1222, 1242-1261, 1276-1293,
  1307-1331, 1352-1370, 1393-1414, 1435-1448, 1464-1483, 1494-1511, 1532-1546, 1568-1591,
  1603-1610, 1633-1650, 1659-1671, 1684-1694, 1713-1764
- high p13 — 2-299, 310-324, 339-760, 779-803, 824-840, 855-863, 878-889, 907-919, 937-949,
  971-985, 999-1023, 1034-1764
- high p14 — 2-284, 305-308, 330-337, 341-735, 766-777, 809-822, 844-853, 867-876, 893-905,
  923-935, 953-969, 994-997, 1029-1032, 1036-1764
- high p15 — 2-1764

**mdio.0**

- high p2 — 134-783, 804-823, 844-963, 1064-1083, 1104-1123, 1144-1163, 1204-1223, 1244-1263,
  1284-1303, 1324-1363, 1384-1403, 1457-2106, 2127-2166, 2267-2306, 2347-2366

**wiegand.0**

- high p0 — 17-1347, 1398-3347, 3398-6347, 6398-8347, 8398-9347, 9398-10347, 10398-11347,
  11398-13347, 13398-14347, 14398-16347, 16398-17347, 17398-18347, 18398-21347, 21398-23347,
  23398-24347, 24398-28347, 28398-29347, 29398-30347, 30398-31347, 31398-32347, 32398-33347,
  33398-34347, 34398-35347, 35398-36347, 36398-37347, 37398-38347, 38398-39347, 39398-40347,
  40398-41347, 41398-42347, 42398-43347, 43398-44347, 44398-45347, 45398-46347, 46398-47347,
  47398-48347, 48398-49347, 49398-50347, 50398-51347, 51398-53347, 53398-56347, 56398-86347,
  86398-87347, 87398-88347, 88398-89347, 89398-90347, 90398-91347, 91398-94347, 94398-95347,
  95398-96347, 96398-97347, 97398-98347, 98398-99347, 99398-100347, 100398-101347,
  101398-102347, 102398-103347, 103398-104347, 104398-105347, 105398-106347, 106398-107347,
  107398-108347, 108398-112248
- high p1 — 17-347, 398-2347, 2398-4347, 4398-5347, 5398-7347, 7398-12347, 12398-15347,
  15398-19347, 19398-20347, 20398-22347, 22398-25347, 25398-52347, 52398-57347, 57398-58347,
  58398-59347, 59398-60347, 60398-61347, 61398-62347, 62398-63347, 63398-64347, 64398-65347,
  65398-66347, 66398-67347, 67398-68347, 68398-69347, 69398-70347, 70398-71347, 71398-72347,
  72398-73347, 73398-74347, 74398-75347, 75398-76347, 76398-77347, 77398-78347, 78398-79347,
  79398-80347, 80398-81347, 81398-84347, 84398-85347, 85398-92347, 92398-93347, 93398-109347,
  109398-112248

**maple.0**

- high p0 — 268-273, 376-393, 418-429, 454-465, 490-501, 526-537, 562-573, 586-609, 622-645,
  658-681, 694-717, 742-753, 778-789, 802-825, 838-861, 874-897, 910-933, 946-969, 994-1005,
  1030-1041, 1066-1077, 1090-1131, 1144-1155, 1168-1191, 1564-1569, 1672-1689, 1714-1725,
  1750-1761, 1774-1797, 1822-1833, 1846-1869, 1882-1905, 1930-1941, 1966-1977, 1990-2013,
  2038-2049, 2062-2085, 2098-2121, 2146-2157, 2170-2193, 2206-2229, 2242-2265, 2278-2301,
  2326-2337, 2362-2373, 2398-2409, 2422-2445, 2458-2481, 2506-2517, 2530-2553, 2566-2589,
  2614-2625, 2650-2661, 2674-2697, 2722-2733, 2758-2769, 2794-2805, 2830-2841, 2866-2877,
  2902-2913, 2938-2949, 2962-2985, 2998-3021, 3034-3057, 3082-3093, 3106-3129, 3154-3165,
  3178-3201, 3214-3237, 3262-3273, 3286-3309, 3322-3345, 3370-3381, 3406-3417, 3442-3453,
  3478-3489, 3514-3525, 3550-3561, 3586-3597, 3622-3633, 3646-3669, 3682-3705, 3718-3741,
  3754-3777, 3790-3813, 3826-3849, 3874-3885, 3910-3921, 3934-3957, 3982-3993, 4006-4029,
  4042-4065, 4090-4101, 4114-4137, 4150-4173, 4186-4209, 4222-4245, 4258-4281, 4294-4317,
  4330-4353, 4366-4389, 4402-4425, 4450-4461, 4474-4497, 4510-4533, 4558-4569, 4582-4605,
  4618-4641, 4666-4677, 4690-4731, 4744-4755, 4768-4791, 5173-5178, 5281-5298, 5323-5334,
  5359-5370, 5383-5406, 5431-5442, 5455-5478, 5503-5514, 5527-5550, 5575-5586, 5599-5622,
  5635-5658, 5671-5694, 5707-5730, 5743-5766, 5791-5802, 5827-5838, 5851-5874, 5887-5910,
  5935-5946, 5971-5982, 5995-6018, 6043-6054, 6079-6090, 6103-6126, 6139-6162, 6187-6198,
  6211-6234, 6259-6270, 6295-6306, 6319-6342, 6367-6378, 6403-6414, 6427-6450, 6463-6486,
  6499-6522, 6535-6558, 6583-6594, 6607-6630, 6655-6666, 6691-6702, 6715-6738, 6763-6774,
  6787-6810, 6835-6846, 6871-6882, 6907-6918, 6931-6954, 6967-6990, 7015-7026, 7039-7062,
  7075-7098, 7111-7134, 7147-7170, 7195-7206, 7219-7242, 7267-7278, 7303-7314, 7327-7350,
  7375-7386, 7399-7422, 7447-7458, 7483-7494, 7507-7530, 7543-7566, 7591-7602, 7615-7638,
  7651-7674, 7687-7710, 7723-7746, 7759-7782, 7795-7818, 7831-7854, 7867-7890, 7903-7926,
  7951-7962, 7975-7998, 8023-8034, 8047-8070, 8083-8106, 8119-8142, 8167-8178, 8203-8214,
  8239-8250, 8263-8286, 8311-8322, 8335-8358, 8383-8394, 8419-8430, 8443-8466, 8479-8502,
  8515-8538, 8551-8574, 8599-8610, 8635-8646, 8659-8682, 8707-8718, 8731-8754, 8779-8790,
  8803-8826, 8851-8862, 8887-8898, 8923-8934, 8947-8970, 8995-9006, 9031-9042, 9067-9078,
  9103-9114, 9139-9150, 9163-9186, 9199-9222, 9235-9258, 9283-9294, 9319-9330, 9355-9366,
  9391-9402, 9415-9438, 9463-9492, 9505-9516, 9529-9552
- high p1 — 268-279, 292-303, 316-327, 340-351, 364-387, 400-411, 436-447, 472-483, 508-519,
  544-555, 568-591, 616-627, 652-663, 688-699, 724-735, 748-771, 784-807, 820-843, 856-879,
  904-915, 928-951, 964-987, 1012-1023, 1036-1059, 1084-1095, 1108-1119, 1180-1191, 1564-1575,
  1588-1599, 1612-1623, 1636-1647, 1660-1683, 1696-1707, 1732-1743, 1768-1779, 1804-1815,
  1828-1851, 1876-1887, 1912-1923, 1936-1959, 1972-1995, 2020-2031, 2044-2067, 2092-2103,
  2116-2139, 2164-2175, 2200-2211, 2236-2247, 2260-2283, 2296-2319, 2344-2355, 2368-2391,
  2404-2427, 2440-2463, 2476-2499, 2524-2535, 2560-2571, 2596-2607, 2620-2643, 2668-2679,
  2704-2715, 2728-2751, 2776-2787, 2812-2823, 2848-2859, 2884-2895, 2920-2931, 2944-2967,
  2992-3003, 3028-3039, 3064-3075, 3100-3111, 3136-3147, 3160-3183, 3208-3219, 3244-3255,
  3268-3291, 3316-3327, 3352-3363, 3376-3399, 3412-3435, 3448-3471, 3484-3507, 3532-3543,
  3556-3579, 3592-3615, 3640-3651, 3664-3687, 3712-3723, 3736-3759, 3772-3795, 3808-3831,
  3844-3867, 3880-3903, 3928-3939, 3964-3975, 4000-4011, 4024-4047, 4072-4083, 4096-4119,
  4132-4155, 4180-4191, 4204-4227, 4240-4263, 4288-4299, 4324-4335, 4348-4371, 4396-4407,
  4432-4443, 4456-4479, 4504-4515, 4528-4551, 4576-4587, 4612-4623, 4636-4659, 4672-4695,
  4708-4719, 4780-4791, 5173-5184, 5197-5208, 5221-5232, 5245-5256, 5269-5292, 5305-5316,
  5341-5352, 5377-5388, 5401-5424, 5449-5460, 5473-5496, 5509-5532, 5545-5568, 5581-5604,
  5617-5640, 5665-5676, 5689-5712, 5737-5748, 5761-5784, 5797-5820, 5845-5856, 5881-5892,
  5917-5928, 5941-5964, 5989-6000, 6025-6036, 6049-6072, 6085-6108, 6133-6144, 6169-6180,
  6205-6216, 6229-6252, 6265-6288, 6301-6324, 6337-6360, 6373-6396, 6421-6432, 6445-6468,
  6481-6504, 6517-6540, 6565-6576, 6601-6612, 6637-6648, 6673-6684, 6709-6720, 6733-6756,
  6781-6792, 6817-6828, 6853-6864, 6877-6900, 6913-6936, 6949-6972, 6997-7008, 7033-7044,
  7057-7080, 7105-7116, 7141-7152, 7177-7188, 7213-7224, 7249-7260, 7285-7296, 7309-7332,
  7345-7368, 7381-7404, 7417-7440, 7453-7476, 7489-7512, 7537-7548, 7561-7584, 7597-7620,
  7633-7656, 7681-7692, 7705-7728, 7753-7764, 7777-7800, 7813-7836, 7861-7872, 7897-7908,
  7921-7944, 7957-7980, 8005-8016, 8041-8052, 8077-8088, 8113-8124, 8137-8160, 8173-8196,
  8209-8232, 8257-8268, 8281-8304, 8317-8340, 8353-8376, 8401-8412, 8425-8448, 8473-8484,
  8497-8520, 8533-8556, 8581-8592, 8605-8628, 8641-8664, 8677-8700, 8713-8736, 8761-8772,
  8797-8808, 8821-8844, 8857-8880, 8893-8916, 8941-8952, 8977-8988, 9001-9024, 9037-9060,
  9073-9096, 9121-9132, 9145-9168, 9181-9204, 9217-9240, 9265-9276, 9301-9312, 9337-9348,
  9361-9384, 9409-9420, 9445-9456, 9469-9480, 9541-9552
- together p0 — 268
- together p1 — 268

**cjtag.0**

- high p1 — 268-277, 283-287, 293-297, 303-307, 313-317, 323-568, 579-583, 589-593, 599-603,
  609-613, 634-653, 684-693, 738-756, 769-786, 799-816, 829-846, 859-876, 889-896, 936-953,
  966-983, 996-1003, 1026-1033, 1056-1063, 1086-1093, 1146-1163, 1176-1193, 1206-1213,
  1265-1282, 1295-1302, 1325-1332, 1445-1452, 1505-1512, 1595-1602, 1625-1632, 1655-1662,
  1745-1752, 1865-1872, 1925-1932, 1955-1962, 1985-1992, 2045-2052, 2075-2082, 2195-2202,
  2225-2232, 2255-2262, 2293-2302, 2315-2332, 2345-2352, 2404-2411, 2434-2441, 2464-2471,
  2494-2501, 2524-2531, 2554-2561, 2584-2591, 2614-2621, 2644-2651, 2674-2681, 2704-2711
- high p2 — 1074-1078, 1433-1437, 1523-1527, 1553-1557, 1583-1587, 1613-1617, 1643-1647,
  1733-1737, 1883-1887, 1913-1917, 1943-1947, 2003-2007, 2153-2157, 2273-2277

**pdi.0**

- high p0 — 189-270, 303-318, 375-386, 391-406, 415-418, 423-438, 443-446, 463-470, 475-490,
  511-514, 527-542, 547-550, 555-558, 567-594, 611-626, 635-646, 651-658, 663-670, 687-698,
  711-718, 727-734, 739-750, 759-770, 779-802, 811-818, 827-830, 835-838, 843-854, 859-862,
  867-874, 891-906, 919-926, 939-958, 967-978, 983-986, 999-1010, 1015-1026, 1047-1062,
  1079-1086, 1103-1110, 1215-1226, 1231-1238, 1251-1254, 1259-1262, 1267-1278, 1291-1294,
  1315-1330, 1371-1382, 1423-1434, 1475-1538, 1551-1554, 1563-1570, 1575-1590, 1595-1602,
  1607-1614, 1623-1642, 1647-1654, 1671-1678, 1683-1694, 1707-1710, 1723-1746, 1787-1798,
  1807-1810, 1819-1826, 1831-1834, 1839-1850, 1859-1862, 1867-1870, 1875-1878, 1887-1898,
  2051-2062, 2087-2114, 2119-2150, 2155-2166, 2183-2186, 2199-2202, 2207-2218, 2235-2242,
  2247-2254, 2259-2270, 2275-2278, 2283-2290, 2299-2322, 2327-2330, 2335-2338, 2351-2354,
  2359-2374, 2379-2386, 2391-2394, 2399-2402, 2407-2426, 2431-2434, 2443-2446, 2459-2478,
  2487-2490, 2499-2502, 2519-2530, 2555-2558, 2563-2566, 2571-2582, 2587-2594, 2599-2602,
  2619-3006, 3031-3034, 3043-3054, 3639-3650, 3679-3686, 3691-3702, 3711-3718, 3735-3754,
  3759-3770, 3779-3786, 3791-3806, 3815-3818, 3823-3826, 3839-3858, 3871-3874, 3879-3886,
  3895-3910, 3927-3930, 3943-3946, 3951-3962, 3967-3970, 3975-3982, 3995-3998, 4003-4014,
  4019-4022, 4039-4042, 4047-4066, 4107-4118, 4159-4218, 4223-4226, 4231-4234, 4259-4270,
  4275-4278, 4283-4290, 4299-4322, 4331-4334, 4351-4370, 4475-4486, 4495-4498, 4511-4514,
  4527-4534, 4687-4698, 4723-4726, 4731-4734, 4739-4750, 4759-4766, 4791-4802, 4807-4810,
  4815-4818, 4827-4830, 4839-4850, 5531-5630, 5635-5642, 5647-5650, 5659-5662, 5671-5682,
  5687-5690, 5711-5734, 5739-5742, 5751-5770, 5775-5786, 5791-5794, 5819-5822, 5827-5838,
  5843-5846, 5851-5858, 5875-5890, 5907-5918, 5927-5942, 5947-5950, 5955-5974, 5983-5994,
  6007-6010, 6015-6018, 6023-6030, 6035-6046, 6055-6062, 6087-6098, 6107-6126, 6131-6134,
  6139-6150, 6167-6170, 6179-6182, 6191-6198, 6351-6362, 6367-6374, 6387-6390, 6395-6398,
  6403-6414, 6455-6466, 6507-6518, 6559-6570, 6611-6622, 6647-6650, 6655-6658, 6663-6674,
  6715-6790, 6795-6802, 6815-6818, 6823-6826, 6831-6842, 6851-6854, 6879-6894, 6935-6946,
  6987-6998, 7039-7050, 7055-7066, 7075-7082, 7087-7102, 7107-7122, 7131-7134, 7139-7154,
  7159-7166, 7175-7178, 7191-7206, 7215-7238, 7247-7258, 7271-7278, 7291-7310, 7315-7326,
  7331-7334, 7339-7346, 7351-7362, 7367-7370, 7379-7390, 7395-7414, 7423-7426, 7431-7450,
  7455-7466, 7471-7474, 7491-7502, 7507-7518, 7523-7534, 7543-7546, 7551-7570, 7579-7582,
  7587-7602, 7607-7622, 7631-7634, 7639-7658, 7663-7674, 7679-7686, 7695-7702, 7707-7726,
  7743-7746, 7763-7778, 7787-7790, 7795-7798, 7807-7814, 7819-7830, 7835-7854, 7859-7862,
  7871-7882, 7903-7914, 7919-7930, 7987-7998, 8003-8006, 8035-8050, 8055-8058, 8063-8066,
  8083-8098, 8203-8298, 8307-8310, 8323-8326, 8331-8350, 8355-8358, 8387-8402, 8443-8454,
  8495-8506, 8511-8522, 8531-8534, 8547-8554, 8947-8958, 8963-8966, 8991-8994, 8999-9006,
  9063-9074, 9087-9090, 9111-9126, 9131-9134, 9155-9158, 9167-9178, 9183-9186, 9191-9194,
  9207-9214, 9219-9226, 9283-9438, 9443-9446, 9463-9466, 9471-9490, 9495-9498, 9503-9506,
  9531-9542, 9583-9594, 9599-9610, 9619-9626, 9631-9646, 9651-9654, 9667-9670, 9687-9698,
  9703-9714, 9723-9734, 9739-9750, 9763-9766, 9771-9774, 9779-9786, 9791-9802, 9807-9814,
  9823-9838, 9843-9854, 9871-9878, 9895-9906, 9919-9922, 9927-9934, 9943-9958, 9963-9970,
  9979-9994, 9999-10010, 10027-10034, 10039-10046, 10051-10062, 10071-10082, 10091-10094,
  10103-10114, 10127-10138, 10143-10146, 10155-10166, 10175-10178, 10183-10186, 10191-10218,
  10223-10230, 10239-10242, 10251-10254, 10259-10270, 10279-10282, 10287-10306, 10311-10322,
  10335-10342, 10347-10350, 10359-10374, 10395-10406, 10411-10426, 10435-10438, 10443-10450,
  10455-10458, 10467-10478, 10483-10490, 10495-10498, 10503-10506, 10519-10530, 10547-10550,
  10555-10558, 10563-10582, 10587-10590, 10599-10602, 10615-10634, 10639-10642, 10647-10650,
  10655-10666, 10671-10686, 10691-10694, 10711-10718, 10723-10738, 10751-10754, 10759-10766,
  10771-10774, 10779-10790, 10795-10798, 10803-10806, 10815-10842, 10859-10862, 10867-10878,
  10883-10894, 10899-10906, 10911-10914, 10919-10922, 10935-10942, 11143-11154, 11159-11162,
  11167-11170, 11179-11186, 11195-11206, 11231-11234, 11243-11258, 11263-11270, 11279-11294,
  11299-11418, 11423-11426, 11451-11454, 11459-11466, 11523-11534, 11539-11550, 11559-11566,
  11571-11586, 11591-11606, 11611-11614, 11619-11622, 11627-11638, 11643-11646, 11655-11666,
  11671-11690, 11695-11706, 11711-11714, 11731-11742, 11751-11754, 11759-11762, 11767-11774,
  11783-11794, 11819-11846, 11851-11882, 11887-11898, 11915-11918, 11931-11934, 11939-11950,
  11967-11974, 11979-11986, 11991-12002, 12007-12010, 12015-12022, 12031-12054, 12059-12062,
  12067-12070, 12083-12086, 12091-12106, 12111-12118, 12123-12126, 12131-12134, 12139-12158,
  12163-12166, 12175-12178, 12191-12210, 12219-12222, 12231-12234, 12251-12262, 12267-12270,
  12287-12290, 12295-12314, 12319-12322, 12351-12366, 12407-12490, 12495-12498, 12503-12506,
  12515-12522, 12531-12542, 12547-12562, 12571-12574, 12579-12594, 12611-12614, 12631-12646,
  12659-12678, 12683-12698, 12703-12714, 12719-12722, 12727-12734, 12739-12948

**pdi-device.0**

- high p0 — 2674-2733, 2746-2781, 3286-3321, 3334-3369, 3382-3405, 3898-3909, 3922-3945,
  3958-3981, 3994-4029, 4534-4581, 4630-4653, 5182-5205, 5230-5277, 5806-5817, 5830-5841,
  5878-5901, 6394-6405, 6418-6429, 6454-6465, 6490-6525, 7018-7077, 7114-7149, 7654-7665,
  7678-7689, 7714-7737, 7750-7773, 8266-8313, 8338-8349, 8362-8397, 8902-8913, 8950-8961,
  8998-9021, 9526-9537, 9550-9561, 9574-9645

**pjdl.0**

- high p0 — 58911-61550, 62591-65190, 66231-68830, 69871-72470, 73511-77670, 81831-84430,
  85471-90670, 91711-92750, 94311-94570
- high p1 — 94615-97214, 98255-100854, 102935-105014

**pd.0**

- high p0 — 3722-3788, 3856-3988, 4056-4121, 4256-4321, 4389-4521, 4589-4654, 4789-4854,
  4922-5054, 5122-5188, 5322-5388, 5455-5588, 5655-5721, 5855-5921, 5989-6121, 6189-6254,
  6389-6454, 6522-6654, 6722-6787, 6922-6987, 7055-7187, 7255-7321, 7455-7521, 7588-7721,
  7788-7854, 7988-8054, 8122-8254, 8322-8387, 8522-8587, 8655-8787, 8855-8920, 9055-9120,
  9188-9320, 9388-9454, 9588-9654, 9721-9854, 9921-9987, 10121-10187, 10255-10387, 10455-10520,
  10655-10720, 10788-10920, 10988-11053, 11188-11253, 11321-11453, 11521-11587, 11721-11787,
  11854-11987, 12054-12120, 12254-12387, 12521-12587, 12654-12720, 12788-12920, 13054-13186,
  13254-13320, 13387-13453, 13587-13653, 13721-13786, 13854-13986, 14121-14253, 14321-14386,
  14454-14520, 14654-14786, 14854-14920, 15054-15120, 15187-15253, 15320-15386, 15454-15586,
  15654-15719, 15854-15919, 15987-16119, 16254-16319, 16387-16453, 16520-16586, 16654-16719,
  16787-16853, 16920-17053, 17187-17253, 17320-17452, 17520-17586, 17720-17852, 17920-17986,
  18120-18252, 18320-18386, 18453-18519, 18587-18652, 18720-18786, 18920-18986, 19053-19119,
  19187-19252, 19320-19386, 19453-19585, 19653-19719, 19853-19985, 20053-20119, 20253-20319,
  20386-20452, 20520-20585, 20653-20719, 20786-20919, 20986-21052, 21120-21185, 21253-21319,
  21386-21452, 21520-21585, 21719-21785, 21853-21918, 21986-22052, 22119-22185, 22253-22385,
  22453-22518, 22586-22652, 22719-22785, 22919-22985, 23053-23118, 23186-23252, 23319-23385,
  23453-23518, 23586-23718, 23786-23851, 23919-23985, 24052-24118, 24186-24251, 24319-24385,
  24519-24585, 24652-24718, 24786-24851, 24919-25051, 25186-25251, 25319-25451, 25519-25585,
  25652-25718, 25786-25851, 25919-25984, 26119-26251, 26319-26384, 26452-26518, 26652-26718,
  26785-26851, 26919-26984, 27052-27118, 27185-27318, 27385-27451, 27519-27584, 27652-27718,
  27852-27918, 27985-28117, 28185-28251, 28385-28451, 28518-28584, 28652-28784

**lin.0**

- high p0 — 61-157, 606-641, 674-705, 738-769, 802-833, 866-897, 930-961, 994-1025, 1122-1153,
  1250-1281, 1314-1345, 1570-1601, 1666-1697, 1890-1921, 1954-2017, 2210-2241, 2338-2369,
  2530-2561, 2658-2689, 2754-2881, 3330-3365, 3398-3429, 3462-3493, 3526-3557, 3590-3621,
  3654-3685, 3782-3909, 3974-4005, 4038-4325, 4358-4645, 4678-4965, 4998-5285, 5318-5605,
  5638-5925, 5958-6245, 6278-6565, 6854-6885, 7334-7369, 7402-7433, 7466-7497, 7530-7561,
  7594-7625, 7658-7689, 7946-8009, 8266-8329, 8362-8585, 8618-8649, 8682-8905, 8938-9840

**lin-node.0**

- high p0 — 53-1854, 1919-2046, 2079-2174, 2207-2238, 2271-2334, 2367-2398, 2431-2494,
  2559-2718, 2751-2814, 2847-2974, 3007-3134, 3167-3230, 3295-3358, 3391-11066, 11099-11130,
  11355-11386, 11451-11482, 11675-11706, 11739-11802, 11995-12026, 12123-12154, 12315-12346,
  12379-12410, 12443-12474, 12635-12666, 12731-12794, 12955-12986, 13019-13114, 13275-13306,
  13435-13466, 13595-13626, 13659-13722, 13755-13818, 13851-16679

**dali.0**

- high p0 — 248-1009, 1042-1105, 1138-1169, 1202-1233, 1298-1361, 1394-1425, 1490-1521,
  1554-1585, 1618-1681, 1714-1745, 1810-1873, 1906-1937, 1970-2001, 2066-3581, 3614-3677,
  3710-3741, 3774-3805, 3870-3933, 3966-3997, 4062-4093, 4126-4157, 4190-4253, 4318-4381,
  4414-4445, 4478-4509, 4542-4573, 4606-4637, 4670-6149, 6182-6245, 6278-6309, 6342-6373,
  6438-6501, 6534-6565, 6630-6693, 6726-6757, 6822-6885, 6918-6949, 7014-7045, 7078-7141,
  7206-7517, 7550-7613, 7646-7677, 7710-7741, 7806-7869, 7902-7933, 7998-8029, 8062-8093,
  8126-8189, 8254-8317, 8350-8381, 8414-8445, 8478-8509, 8542-8573, 8606-10205, 10238-10301,
  10334-10365, 10398-10429, 10494-10557, 10590-10621, 10686-10717, 10750-10781, 10814-10877,
  10910-10941, 11006-11069, 11102-11133, 11166-11197, 11230-11261, 11294-12773, 12806-12837,
  12870-12901, 12934-12965, 12998-13029, 13062-13093, 13126-13157, 13190-13221, 13254-13285,
  13318-13381, 13414-13445, 13478-13509, 13542-13573, 13606-13637, 13670-13701, 13734-13765,
  13798-13829, 13862-14141, 14174-14237, 14270-14301, 14334-14365, 14430-14493, 14526-14557,
  14622-14653, 14686-14717, 14750-14813, 14878-14941, 14974-15005, 15038-15069, 15102-15133,
  15166-15197, 15230-16761, 16794-16857, 16890-16921, 16954-16985, 17050-17113, 17146-17177,
  17242-17273, 17306-17337, 17370-17433, 17466-17497, 17562-17625, 17658-17689, 17722-17753,
  17786-17817, 17850-19329, 19362-19425, 19458-19489, 19522-19553, 19618-19681, 19746-19809,
  19874-19905, 19938-20001, 20034-20065, 20130-20193, 20226-20257, 20290-20321, 20386-21905,
  21938-22001, 22034-22065, 22098-22129, 22194-22257, 22290-22321, 22386-22417, 22450-22481,
  22514-22577, 22610-22641, 22706-22769, 22802-22833, 22866-22897, 22962-24473, 24506-24569,
  24602-24633, 24666-24697, 24762-24825, 24890-24953, 25018-25049, 25082-25145, 25178-25209,
  25274-25337, 25370-25401, 25434-25465, 25530-27045, 27078-27141, 27174-27205, 27238-27269,
  27334-27397, 27430-27461, 27526-27589, 27622-27653, 27686-27717, 27750-27781, 27814-27845,
  27878-27909, 27942-27973, 28006-28037, 28102-28413, 28446-28477, 28510-28541, 28574-28605,
  28638-28669, 28702-28733, 28766-28797, 28830-28861, 28894-28957, 29022-29053, 29086-29117,
  29150-29181, 29214-29245, 29278-29309, 29342-29373, 29406-29437, 29470-29781, 29814-29877,
  29910-29941, 29974-30005, 30070-30133, 30166-30197, 30262-30293, 30326-30357, 30390-30453,
  30518-30581, 30614-30645, 30678-30709, 30742-30773, 30806-30837, 30870-32381, 32414-32477,
  32510-32541, 32574-32605, 32670-32733, 32766-32797, 32862-32925, 32990-33053, 33086-33117,
  33150-33181, 33214-33245, 33278-33309, 33342-33373, 33406-33437, 33470-33749, 33782-33813,
  33846-33877, 33910-33941, 33974-34005, 34038-34069, 34102-34133, 34166-34197, 34230-34293,
  34358-34389, 34422-34453, 34486-34517, 34550-34581, 34614-34645, 34678-34709, 34742-34773,
  34806-35117, 35150-35213, 35246-35277, 35310-35341, 35406-35469, 35502-35533, 35598-35629,
  35662-35693, 35726-35789, 35854-35917, 35950-35981, 36014-36045, 36078-36109, 36142-36173,
  36206-37717, 37750-37813, 37846-37877, 37910-37941, 38006-38069, 38102-38133, 38198-38261,
  38326-38357, 38390-38421, 38454-38485, 38518-38549, 38582-38613, 38646-38709, 38774-39085,
  39118-39149, 39182-39213, 39246-39277, 39310-39341, 39374-39405, 39438-39469, 39502-39533,
  39566-39629, 39694-39725, 39758-39789, 39822-39853, 39886-39917, 39950-39981, 40014-40045,
  40078-40109, 40142-40453, 40486-40549, 40582-40613, 40646-40677, 40742-40805, 40838-40869,
  40934-40965, 40998-41029, 41062-41125, 41190-41253, 41286-41317, 41350-41381, 41414-41445,
  41478-41509, 41542-43053, 43086-43149, 43182-43213, 43246-43277, 43342-43405, 43438-43469,
  43534-43597, 43662-43693, 43726-43757, 43790-43821, 43854-43885, 43918-43949, 43982-44013,
  44046-44109, 44142-44421, 44454-44485, 44518-44549, 44582-44613, 44646-44677, 44710-44741,
  44774-44805, 44838-44869, 44902-44965, 45030-45061, 45094-45125, 45158-45189, 45222-45253,
  45286-45317, 45350-45381, 45414-45445, 45478-45789, 45822-45885, 45918-45949, 45982-46013,
  46078-46141, 46174-46205, 46270-46301, 46334-46365, 46398-46461, 46526-46589, 46622-46653,
  46686-46717, 46750-46781, 46814-46845, 46878-48108
- high p2 — 83-2620, 2653-2684, 2717-2748, 2781-2812, 2845-2876, 2909-2940, 2973-3004,
  3037-3068, 3101-3132, 3165-5188, 5221-5252, 5285-5316, 5349-5380, 5413-5444, 5477-5508,
  5541-5572, 5605-5636, 5669-5732, 5765-9180, 9213-9276, 9341-9404, 9437-9468, 9533-9564,
  9597-9660, 9725-11812, 11845-11908, 11941-11972, 12005-12036, 12069-12100, 12133-12164,
  12229-12292, 12325-12356, 12389-15804, 15837-15900, 15933-15964, 15997-16028, 16061-16092,
  16125-16156, 16189-16220, 16253-16284, 16317-16348, 16381-18368, 18401-18464, 18497-18528,
  18561-18592, 18625-18656, 18689-18720, 18753-18784, 18817-18848, 18881-18912, 18945-23512,
  23545-23576, 23609-23640, 23673-23704, 23737-23768, 23801-23832, 23865-23896, 23929-23960,
  23993-24024, 24057-31420, 31453-31516, 31549-31580, 31613-31644, 31677-31708, 31741-31772,
  31805-31836, 31869-31900, 31965-36756, 36789-36820, 36853-36916, 36949-36980, 37013-37044,
  37077-37108, 37141-37172, 37205-37236, 37269-37300, 37333-42092, 42125-42156, 42189-42220,
  42253-42284, 42317-42348, 42381-42412, 42445-42476, 42509-42572, 42637-47428, 47461-47492,
  47525-47556, 47589-47620, 47653-47684, 47717-47748, 47781-47812, 47845-47876, 47909-47972,
  48005-48108

**dali.1**

- high p0 — 83-444, 477-540, 573-604, 637-668, 733-796, 829-860, 925-956, 989-1020, 1053-1116,
  1149-1167

**can.0**

- high p4 — 2741-2764, 2789-2812, 2837-2860, 2885-2908, 2933-2956, 2981-2996, 5055-5078,
  5103-5126, 5151-5174, 5199-5222, 5247-5270, 5295-5318, 5415-5438, 5511-5558, 5583-5678,
  5703-5774, 5799-5822, 5847-5870, 5895-5966, 6015-6038, 6087-6158, 6207-6278, 6303-6326,
  6375-6422, 6447-6494, 6567-6590, 6615-6662

**can-extended.0**

- high p4 — 1131-1178, 1227-1250, 1323-1418, 1443-1466, 1539-1562, 1587-1610, 1635-1682,
  1731-1802, 1923-1970, 2091-2114, 2211-2330, 2355-2474, 2523-2546, 2595-2714, 2739-2762,
  2835-2882

**can-errors.0**

- high p4 — 1913-2008, 2105-2152, 2345-2392, 2633-2680, 2777-2824, 2873-3016, 3161-3256,
  3305-3352, 3401-3448, 3497-3592

**vpw.0**

- high p14 — 46496-48495, 49136-49775, 51056-52335, 53616-54255, 54896-56175, 56816-58095,
  58736-60015, 60656-61935, 62576-63215, 63856-64495, 65136-65775, 66416-67055, 67696-68335,
  68976-70255, 70896-71535, 72176-73455, 74096-74735, 75376-76655, 77936-78575, 79216-79855,
  80496-81135

## What was not checked

No ADB, Joybus or second-directory source was available on the checked
revision. The replays cover the listed stimuli, without exhaustive data,
clock phases, fault cases or external decoder verdicts. I did not check
RTL, routed delays, physical skew, drive current, board transceivers,
analog pull-ups or full I²C compliance.
