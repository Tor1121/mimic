# DE10-Standard bench run · Monday, December 21, 2026

> **[E1 rehearsal](adopting-e1.md) · Do not merge.** Repeat the board runs with new images at both frequencies. Keep default and option-enabled logs separate. Earlier build and board results belong to their recorded revisions. [E1 physical record](adopting-e1.md#physical-record).

**This is the plan as written before the session.** Four runs were made that evening (3, 8, 16 and 18, with timing for the 48 and 40 MHz images) and all four passed. [The results](../flow/fpga/de10_standard/README.md#december-21-2026) are on the board page. The rest is still open.

## One-day order

**Before Monday · no board needed.** Set up [the evidence folder](#full-run-list)
and run the simulations in 1. In Quartus Prime Lite with Cyclone V support,
compile these images from the same commit. Allow about 80 minutes for 2
and 20 minutes for 2a. Stage the debugger and assemble `i2c_bus.py` (13)
while Quartus runs.

- **Run 2** — build `de10_mimic_48` at 48 MHz and `de10_mimic` at **40 MHz**
  even if 48 passes. Build 10 MHz for the debugger, 24 MHz as its spare
  and 20 MHz for optional Ethernet TX diagnostics.
- **Run 2a** — compile `de10_mimic_vga` separately at 48 MHz. Check all
  29 pin assignments and the forwarded `VGA_DAC` clock.
- Keep each SOF, build log, fit and timing reports. Record the actual
  clock and worst setup and hold slack in `timing.txt`. Load only a
  successful fit with the right clocks and positive slack on both checks.

For example, at 48 MHz the clock period is 1,000 / 48 = 20.833 ns.
Find that generated clock in the timing report, then its worst setup
and hold slack. A setup margin of +0.3 ns and hold of −0.1 ns would
fail. The 50 MHz board input alone does not show that the generated
clock was checked. For [VGA](../flow/fpga/de10_standard/vga/README.md)
also check the paths to the converter on the forwarded clock.

**If 48 MHz misses timing or is unverified**, save the failing report,
record MISSES or UNKNOWN and use the passing 40 MHz build with `link(40)`
for self-test. Leave the 48 MHz loopback and full-speed keyboard OPEN. Go straight to store ping.
Ping and I²C need a passing 40 MHz build either way. VGA depends on its
own timing verdict. Never run the keyboard or VGA at 40 MHz.

**Six hours from power-up.** Times include wiring, retries and saving evidence
under `$E`. Power down both boards before rewiring. Remove the previous
experiment, reload the indicated image (3) and repeat the SPI check (4)
at the loaded clock. Keep the first failure. If time slips, drop runs
from the bottom and reserve the final 20 minutes for backup.

| Elapsed | Run in priority order | What to save |
| --- | --- | --- |
| 00:00–01:00 | **Self-test** (3, 4, 8). Start with SPI only. In 4 use `h = link(48, 500000)` or `h = link(40, 500000)` on fallback. Run `import selftest` and `print(selftest.run(h))`. Stop on a bad link. | Lock photo, `id.log` with three `4D494D43` reads and zero wire errors, `experiment.log` with eight correct bytes and `True`. Record the clock. |
| 01:00–02:00 | **Full-speed USB keyboard** (16, 48 MHz). Wire directly for D+ on pad 3. Leave VBUS disconnected and plug in only after the waiting line. | `fs-pico.log` for configuration 1 and reports, `fs-host.log` for 12M, `keys.log` for A/C/E presses and releases. |
| 02:00–03:30 | **Ethernet store-path ping** (18, 40 MHz). Use the isolated adapter. Keep the cable unplugged while wiring TX (17) and checking RX (18). Run `eth_ping.run(h, store=True)`. | `rx.jpg`, bias voltage, `ping-pico.log`, `ping.pcap` with ARP and ICMP, `ping-five.log` and `ping-long.log`. Score 5/5 then ≥299/300. Save exact loss. |
| 03:30–04:40 | **I²C at 400 kbit/s** (13, 40 MHz). Write and read a spare 24LC02B. Probe at the part. | `eeprom.log` and `eeprom.sr` for AD BE, `eeprom-scl.png` and `eeprom-sda.png` for low/high, setup and rise times. Score data and timing separately. |
| 04:40–05:10 | **Debugger** (5a). Remove EEPROM and pull-ups. Load ordinary 10 MHz (24 MHz spare), break at PC 4 and step once. | `debug/step.log` and `debug/step.png` showing `4 push block 3 5 0` then `5 1 5`. Save a snapshot on failure. |
| 05:10–05:40 | **VGA last** (4a). Load only the passing VGA image. Film bars changing to the title and hold for 10 seconds. | `vga/display.log` for both readbacks, `vga/change.mp4` and `vga/lock.jpg` for the picture and monitor mode. |
| 05:40–06:00 | **Before return**. Check the [full checklist](#one-page-checklist), mark unrun items OPEN and power down. | Finish `runs.txt`, open the captures to verify them and copy `$E` to a second disk. |

## Full run list

Use the numbered procedures as references for the order above. Read the
[shot list](#three-minute-shot-list) before power-up.

**Pack before Monday**

- Board supply, USB-Blaster cable, computer with Quartus and Cyclone V support.
- Pico W with MicroPython, second USB data cable, meter, short jumpers,
  breadboard and two 2.2 kΩ pull-ups.
- VGA monitor and 15-pin VGA cable for 4a. Bring a camera and tripod,
  and set up screen recording for the terminal and Quartus.
- Scope, logic analyser, spare 24LC02B, DS18B20, 4.7 kΩ and 100 nF.
  For USB bring a breakout plug, powered hub, two 33 Ω and one 1.5 kΩ.
  For Ethernet bring an RJ45 breakout, short cable, 10 Mbit/s adapter,
  two 47 Ω, 100 Ω, 330 Ω, 1 kΩ, 2.2 kΩ and 100 nF.
- Have `mpremote`, `lsusb`, PyUSB, libusb, `evtest`, `ip`, `ethtool`,
  `nc`, `tcpdump` and `ping` available. Keep the computer's clock set
  correctly for comparing logs.

This rehearses [first-day.md](first-day.md) on the FPGA. Use a **separate
Pico W** with [pico_fpga](../sw/board/pico_fpga.py). The Tiny Tapeout
controller, its `tt_demo.connect()`, silicon limits and pin delays remain
untested. The DE10 programming cable alone cannot issue SPI commands.

**Keep the first failure.** Use a clean checkout of the revision under test.
Run shell blocks from its root in Bash on Linux. Use the same absolute
evidence directory in every terminal. Create it once and keep the same
build copies throughout the session. In new shells repeat the export line.

```sh
set -o pipefail
export E="$PWD/../bench-dec21"
mkdir "$E"
git rev-parse HEAD | tee "$E/commit.txt"
git status --short | tee "$E/changes.txt"
```

Expect an empty `changes.txt`. Resolve any mismatch before mixing builds
and scripts. The commands below create logs and build outputs under `$E`.
Save captures, photos and terminal transcripts there too. In a new
`runs.txt`, record each run's date, commit, image, measured or requested
clocks, wiring, peer, tool versions, result and first discrepancy.
Keep raw output including every `sha256` line,
as in the [witness records](../flow/fpga/de10_standard/witness/README.md).
Use a new suffix such as `-retry1` for repeats. Mark missing equipment,
unrun checks and missing measurements **OPEN**. Keep examples out of the records.

## Board and programming USB cable only

### 1. Whole chip through the pins · 65 min unattended · Claim

No wiring. With [the simulation tools](check-it-yourself.md) active, run

```sh
python3 check.py chip 2>&1 | tee "$E/chip.log"
```

The simulator writes an XML results report and an FST waveform in the
[test directory](../test). Copy the fresh report to `$E/chip.xml` and
keep the waveform as `$E/chip.fst` if produced. Check the timestamps
against this run so an old file cannot stand in for a missing result.

**Pass** requires a fresh RTL run through the SPI pins with 58 passes,
zero failures and zero skips (27 core, 15 store, 4 filter, 12 experiment),
and `chip pass` in the summary. **LEFT OUT** means install the missing
tools and rerun. On failure keep the first test name and traceback in
`chip.log` and inspect the corresponding waveform before blaming wires.
This checks [RTL](verification.md), independently of any FPGA load.

**Optional wrapper simulation** (another 40 min unattended, no wires).
Run `python3 check.py fpga 2>&1 | tee "$E/wrapper.log"`. Require six
original header tests plus three at 48 MHz, no skips or failures.
On failure, save the first mismatch against the [wrapper tests](../flow/fpga/de10_standard/sim)
and flag the [FPGA simulation claim](check-it-yourself.md). This uses
a stand-in PLL. Its ping test exercises the earlier FIFO path.

### 2. Quartus images and timing · 20 min for 48 MHz, allow 60 more for the others

No wiring. Use Quartus Prime Lite with Cyclone V support. Build the
[48 MHz revision](../flow/fpga/de10_standard/README.md#48-mhz-bench-revision)
first. Quartus generates the programming image, fit report and timing
report in each build's output directory. The commands copy them to
separate frequency folders so equally named images stay apart.
Run once per frequency, even if another build failed. **Start 2a in a
second terminal while these compile**, or queue it just after 48 MHz.

```sh
quartus_sh --version | tee "$E/quartus.txt"
build_clock() (
    set -o pipefail
    mhz=$1
    dest="$E/$mhz"
    mkdir "$dest" || exit 1
    git archive HEAD src flow/fpga/de10_standard | tar -x -C "$dest" || exit 1
    cd "$dest/flow/fpga/de10_standard" || exit 1
    if [ "$mhz" = 48 ]; then
        rev=de10_mimic_48
        quartus_sh --flow compile de10_mimic -c de10_mimic_48 2>&1 | tee "$dest/build.log" || exit 1
    else
        rev=de10_mimic
        sed -i "s/24\.000000 MHz/$mhz.000000 MHz/" de10_mimic.v
        quartus_sh --flow compile de10_mimic -c de10_mimic 2>&1 | tee "$dest/build.log" || exit 1
    fi
    cp "output_files/$rev.sta.rpt" "output_files/$rev.fit.rpt" "output_files/$rev.sof" "$dest/"
)
build_clock 48
build_clock 40
build_clock 10
build_clock 24
build_clock 20
```

**Pass each image separately.** In its `*.sta.rpt` check CLOCK_50 at
20 ns and the derived PLL clock. Record actual MHz, period, worst setup
and hold slack in ns across corners, limiting paths, Fmax and **MEETS /
MISSES / UNKNOWN** in `timing.txt`. Require a successful fit, the requested
clock, constrained internal paths and **positive setup and hold slack**.
Keep the build log, SOF, fit and timing reports in each numbered folder.

| MHz | Expected period | SOF under `$E` | Use |
| ---: | ---: | --- | --- |
| 48 | 20.833 ns | `48/de10_mimic_48.sof` | Experiments, stretch, 1-Wire, keyboard |
| 24 | 41.667 ns | `24/de10_mimic.sof` | Pico peers and low-speed USB |
| 10 | 100 ns | `10/de10_mimic.sof` | First-day start |
| 20 | 50 ns | `20/de10_mimic.sof` | UDP send |
| 40 | 25 ns | `40/de10_mimic.sof` | I²C controller and ping |

**If short or unknown**, save the failing corner or compile error, check
revision, PLL and [constraints](../flow/fpga/de10_standard/de10_mimic.sdc).
Skip that image and all runs needing it. If 10 fails, use 24 for the
10 MHz steps in 4–7, including 5a. Use `link(24)` and `clk_hz=24000000`
in the recording call. Log the change. VGA always needs its own 48 MHz fit.
Never substitute for USB or Ethernet. **Quartus timing at 48 MHz is unknown.**
The old 40 MHz fit reported 45.7 MHz. The 48 MHz [layout margin](../STATUS.md) is for the ASIC.
Neither that margin nor a successful SOF answers this question. GPIO
false paths leave external timing open even if the FPGA passes.

### 2a. Build the VGA image · 20 min unattended · New

Use a separate output folder for the VGA revision at the bench commit.

```sh
(
  set -eo pipefail
  vga=$(git rev-parse HEAD)
  mkdir "$E/vga"
  git rev-parse --verify "$vga^{commit}" > "$E/vga/commit.txt"
  git archive "$vga" src flow/fpga/de10_standard | tar -x -C "$E/vga"
  cd "$E/vga/flow/fpga/de10_standard"
  quartus_sh --flow compile de10_mimic -c de10_mimic_vga 2>&1 | tee "$E/vga/build.log"
  cp output_files/de10_mimic_vga.{fit.rpt,sta.rpt,sof} "$E/vga/"
)
```

**Pass before loading** only if the fitter matches all 29 VGA locations
in the extracted revision's QSF and the timing report shows CLOCK_50,
the 48 MHz PLL (20.833 ns) and the inverted forwarded clock `VGA_DAC`.
Require positive worst setup and hold slack including the DAC paths.
Record both slacks, corner and verdict in `vga/timing.txt`. Keep the log,
reports and image even on a miss. For a missing clock, unmatched constraint
or timing failure, check the VGA revision and DAC constraints, then rebuild.
Leave 4a OPEN until it passes. The ordinary 48 MHz image cannot drive VGA.

Stage the debugger separately, even if VGA failed. This module uses the
same host library as run 4 and needs no special FPGA build.

```sh
(
  set -eo pipefail
  dbg=$(git rev-parse HEAD)
  mkdir "$E/debug"
  git rev-parse --verify "$dbg^{commit}" > "$E/debug/commit.txt"
  git archive "$dbg" sw/mimic/debugger.py | tar -x -C "$E/debug"
)
```

### 3. Load, lock and reset · 10 min · Board check

Power the DE10 from its supply, header empty, SW9 down. Connect USB-Blaster
to the programming port. Run `jtagconfig | tee "$E/jtag.txt"` then
`quartus_pgmw` (or **Tools → Programmer** in Quartus). Auto Detect,
select the FPGA **5CSXFC6D6** in the chain, Change File to the passing
standard 48 MHz SOF from 2 (otherwise a passing lower speed), tick
Program/Configure and Start.
Press and release KEY0.

**Pass** at 100% programming with LEDR0 lit, LEDR1 blinking (about 1.43 Hz
at 48), LEDR2 off during reset and on after release. Save `lock-48.jpg`
(use the actual MHz) and the result in `runs.txt`. If absent, check supply,
cable, chain, file and PLL lock before attaching any host. Repeat this load
with the indicated image after **every** power-up or clock change.

## Common parts

### 4. Pico W, identity and link · 25 min · Claim

Use a second data cable, short jumper wires and a meter. Verify pin 1,
grounds and supplies against the board manual, then meter-check the
[header map](../flow/fpga/de10_standard/README.md#the-header).
**Power down both boards before rewiring.** Pin 29 supplies 3.3 V for
parts. Avoid pin 11 (5 V). Use 3.3 V logic only, no supply tie between
boards. Keep CS and SCK apart from each other and the data wires.

| Signal | Pico W GP (physical pin) | DE10 GPIO[index] (header pin) |
| --- | --- | --- |
| CS active low | GP17 (22) | GPIO[0] (1) |
| SCK | GP18 (24) | GPIO[1] (2) |
| MOSI | GP19 (25) | GPIO[2] (3) |
| MISO | GP16 (21) | GPIO[3] (4) |
| GND | GND (23, 28) | GND (12, 30) |

Keep these five signals for every remaining run. **Remove the previous
experiment** before adding another. Pads 0–7 map to GPIO[10–17], header
13–20 in order. Leave SW9 down unless instructed. Start with SPI only,
the 10 MHz SOF and a dedicated Pico W with [MicroPython](https://micropython.org/download/RPI_PICO_W/).
Install `mpremote` on the computer. Copy the files together from this
checkout, especially the Ethernet driver, `programs.py` and `eth_ping.py`.
Skip mkdir if the directory exists.

```sh
(
  cd sw || exit 1
  mpremote mkdir :mimic
  mpremote cp mimic/{__init__,isa,regs,program,host,spi}.py :mimic/
  mpremote cp -r mimic/drivers :mimic/
  mpremote cp board/*.py :
)
script -q -c 'mpremote repl' "$E/id.log"
```

**For each run**, repeat the last shell command with the given log name.
Exit with Ctrl-]. After loading the SOF, tap KEY0, soft-reset the Pico
with Ctrl-D and paste this helper again (Ctrl-E, paste, Ctrl-D). Python
blocks and inline Python below run at that prompt. `link` checks the ID
every time. **Only the SOF sets the clock.** Stop if the ID assertion
fails. If a file is missing or its digest differs, recopy and restart.

```python
import pico_fpga
from mimic import regs as R

def link(mhz, sck=1000000):
    h = pico_fpga.connect(clk_hz=mhz*1000000, spi_hz=sck)
    for i in range(3):
        value = h.bus.read(R.ID)
        print("%08X" % value)
        assert value == R.ID_VALUE
    return h
```

```python
import wire_test
h = link(10, 500000)
print(wire_test.count(h))
```

**Pass** in `id.log` with three `4D494D43` reads of 0x0E and zero
wrong in all four counts (100/100/100/600 trials), empty examples.
Save `spi.jpg` showing both grounds. LEDR4 may flicker. If wrong, stop,
check lock/reset and mode 0 wiring, retry `h = link(10, 100000)` and
`print(wire_test.count(h))`. Separate wires before retrying at 500 kHz.
A good ID alone misses bad writes. Never exceed clock/8 for reads.

### 4a. VGA picture from the store · 15 min · New

Power down, keep only run 4's
SPI wires and two grounds, remove all pull-ups and leave pads 0–7 free.
Connect the monitor to the DE10's VGA socket and select VGA. Power up
and use run 3 to load **only** the passing `$E/vga/de10_mimic_vga.sof`
from 2a. No signal yet is normal. Close the REPL, then run

```sh
mpremote cp "$E/vga/flow/fpga/de10_standard/vga/"{vga_programs,vga}.py :
script -q -c 'mpremote repl' "$E/vga/display.log"
```

Reset and paste run 4's helper. Start filming before the last line.

```python
import vga, witness
witness.files(("vga_programs.py", "vga.py"), print)
h = link(48, 1000000)
vga.run(h)
```

**Pass** with LEDR3 lit, a stable 640 × 480 raster at about 59.95 Hz
(the monitor may round to 60 Hz) and eight
equal bars from left to right (white, yellow, cyan, green, magenta, red,
blue, black). After five seconds expect a bottom-up change to white
**VGA** on black, cyan frame and yellow, red and magenta stripes. A mixed
frame during the write is fine. Require both 960-word readbacks to finish
without error and the final picture to hold for 10 seconds with the prompt
idle. The store supplies 80 × 48 four-bit cells. Save `vga/change.mp4`
in one take and `vga/lock.jpg` with the monitor's input information.

For slow lock check input and cable, then try `vga.run(h, 20)`. For a
readback error keep the first bad address, check both grounds and SCK
spacing and repeat 4. KEY0 stops scanout. Power off and unplug VGA. If continuing to 5, reload the ordinary
10 MHz image (24 MHz fallback per 2).

### 5. One instruction · 5 min · Claim

10 MHz, SPI only, all pads free. Save `sm0.log`.

```python
from mimic.host import SMConfig
from mimic.program import Program
h = link(10, 500000)
h.clear()
p = Program("first", [0xE035], wrap_target=0, wrap=0)
h.load_program(p, 0)
print(h.read_program(0, 1) == p.instructions)
h.sm_init(0, SMConfig.for_program(p))
h.set_enabled(1)
print(h.bus.read(R.sm_reg(0, R.SM_DBG_X)))
h.set_enabled(1, False)
```

**Pass** with `True` then `21`. Wrong word → repeat 4. If only X is
wrong, with SM0 stopped run `h.bus.write(0x24, 0xE035)` then
`print(h.bus.read(R.sm_reg(0, R.SM_DBG_X)))`. A 21 now points to
start or instruction fetch. Check the actual output in 12.

### 5a. Program debugger over SPI · 10 min · New

Keep run 5's ordinary image and SPI wiring. Leave pads 0 and 1 (13, 14)
unconnected. This replaces machine 2's program and drives both pads.
Close the REPL and copy the module staged in 2a.

```sh
mpremote cp "$E/debug/sw/mimic/debugger.py" :mimic/
script -q -c 'mpremote repl' "$E/debug/step.log"
```

Reset and paste the helper from 4. Use one host and a fixed program page.
Pause for the camera between the two blocks.

```python
import witness
from mimic.debugger import Debugger
from mimic.host import SMConfig
witness.files(("mimic/debugger.py",), print)
h = link(10, 500000)
h.clear()
d = Debugger(h, 2)
d.halt()
h.load_program([0xe083, 0x80a0, 0x6002, 0xa0c7, 0x8020, 0x209f], 2)
h.sm_init(2, SMConfig().set_set_pins(0, 2).set_out_pins(0, 2))
h.put(2, 23)
s = d.run_until(4)
print(s["pc"], s["asm"], s["padout"] & 3, s["isr"], s["rx"])
```

```python
s = d.step()
print(s["pc"], s["rx"], h.get(2))
d.resume()
```

**Pass** with `4 push block 3 5 0` then `5 1 5`. The low two bits of
23 drive both outputs high. At the breakpoint the remaining bits hold
5 in the input shift register and RX is empty. One step executes
the restored word once, queues 5 and advances to PC 5. The read consumes
that word. Save both lines together in `debug/step.png` and keep the log.
This checks instruction state. Stepping stretches time and bypasses the
divider, so use free-running code for protocol timing.

On a mismatch or timeout, save `print(d.snapshot())` before resetting.
A timed-out step can still be forced while halted. If `forced` is true,
do not step again. Tap KEY0, repeat the link check and reload the program
from the start. Reset before 6 to release both pads.

### 6. Shared store · 10 min · Claim

10 MHz, SPI only. This overwrites all 1,024 words. Save `store.log`.

```python
import store_demo
h = link(10, 500000)
print(store_demo.run(h))
```

**Pass** with four `correct` lines and `True` for memory twice with
opposite bits, 60 streamed words, 48 lookups and page change preserving
X. On failure run `store_demo.run(h, parts=("memory",))`. If clean,
substitute `"streams"`, `"look-up"` or `"pages"` to isolate the first
fault. If memory fails recheck 4 before attempting store ping.

### 7. Internal UART and recording · 10 min · Claim

10 MHz, SPI only, pad 4 unwired. Save `loop.log`.

```python
import selftest, la_demo
h = link(10, 500000)
print(selftest.run(h))
print(la_demo.run(h, clk_hz=10000000))
```

**Pass** with both programs read back, `8 bytes, all correct`, then a
recording decoded as `b'Hi Mimic'`, both returning `True`. For a readback
error go to 4. If only loopback fails, inspect the receiver and stop-bit
timing. If recording never starts, check pad 4 selection and loopback.

### 8. 48 MHz loopback and five internal checks · 10 min · Claim / New

Load 48 MHz, SPI only. Leave GPIO[29] (34, marker) and GPIO[28] (33,
watchdog) free. Save `experiment.log`. Repeat the [datasheet](info.md)
loopback at its stated clock with `import selftest`, `h = link(48)`,
`print(selftest.run(h))`. Require the same eight correct bytes as in 7.
If it fails, flag the 48 MHz example and compare 7 before continuing.
Run `import experiment_demo` then `experiment_demo.run(h)`. The three example
transcripts on this sheet are [model expectations](../sw/tests/test_bench_session.py)
with digest lines omitted.

```text
history: trigger index 982, 4 marker samples before, 41 samples after: correct
watchdog: 37 stalled ticks, flag 1: correct
peek: 89abcdef 89abcdef 89abcdef, levels 1 1 0: correct
wide TX: 89abcdef 01234567 80000001: correct
CRC-24: fedcba -> 7979bd, abcdef -> 1f23b8: correct
True
```

**Pass** with all five matches and `True`. If wrong, check the digests,
repeat 4 at `link(48)` and check 6 for history or wide TX failures.
With an analyser, trigger on the marker rising at ≥24 MS/s. Save
`pulses.sr` showing about 0.42 µs high then 3.96 µs on the watchdog
(SET plus 37 stalled ticks). A wrong scale suggests the wrong SOF.

### 9. External UART · 15 min · Claim

24 MHz. Add pad 0 (13, TX) → GP5 (7, RX) and pad 1 (14, RX) ← GP4
(6, TX). Save `uart.log`.

```python
import peer_demo
h = link(24)
print(peer_demo.run(h, parts=("uart",)))
```

**Pass** with the Pico receiving 12 bytes and Mimic receiving 16 at both
9,600 and 115,200 baud, four correct lines and `True`. Check the missing
direction, then `peer_demo.run(h, parts=("uart",), bauds=(9600,))`.
If only the faster rate fails, shorten the wires and move the ground closer.

### 10. Mimic as a sensor for a real I²C controller · 15 min · Claim

24 MHz. Remove UART. Wire pad 4 (17, SDA) to GP6 (9), pad 5 (18, SCL)
to GP7 (10). Pull **each** to pin 29 through a measured 2.2 kΩ
(never 220 Ω). The Pico's hardware I²C1 makes the clock. Mimic plays
the target at seven-bit address 0x42. Save `target.log`.

```python
import peer_demo
h = link(24)
print(peer_demo.run(h, parts=("i2c",)))
```

**Pass** with only 0x42 in the initial scan, then at 100 and 400 kHz
correct four-byte writes and reads, register 0x10 returning C0 01 after
repeated START, empty read FF, NACK at 0x43 and final `True`. If available
save `target.sr` triggered on START. Both lines must idle high. On failure
check pull-ups and pad order, retry `peer_demo.run(h, parts=("i2c",), freqs=(100000,))`
and check the ninth clock for ACK. Run 13 reverses the roles.

### 11. Clock stretching · 10 min · New

Keep 10's wires. Load 48 MHz. Save `stretch.log`.

```python
import parts_demo
h = link(48)
print(parts_demo.run(h, parts=("stretch",)))
```

**Pass** with `read 53, TX stall 1, STOP 1: correct` and `True` at
100 kHz. If probing, save `stretch.sr` with SCL held low about 21 µs
after address ACK, then 0x53, NACK, STOP. For a timeout check SCL returns
high, rerun 10 and check that the 48 MHz image and driver match.

## Special parts and instruments

Ground probes at the header. For eight channels use CH0–3 on CS, SCK,
MOSI, MISO (mode 0, MSB first) and CH4–5 on each named signal pair.
Use ≥24 MS/s for SPI and I²C decoding. Use a scope for voltage thresholds
and delays. Record sample rate, scale and probe points with each capture.

### 12. Pad 0, clock and output delays · 30 min · Claim for function

SPI only, 10 MHz, scope on pad 0 (13). Trigger on CS falling during
`link`. Save `id.sr` with MOSI command 0E and MISO bytes 43 4D 49 4D
after the status byte. On a changing bit measure SCK falling to MISO
settled in `miso.png`. Expect about three project clocks (300 ns) plus
sampling and path delay. Require stable data before the next SCK rise.

```python
import programs
from mimic.host import SMConfig
h = link(10, 500000)
h.clear()
h.load_program(programs.square, 0)
c = SMConfig.for_program(programs.square).set_set_pins(0, 1)
c.set_clkdiv(10)
h.sm_init(0, c)
h.set_enabled(1)
print(h.bus.read(R.DBG_PADOE) & 1)
```

**Pass** with enable 1 and 1 µs high, 1 µs low (500 kHz) in
`square-10.png`. Stop with `h.set_enabled(1, False)` then `h.clear()`.
For each other passing image repeat with the corresponding `link`
and save `square-24.png`, `square-20.png`, `square-40.png` or
`square-48.png`. Expect 1.2, 1, 2 or 2.4 MHz respectively. Multiply by
20 for the inferred project clock. If flat with enable 1, check header
orientation and probe. If scaled, reload the SOF. If MISO is late, slow
SCK and repeat 4.

**Clock-to-pad measurement.** The [stock wrapper](../flow/fpga/de10_standard/de10_mimic.v)
doesn't export the PLL clock. LEDR1 is divided. If pin 40 is verified
free, make a **separate probe image** in a fresh copy, leaving all
session images intact. Only this copy drives GPIO[35] (40) as a reference.

```sh
(
  set -o pipefail
  mkdir "$E/probe" || exit 1
  git archive HEAD src flow/fpga/de10_standard | tar -x -C "$E/probe" || exit 1
  cd "$E/probe/flow/fpga/de10_standard" || exit 1
  sed -i -e 's/24\.000000 MHz/10.000000 MHz/' \
    -e "s/assign GPIO\[35:32\].*/assign GPIO[35:32] = {clk, 3'bzzz};/" de10_mimic.v
  grep -F "assign GPIO[35:32] = {clk, 3'bzzz};" de10_mimic.v || exit 1
  quartus_sh --flow compile de10_mimic -c de10_mimic 2>&1 | tee "$E/probe.log"
)
```

Apply 2's timing check to the probe build, then repeat 3 with the SOF
that Quartus generated for this copy. Repeat the square block. Probe 40 and
13 together. Save `clk-pad.png` with the 100 ns reference period and
signed offset from the corresponding rising clock to pad 0. Require
repeatable transitions ten cycles apart. This includes both output routes.
There is no published pin-delay limit. If the reference is missing,
check the copy and pin assignment or mark delay OPEN. Restore a stock image.

### 13. Mimic as I²C controller at 400 kbit/s · 40 min · New

Use the **40 MHz** image, a spare 3.3 V **24LC02B** EEPROM and a scope.
This writes test bytes at 0x10–0x12. Use only expendable memory. With
power off remove GP6/7 and all USB experiment wiring. Wire EEPROM SDA
(pin 5) to pad 2 (15), SCL (6) to pad 3 (16), VCC (8) to 3.3 V,
VSS (4), WP (7) and pins 1–3 to ground. Bypass VCC to VSS with 100 nF.
Add 2.2 kΩ to 3.3 V on each line. Use short leads. Verify both idle
high **before** initialising. No other controller or active pull-down
may share this bus. [Controller setup briefly drives high](../flow/reports/open-drain-2026-12-15.md).

The controller programs are absent from `board/programs.py`. With
`PIO_EXAMPLES` set by [setup](check-it-yourself.md) to the absolute
pico-examples `pio` directory, close the REPL and assemble on the computer.

```sh
(cd sw && python3 -m mimic.asm -f py "$PIO_EXAMPLES/i2c/i2c.pio") > "$E/i2c_bus.py" &&
  mpremote cp "$E/i2c_bus.py" :
```

Reopen the REPL as in 4. Trigger on SDA falling while SCL is high.

```python
import i2c_bus, time, witness
from mimic.drivers.i2c import I2CMaster
witness.files(("i2c_bus.py", "mimic/drivers/i2c.py"), print)
h = link(40)
h.clear()
m = I2CMaster(h, 0, i2c_bus.i2c, i2c_bus.set_scl_sda, 2, clkdiv=3.125)
print(m.write_blocking(0x50, [0x10, 0xde, 0xad, 0xbe]))
time.sleep_ms(10)
print(m.write_read_blocking(0x50, [0x11], 2))
```

- **Data** in `eeprom.log` and `eeprom.sr` must show success (0),
  then `[173, 190]`. Decode 50 W, 11, repeated START, 50 R, AD, BE.
  Require ACKs through AD, final NACK then STOP.
- **Timing** in `eeprom-scl.png` and `eeprom-sda.png` must show nominal
  2.5 µs bit periods within bytes (40 MHz / 32 / 3.125). Record slow
  host gaps separately. Measure the shortest SCL low/high, including byte
  boundaries, and SDA setup at the part. Require ≥1.30/0.60 µs and
  ≥100 ns respectively, with 30–70% rise ≤300 ns on both lines.
  Record both verdicts. A correct read can hide a short low
  ([model minimum 1.15 µs](../flow/reports/open-drain-2026-12-15.md#i²c-threshold-sweep)).
  This sample cannot establish compliance.

If stuck, Ctrl-C, power down and check WP, supply, pulls and address.
Retry on an idle bus with `clkdiv=887/256` (about 361 kbit/s) in the
same block. Save `eeprom-slow.log` and `eeprom-slow.png`. A slower pass
leaves the 400 kbit/s failure on record.

### 14. Two 1-Wire devices on one bus · 20 min · New

48 MHz. Remove EEPROM. Join GP4 (6), pad 0 (13) and DS18B20 DQ,
4.7 kΩ to pin 29. Power VDD from 3.3 V and connect GND to ground.
Restore 10's I²C wires and resistors. Save `parts.log`. Run
`import parts_demo`, `h = link(48)` then `parts_demo.run(h)`.

```text
1-Wire (Mimic + DS18B20): 01ab5634120000d3 28efbeadde000027, commands f0 f0: correct
Pico I2C stretch 0x42: read 53, TX stall 1, STOP 1: correct
True
```

**Pass** with both lines correct and `True`. The Pico must find exactly
Mimic's 01 ROM above and one 28 ROM with the sensor's own serial and valid
CRC. Save `search.sr` triggered on DQ falling at ≥10 MS/s showing two
resets, presence and F0 searches. If only one responds, check sensor
orientation, power and pull-up, then isolate with
`parts_demo.run(h, parts=("search",))`. For the second line repeat 11.

### 15. Low-speed USB panel · 25 min · Claim

24 MHz. Remove both buses. Use a short pair and powered hub. Connect
USB ground to board ground, **leave VBUS disconnected**. Through 33 Ω
each near the FPGA, connect **D+ to pad 2 (15), D− to pad 3 (16)**.
Connect 1.5 kΩ from cable-side **D− to pad 6 (19)**. SW9 up, SW0–4
down. Plug into the hub **before** this run. The script switches the
pull-up. Save `ls-pico.log`.

```python
import usb_demo
h = link(24)
usb_demo.run(h, attach=6)
```

After `waiting for the computer`, expect reset, SET_ADDRESS and requests
at the new address. On Linux with PyUSB, libusb and device access, run

```sh
(lsusb -d 1209:0001; lsusb -t) | tee "$E/ls-host.log"
python3 -u sw/pc/usb_panel.py follow | tee -a "$E/ls-host.log"
```

**Pass** with stable 1.5M enumeration and SW0 + SW2 giving
`switches 00101 -> lights 00101`, LEDR5 and LEDR7 lit, then all zero
when lowered. Save `panel.jpg`. Stop the host and Pico with Ctrl-C.
If no reset with the plug still in, run `usb_demo.pull_up(h, 6, True)`
then `print((h.bus.read(R.PINS) >> 3) & 1)`. Expect 1. Trace the pull-up
if low. For repeated resets save the first failing request and verify
24 MHz. Unplug before changing any wire.

### 16. Full-speed USB keyboard · 30 min · New

48 MHz. **Swap the data wires and remove the pad 6 resistor.**
D+ goes to pad 3 (GPIO[13], 16), D− to pad 2 (GPIO[12], 15), 33 Ω
each near the FPGA. Pull cable-side **D+ to pin 29** through 1.5 kΩ.
Keep common ground, VBUS disconnected, SW9 up and SW0–4 down.
Start **unplugged**. Save `fs-pico.log`. Run `import keyboard_demo`,
`h = link(48)` then `keyboard_demo.run(h)`. Plug into the powered hub
**only after the waiting line**.

```text
waiting for the computer
bus reset
request 80 06 00 01 00 00 08 00 address 0
request 00 05 25 00 00 00 00 00 address 0
request 80 06 00 01 00 00 12 00 address 37
request 80 06 00 02 00 00 22 00 address 37
request 00 09 01 00 00 00 00 00 address 37
configuration 1 address 37
switches 00 report 00 00 00 00 00 00 00 00
request 81 06 00 22 00 00 1b 00 address 37
switches 15 report 00 00 04 06 08 00 00 00
switches 00 report 00 00 00 00 00 00 00 00
```

```sh
(lsusb -d 1209:0001; lsusb -t) | tee "$E/fs-host.log"
sudo stdbuf -oL evtest | tee "$E/keys.log"
```

Choose **Keys** only. With a blank editor focused, raise SW0, SW2 and
SW4, hold briefly, then lower all. **Pass** requires stable **12M**
enumeration, configuration 1, the 15 and 00 reports above and host
press **and release** events for A, C, E. Address, request order and
intermediate switch masks can vary. The Pico prints sampled switches
even if the host never gets the report. Interrupt IN 1 has no lost-ACK
retry. Stop evtest, unplug **before Ctrl-C on the Pico**, lower SW9.

If the host only sees low speed or nothing, check D+ idle high and the
swap. For resets or missing keys save `fs-usb.sr` if possible. Trigger on
both lines low and inspect SETUP, descriptors and IN 1 with short,
low-capacitance probes at ≥100 MS/s. At 24 MS/s judge activity only.
Retry with a shorter pair after verifying the timing report.

## Special Ethernet parts

A short cable (1–2 m), RJ45 breakout and **dedicated isolated 10BASE-T
adapter** only. No transformer on the FPGA side. Keep off live networks,
switches and PoE. Remove all USB experiment wiring, including the pad 6
pull-up. Keep SPI. Use `ip -br link` and replace `eth0` below with the
unused adapter in each shell. Never change the management interface.

### 17. Transmit UDP · 20 min · Claim

20 MHz. Pad 4 (17) through 47 Ω to RJ45 contact 1, pad 5 (18)
through 47 Ω to contact 2. Leave the receive pair open. Connect the cable.
In the computer terminal run

```sh
IF=eth0
sudo ip link set "$IF" up
nc -ul 4660 | tee "$E/udp-host.log"
```

On the Pico save `udp-pico.log`.

```python
import eth_demo
h = link(20)
eth_demo.run(h)
```

While sending, run `ethtool "$IF" | tee "$E/link.log"` in another shell
with IF set. **Pass** with a 10 Mbit/s half-duplex link and five consecutive
`Hello from Mimic, packet N` lines about a second apart matching Pico
`sent packet N`. If no link, check the pair, 20 MHz and link pulses
about 13 ms apart. With link but no text check `ip -s link show "$IF"`
and the UDP listener/firewall. Ctrl-C both programs before adding RX.

### 18. Store-path ping · 35 min · New path, claimed function

40 MHz. Keep TX. Disconnect the cable while adding the
[receive network](../flow/fpga/de10_standard/README.md#step-5-answering-a-ping).
From RJ45 contact 6 run 2.2 kΩ to pin 29 and both 1 kΩ and 100 nF
in parallel to ground. Put 100 Ω between contacts 6 and 3, then 330 Ω
from contact 3 to pad 6 (GPIO[16], 19). Meter the resistors first.
Save `rx.jpg` and the idle voltage in `runs.txt`. Log to `ping-pico.log`.
Require about 1.0 V at the bias node before connecting the cable. At 2.73 V stop
and check for 220 Ω in place of 2.2 kΩ.

```python
import eth_ping, witness
h = link(40)
witness.files(("eth_ping.py", "programs.py", "mimic/drivers/ethernet.py"), print)
print((h.bus.read(R.PINS) >> 6) & 1)
```

Require idle 0. Connect the cable. At the prompt run
`eth_ping.run(h, store=True)` and keep logging. This explicitly selects
[ConcurrentEthernet](../sw/mimic/drivers/ethernet.py). On Linux run

```sh
IF=eth0
sudo ip link set "$IF" up
sudo ip addr add 169.254.77.1/16 dev "$IF"
sudo ip neigh flush to 169.254.77.77 dev "$IF"
sudo tcpdump -ni "$IF" -s0 -w - 'arp or icmp' > "$E/ping.pcap"
```

In a second shell after capture starts, run

```sh
IF=eth0
ping -I "$IF" -c 5 -s 56 169.254.77.77 | tee "$E/ping-five.log"
ping -I "$IF" -c 300 -s 56 169.254.77.77 | tee "$E/ping-long.log"
```

**Pass for this session** requires `answered ARP`, `answered ping` and
matching host replies by sequence number, 5/5 then ≥299/300. Record exact
loss, including request 2. If short on time score the five separately and
leave the long run OPEN. Stop capture and Pico with Ctrl-C. Keep the
address until diagnostics finish.

**If it fails**, keep both logs and the capture. No ARP → check 17,
bias and RX bursts. With traffic still running after stopping the Pico
script, try `eth = eth_ping.run(h, count=0, store=True)` then
`print(eth.poll())`. None means no completed frame yet. False in the
returned pair suggests damage. Call `eth.listen()` after each frame.
If needed, tap KEY0, reconnect with `h = link(40)` and compare the
same five using `eth_ping.run(h, store=False)`. Save `fifo-control.log`
and `fifo-host.log` separately. Never credit that control to the store.
When finished, remove only the address just added with
`sudo ip addr del 169.254.77.1/16 dev "$IF"`.

The [December 13 result](../flow/fpga/de10_standard/witness/2026-12-13-ethernet-ping.txt)
of 299/300 used FIFOs. Today's receiver can take **one** new frame
(1,518 bytes including FCS) during a reply. The host reads and rearms
before computing the outgoing FCS. Further arrivals can be lost until
rearm. The reply limit is 100 bytes before FCS (ordinary echo 98).
One-second pings cannot demonstrate overlap. For the [timed model
comparison](../flow/reports/ping-second-reply-2026-12-17.md) run
`(cd sw && python3 -m pytest -q tests/test_ping_store.py) | tee "$E/overlap.log"`
off-board. Require all cases to pass. If one fails, retain the failing
schedule separately from the cable result.

## Which failures change the pages?

**Claim** means a reproducible failure with the right files, clock, wiring
and a known-good peer needs a correction or qualification for this revision.
**New** means report the bench limit and leave hardware support unconfirmed.
A missing tool or a wiring error leaves a check open. Keep dated records intact.

| Run | What to revisit after a confirmed failure |
| --- | --- |
| 1 | [Verification](verification.md) and [status](../STATUS.md) give 58 RTL pin passes. Identify the failing group. Gate and routed results are separate. |
| 2–3 | Record a 48 MHz miss or failed load in the [FPGA guide](../flow/fpga/de10_standard/README.md#48-mhz-bench-revision). No existing 48 MHz FPGA timing pass to retract. |
| 2a, 4a, 5a | **New.** Report fit, monitor lock or debugger failure against the recorded commit. Qualify the instructions if reproducible. A hardware miss alone leaves the simulation results intact. |
| 4–7, 8 loopback, 12 | Recheck the [first-day](first-day.md) ID, execution, store, loopback or waveform expectation and [48 MHz example](info.md#how-to-test). Qualify the specific function. Connector delays are new measurements. |
| 9–10, 15, 17 | Qualify current [hardware results](../STATUS.md) and [protocol coverage](protocols.md) for the failing UART direction, I²C target rate, low-speed panel or Ethernet TX. Check the corresponding first-day step. |
| 8 experiments, 11, 13–14, 16 | Keep [experiment](codex-experiment.md), [I²C timing](../flow/reports/open-drain-2026-12-15.md), 1-Wire and keyboard results at their demonstrated scope. Note the failed physical case. A Fast-mode miss needs an explicit timing caveat even if data passes. |
| 18 | Qualify [ping on current code](../README.md) and [first-day reception](first-day.md) if store ping fails. Revisit the overlap claim only with a timed counterexample. A loss-rate miss alone changes no historical count. |

## Three-minute shot list

Film each setup while it is wired. The table gives **edit order**. Save
the originals under `$E` by shot number. During 4a film shot 5, then the
opening close-up while the title holds. Lock focus and exposure on the
monitor and check for rolling bands. Enlarge the terminal text and keep
the command and result together.
Label shots with the short commit ID. Use these lines for passes
only. For a miss, show the first discrepancy and say what failed or stayed
open in the same slot. Keep the final frame through 03:00.

| Time | What to film | Say |
| --- | --- | --- |
| 00:00–00:10 | 1 · Start tight on the finished VGA title, then pull back to show the cable and board. | “Three programs on this FPGA keep the picture on screen after the host stops sending data.” |
| 00:10–00:23 | 2 · Overhead, trace the USB-Blaster cable, then the Pico's four SPI wires and two grounds. | “One cable loads the FPGA, and the small board beside it sends instructions and data over these four signal wires.” |
| 00:23–00:36 | 3 · Screen capture both 48 MHz timing reports side by side, then zoom in on the VGA clock and worst slacks. | “The video build has its own timing check because the colour signals must reach the converter before it samples them.” |
| 00:36–00:47 | 4 · Frame KEY0 and the lock LEDs, then cut to the three ID reads in run 4. | “After reset, we read the same four bytes three times to check the link before loading a program.” |
| 00:47–01:05 | 5 · Run 4a in one take with the prompt beside the monitor, from the bars through the change and ten seconds at rest. | “The host replaces the bars from the bottom up, then leaves the machines reading eighty by forty-eight colour cells from the store.” |
| 01:05–01:18 | 6 · Show the ordinary image label, then freeze on `run_until(4)` and underline `push block` and the last zero. | “We sent twenty-three and stopped machine two just before it puts a word into the empty receive queue.” |
| 01:18–01:31 | 7 · Keep the first line visible as you step once and point to each number in `5 1 5`. | “Two bits went to the pins, so when we step forward once, the remaining bits give us five.” |
| 01:31–01:44 | 8 · Follow the two I²C wires to the Pico in run 10, then show the address scan and read. | “Here the Pico controls the bus and Mimic answers as a sensor at address zero x four two.” |
| 01:44–02:00 | 9 · Show the real EEPROM in run 13, the AD BE read and the shortest measured clock pulse with cursors. | “Now Mimic controls the bus, and we check both the returned bytes and the clock timing at the memory chip.” |
| 02:00–02:16 | 10 · Split screen with the 12M listing and key events as SW0, SW2 and SW4 go up and down. | “The computer sees a full-speed USB keyboard and reports both presses and releases for A, C and E.” |
| 02:16–02:29 | 11 · Trace the Ethernet cable back to the receive circuit, then show `store=True` and the ARP reply. | “The first request asks who owns this address, and the FPGA receives it through the shared store.” |
| 02:29–02:45 | 12 · Hold on the five pings and corresponding replies, then show the measured long-run count if available. | “The sequence numbers let us match each reply to its request and spot any gaps.” |
| 02:45–03:00 | 13 · End on the dated checklist with passes, failures and open rows legible, then hold on the board. | “These are the checks we could finish on the FPGA in six hours, and the checklist shows exactly what remains open.” |

## One-page checklist

Tick only passes. Write **F** or **OPEN** alongside the others. Times are
estimates in minutes including normal rewiring. Follow the
[one-day order](#one-day-order) for Monday's priorities and time limits.
Skip the long ping before sacrificing the short one.

| Run | Min | Pass mark |
| --- | ---: | --- |
| ☐ 1 Pins | 65 | 58/58 RTL |
| ☐ 1 Optional wrapper | 40 | 6 + 3 pass |
| ☐ 2 Quartus | 20 + 60 | 48 verdict, separate 24/10/20/40 reports |
| ☐ 2a VGA fit | 20 | 29 locations, DAC clock and positive slacks |
| ☐ 3 Load | 10 | Lock, heartbeat, reset |
| ☐ 4 SPI | 25 | MIMC ×3, zero errors |
| ☐ 4a VGA | 15 | Bars → title, stable 10 s |
| ☐ 5 SM0 | 5 | True, 21 |
| ☐ 5a Debugger | 10 | PC 4 → 5, RX 0 → 1, read 5 |
| ☐ 6 Store | 10 | Four correct |
| ☐ 7 UART inside | 10 | Eight bytes, Hi Mimic |
| ☐ 8 Experiments | 10 | Loopback + five correct |
| ☐ 9 UART outside | 15 | 12/16 at both rates |
| ☐ 10 Sensor | 15 | 0x42 answers, 0x43 silent |
| ☐ 11 Stretch | 10 | 0x53, stall, STOP |
| ☐ 12 Scope | 30 | 500 kHz, clocks, two delays |
| ☐ 13 EEPROM | 40 | AD BE, separate 400 kbit/s timing verdict |
| ☐ 14 Search | 20 | Two valid ROMs, F0 twice |
| ☐ 15 Panel | 25 | 1.5M, lights follow |
| ☐ 16 Keyboard | 30 | 12M, A/C/E down and up |
| ☐ 17 UDP | 20 | Link and five packets |
| ☐ 18 Store ping | 35 | ARP, 5/5, ≥299/300 |
| ☐ Before return | 20 | Review gaps, retry while wired, back up evidence |

Before disconnecting, open each saved log, capture and photo. Check
`runs.txt` against the list, record any claim affected, and copy the
folder to a second disk. Unplug experiments and power down both boards.
