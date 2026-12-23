# Experiment 3

**E1 is frozen for layout. C2 is the fallback.** Only [dev4
builds with the original SRAM LEF](layout) can qualify now.
LibreLane 3.1.0rc1 timing is kept separately as historical evidence.
See the [49% placement](layout/routing) for measured router time,
Metal3 overflow and the minimum number of wires crossing each vertical
line of the routing grid.

Open [the offline pin viewer](viewer/mimic.html) locally to follow a USB report
into an Ethernet frame, then follow a [different reply](loop) back to
the same USB port. Enter new data to [run the circuit](live) locally.
Edit both ends of a custom protocol under **Write PIO**.
There, choose **MOV · E1 option off**, then **MOV · enable bit 0**.
The same program can now release the line and get a reply. Read the
[Pico measurements](pico/measured), filter the [offline table](measured/pico.html)
or compare the [two parked pins](merge/MOV.md). In the new
[two-machine program](merge/irqwait/shared.pio), one machine writes a
shared pin low while the other waits for an interrupt to clear.
[Step through tick 5](merge/irqwait/scope.html) or choose
**IRQ WAIT · no host** in the table. The Pico and E1 in measured mode
let the second write through. Main and C2 keep the pin high.
See the [E1 fault campaign](faults/e1) for the individual
register and pin observations that detect changes to these rules.
Under **Capture**, a second chip watches both links. Try a one-clock
error on TD− with four probes and then with only three.
For a start at address zero, see the
[63-packet startup](boot). [Enter eight bytes](boot/direct) after the
two E1 cores finish configuration and recover them from the frame.
[Move the write one clock later](boot/direct/scope.html) to see the
last successful poll turn into a NAK. A separate
[two-chip run](bridge) starts at USB address zero, rejects a damaged
network report and transfers two new ones. Follow it on the
[offline timeline](bridge/timeline.html). The first ACK disappears
on the cable. USB retries and the network still sees one copy.
To repeat this from reset using only package pins, [program both
E1 simulations over SPI](boot/pins). Both controllers can
leave before you choose the data. The reader checks all 86 USB
packets and both outgoing frames from the recorded levels.
The two chips also [run on separate clocks](boot/clocks).
In the [two-chip bench](boot/bench/bench.html), start both from
reset, wait for the two SPI controllers to leave and choose the
reports yourself. The [scope and downloads](boot/bench) show which
USB acknowledgment overlaps each Ethernet preamble.
For an instant comparison, choose **See six reports**. Frames
[22, 27 and 28](boot/stream) carry identical data. The first two
reach Ethernet. The third is a retry and gets just an ACK.

For another workload, send [eight channels as a pulse train](pulse/tx).
The source supplies new values through five pins. Three machines
compute the check, pack the message and drive the wire. The 62
case shows why an inserted zero just before a flag matters.
In [Pulse link](pulse/live), load the two simulated packages,
move any channel slider and send a new frame. The receiver
reports what actually arrived. Change one instruction and try
again. The [receiver](pulse/rx) recovered all 504 requested
channel values in one 63-frame run. These are follow-ups after
the published draw.

In the [pin viewer](viewer/mimic.html), switch to **Page loads** to see a machine wait
forever, then finish within 397 clocks with [fair arbitration](fair).
Try [teaching the chip from its pins](learn). The host leaves
before a single example arrives. Under the same traffic that
starves the original machines, the chip learns a lookup table and
answers a different four-bit query on every clock. In [the bus
recorder](learn/waveforms) the chip learns a six-wire transaction
and chooses one of four serial outputs on a second chip.
For a separate test of the store, send [512 bytes](fair/traffic)
while three machines load pages. At a steady byte every 12
clocks, the whole queue loses at most one clock to the host.

See [the warning display](alarm) for a program that needs both fair
service and the new PIO controls. In [the pulse exchange](live/wires)
a sticky write to a live wire changes a reply on a second chip. The [panel demo](panel) carries a live USB report through Ethernet
to a continuously scanned display and checks all 2,048 pixels.
See the [ranked plan and notebook](../../docs/codex-experiment-3.md).
This branch keeps the original build of record and existing tests unchanged.
Each build below starts from the [two-feature tree](../design2/candidate_a/identity.json).
Select the controls at setup as described below. Only a layout and
complete test results with the matching source ID count for submission.

| Pass `--variant` to the staging and proof tools | Hardware change |
| --- | --- |
| `b1` (default) | [Output controls](pio/compat.patch) and PIO_COMPAT bits 0…3 |
| `b2` | B1 with [input timing](variants/feedback.patch) |
| `fair` | [Fair page arbitration](fair) alone |
| `c2` | B2 and fair pages. Keep as the fallback |
| `d1` | C2 with [immediate instruction issue](immediate) |
| `d2` | Same instructions as D1, [parallel selector and watchdog decode](immediate) |
| `e1` | C2 plus [the measured RP2040 behaviours](measured). The Pico released the counter one clock after IRQ_FORCE in all 16 rounds, as on main, C2 and E1. Direct issue in D1/D2 missed all 16 |
| `e2` | Earlier experiment with a separate [watchdog correction](variants/watchdog.patch) so an abandoned wait cannot delay its handler. The watchdog is a Mimic extension. E2 [reproduced E1's results](pico/E2.md) on the 944 earlier traces with the watchdog disabled |

See the [differences and costs](../../docs/design3-compatibility.md),
[Pico comparison](pico), [SDK loader](pico/SDK.md), [USB report sender](report),
[concurrent Ethernet and USB endpoint](overlap) and
[two-chip experiment](link). See the [instruction proof](step) and the [resource and concurrency checks](additions).
The packet programs run on the starting
circuit as well. The [page demonstration](fair) requires the new policy.

Run from the experiment checkout with the repository's tools on PATH.
The staging tool refuses to reuse a destination. It verifies both input
and output identities, including the files outside the RTL.

```sh
lab="$PWD/experiments/design3"
trial="$PWD/../design3-trial"
python3 -B "$lab/stage.py" --variant c2 "$trial"
python3 -B "$lab/prove_off.py" --variant c2
(
    cd "$trial"
    make lint
    make -C verif/replay
    cd sw
    PYTHONPATH=../verif/replay:. python3 -m pytest -q -p recorder \
        "$lab/pio/test_output_controls.py"
)
```

The candidate is staged in the detached worktree's **index**. Its HEAD
still identifies the original reference. Use `git write-tree` to obtain
the build input, or `git diff --cached` to inspect changes.
[Identity](identity.json) pins the source, complete index and patch.

## Enable the RP2040 output controls

```python
from mimic.host import SMConfig

host.pio_compat()
cfg = SMConfig().set_out_pins(0, 5).set_out_special(True, True, 5)
host.sm_init(1, cfg)
```

With OUT PINS, 6, the five colour bits reach the pins when the sixth bit
is one. Zero drops the write, so another writer can appear on that edge.
The pin latch keeps its value if no writer wins. The enable bit neither
changes the direction latch nor consumes an extra bit. A selector inside
the output window still supplies data. The SDK-style helper takes
`(sticky, has_enable_pin, enable_pin_index)`.

For a register host, write 1 to **0x6a** before programming EXECCTRL.
A reset or clearing bit 0 disables the feature and clears all four sets
of fields. Enable it before writing those fields again. The original
program words, masks and delays stay intact. To gate MOV PINS on E1,
enable bit 6 as well as bit 0 and set INLINE_OUT_EN in that machine's
EXECCTRL. Bit 2 alone can still lose a delay that was already underway.
Use bit 6 to preserve the remaining count across a force.

| Bit | Function when set |
| ---: | --- |
| 0 | Enables EXECCTRL bit 17 OUT_STICKY, bit 18 INLINE_OUT_EN and bits 23…19 OUT_EN_SEL on each machine |
| 1 | Reverses and inverts reserved MOV operation 3 as in the saved silicon observations |
| 2 | Ignores the delay encoded on a directly forced instruction |
| 3 | Makes pins 16…31 read zero for programs expecting unconnected inputs. This hides the virtual signals from pin reads, including both match flags |
| 4 | In B2, C2, D1, D2, E1 and E2, adds the missing input clock for two-clock bypass or four-clock synchronized feedback |
| 5 | In D1 and D2, executes a directly written instruction on that bus edge and reads instruction memory at the current PC. Ignores the forced delay regardless of bit 2 |
| 6 | In E1 and E2, selects measured MOV PINS, FIFO, INSTR, child stall, forced execution, IRQ wait and delay behaviour. In E2 a watchdog redirect also discards an abandoned delay |
| 7 | In E1 and E2, treats the later MOV PINDIRS and WAIT JMPPIN encodings as inactive. Leave clear for those two extensions |

Fair arbitration uses bit 0 at **0x6b** on the builds that support it.
Call `StoreHost.page_fair()` once at setup. With a quiet host a fresh
request starts by 297 clocks and finishes by 396 for machines 0–2.
Machine 3 takes at most 298 and 397 respectively.
[Proof and reproduction](fair/README.md) include the separate bound
for an earlier host duplicate, and the exact edge-count convention.

With all options off, host calls emit their original transfers. In
particular, resetting a never-enabled driver emits no extra control write.
Raw register users should also clear the mode themselves when switching
back to old software without a chip reset.
