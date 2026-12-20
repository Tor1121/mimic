# Monday · Design 2 on the DE10-Standard

**Try the 48 MHz store ping immediately after the 40 MHz ping in
[step 18](../../docs/bench-session.md#18-store-path-ping--35-min--new-path-claimed-function).
Keep the wiring.** Allow 15 minutes, including five minutes for 300 pings.
Keep the 40 MHz result separate. The optional keyboard takes another
20–30 minutes and uses the same image. Leave time to back up the evidence.

Use a separate folder for this build. The ordinary 48 MHz image has
the same filename. Check the source tree and the SOF hash before loading.

## Before the session · about 20 minutes unattended

Build **`de10_mimic_48.sof`** from `exp/design2-fpga` with Quartus Prime
Lite and Cyclone V support. Allow 20 minutes as in the session plan.
The actual compile time for this design is unknown. Use the absolute `$E` from
[Monday's plan](../../docs/bench-session.md) in every terminal. Run from
the repository root in Bash. This keeps the ordinary images and Pico
files intact. The patch is already in the source.

```sh
export B="${E:?set E as in the session plan}/design2-48"
(
  set -eo pipefail
  git fetch origin exp/design2-fpga
  rev=$(git rev-parse FETCH_HEAD)
  mkdir "$B"
  echo "$rev" | tee "$B/commit.txt"
  git rev-parse "$rev:src" | tee "$B/src.txt"
  test "$(cat "$B/src.txt")" = 9ee3be291a15e3c1265f8ba729b41dde86263eca
  git archive "$rev" src flow/fpga/de10_standard sw/mimic sw/board experiments/design2/board | tar -x -C "$B"
  cd "$B"
  bash experiments/design2/board/kit.sh design2
  (cd design2 && sha256sum *.py mimic/*.py mimic/drivers/*.py) > pico.sha256
  cd flow/fpga/de10_standard
  quartus_sh --version | tee "$B/quartus.txt"
  quartus_sh --flow compile de10_mimic -c de10_mimic_48 2>&1 | tee "$B/build.log"
  cp output_files/de10_mimic_48.{sof,sta.rpt,fit.rpt} "$B/"
  sha256sum "$B/de10_mimic_48.sof" | tee "$B/image.sha256"
)
```

**Load only on MEETS.** Check fit for 5CSXFC6D6F31C6. In the timing report
find CLOCK_50 at 20 ns and the derived 48 MHz clock at **20.833 ns**.
Check internal paths on both edges of the PLL clock. The receiver
samples on both edges.
Require positive worst setup and hold slack across all corners. Save the
period, both slacks, limiting paths, corners, Fmax and verdict in
`$B/timing.txt`. A SOF alone proves no timing margin.

**Fallback.** For a failed fit or missed slack record MISSES. For a
missing report, clock or internal constraint record UNKNOWN. Keep the
build directory, log and available reports. Leave both candidate runs
OPEN. Use the passing **original 40 MHz** image and `link(40)` for step
18 and continue Monday's plan. Never try the 48 MHz scripts at 40 MHz.

No wrapper, pin or constraint edit is needed. The [48 MHz revision](../../flow/fpga/de10_standard/de10_mimic_48.qsf)
already selects the PLL and reads the candidate in `src/` through the
[shared project](../../flow/fpga/de10_standard/de10_mimic.qsf). The
[constraints](../../flow/fpga/de10_standard/de10_mimic.sdc) derive the PLL
clock and uncertainty. External GPIO paths are excluded. A timing pass
cannot establish cable or pad performance.

## Ping at 48 MHz

Stop the 40 MHz script and capture. Exit its REPL with Ctrl-]. Follow
step 18 through address removal, then unplug the cable. Keep SPI and both Ethernet pairs exactly
as they were. SW9 down. Use only the dedicated isolated 10BASE-T adapter,
no live network or PoE. TD+ stays on GPIO[14] (header 17), TD− on
GPIO[15] (18), RX on GPIO[16] (19) through the same bias network.
Recheck about 1.0 V at the bias node. Stop at 2.73 V. Save the reading
and the location of `rx.jpg` in `$B/runs.txt`.

Run `sha256sum -c "$B/image.sha256"` and require OK. In Quartus
Programmer select the FPGA as in step 3 and load
**`$B/de10_mimic_48.sof`**. Require 100%, LEDR0 lit, LEDR1 blinking at
about 1.43 Hz and LEDR2 off while holding KEY0, on after release.
Save `$B/lock.jpg`.
Copy the kit into its own folder on the dedicated Pico W. Keep the
original files at the root. Repeat the export in each new shell. Check
that the listing includes `board48.py`, `ping48.py` and `pace48.py`.

```sh
export B="${E:?set E as in the session plan}/design2-48"
(cd "$B" && mpremote cp -r design2 :.)
mpremote fs ls :design2 | tee "$B/pico-files.log"
script -q -c 'mpremote repl' "$B/ping-pico.log"
```

Tap KEY0, then Ctrl-D on the Pico. Paste this block with Ctrl-E, paste,
Ctrl-D. Keep the cable unplugged.

```python
import os, sys
os.chdir("design2")
sys.path.insert(0, ".")
import board48, ping48
from mimic import regs as R
h = board48.link()
print("idle", (h.bus.read(R.PINS) >> 6) & 1)
```

Require `4D494D43` three times, `MRX_CLOCK 2` and `idle 0`. Stop on
any mismatch. The ID is shared by the two images. The new register
at `0x69` must accept and return 2 while the receiver is off. That
selects 48 MHz with tracking. It does not change the board clock.
The control returns 0 for this write. If the helper says to disable
the receiver after a fresh reset, check the SOF path first.

```python
ping48.run(h)
```

Check the printed hash prefixes against `$B/pico.sha256`. Connect the
cable after `store listening, MRX_CLOCK 2`. The [script](board/ping48.py)
rearms the same store receiver before computing each reply. Machines 1
and 3 [send five half-bits every twelve clocks](paced48/README.md).
The old 40 MHz sender would run too fast. Keep the same 56-byte ping
payload. Its reply takes 98 of the 100 bytes allowed before the FCS.

On Linux replace `eth0` in **both** shells with the isolated adapter from
step 18. Never use a management port. Check for 10 Mbit/s half duplex
in the link log. Add the address only if it was removed in step 18.

```sh
IF=eth0
sudo ip link set "$IF" up
sudo ip addr add 169.254.77.1/16 dev "$IF"
ethtool "$IF" | tee "$B/link.log"
sudo ip neigh flush to 169.254.77.77 dev "$IF"
sudo tcpdump -ni "$IF" -s0 -w - 'arp or icmp' > "$B/ping.pcap"
```

After capture starts, run both tests in the second shell.

```sh
IF=eth0
ping -I "$IF" -c 5 -s 56 169.254.77.77 | tee "$B/ping-five.log"
ping -I "$IF" -c 300 -s 56 169.254.77.77 | tee "$B/ping-long.log"
```

**Pass** requires `answered ARP from 169.254.77.1`, `answered ping from
169.254.77.1` and matching replies by sequence number on the computer.
Score **5/5 then at least 299/300**. Save the exact loss, including
request 2, in `$B/runs.txt`. Score a short run separately and leave
an unrun long test OPEN. One-second pings cannot prove overlap.

**Fail** on missing link, no ARP reply, wrong bytes or too much loss.
Save the first failure. Check the loaded image, bias and RX activity.
Keep a retry separate. Stop capture and the Pico with Ctrl-C, exit the
REPL with Ctrl-]. In the capture shell remove only the address you added.

```sh
sudo ip addr del 169.254.77.1/16 dev "$IF"
```

## Optional keyboard · full-speed USB at 48 MHz

**Same SOF, no rebuild.** Unplug Ethernet and power down both boards
before rewiring. Remove both Ethernet pairs and the bias network. Keep
SPI. Follow [step 16](../../docs/bench-session.md#16-full-speed-usb-keyboard--30-min--new).
Wire D+ to pad 3 (GPIO[13], pin 16), D− to pad 2 (GPIO[12], pin 15)
through 33 Ω each near the FPGA. Pull cable-side D+ to pin 29 (3.3 V)
through 1.5 kΩ. Common ground, VBUS disconnected, no pad 6 resistor.
SW9 up, SW0–4 down. Leave USB unplugged. After power-up reload the
**same** `$B/de10_mimic_48.sof` and check lock and reset again.

```sh
script -q -c 'mpremote repl' "$B/fs-pico.log"
```

Tap KEY0 and soft-reset the Pico with Ctrl-D. Paste as above.

```python
import os, sys
os.chdir("design2")
sys.path.insert(0, ".")
import board48, keyboard_demo
h = board48.link()
keyboard_demo.run(h)
```

Require the same three IDs and register readback. The keyboard clears
the Ethernet setting. Plug into the powered hub **only after**
`waiting for the computer`. In another shell run

```sh
(lsusb -d 1209:0001; lsusb -t) | tee "$B/fs-host.log"
sudo stdbuf -oL evtest | tee "$B/keys.log"
```

Select **Keys**. Focus a blank editor, raise SW0, SW2 and SW4 briefly,
then lower all. **Pass** requires stable 12M, configuration 1, switches
`15` then `00`, and host press **and release** events for A, C and E.
Expect a reset at plug-in. Repeated resets, low speed, missing keys
or a missing release fail. Keep all three logs and any capture.
Unplug before Ctrl-C on the Pico. Exit with
Ctrl-], lower SW9 and power down before removing the wiring. Return to
the original image and Pico files for the next scheduled run. Back up
`$B` with the other evidence.

## Rehearse without a board

From this checkout with cocotb, Unix MicroPython and Verilator
installed, run

```sh
make -C experiments/design2/board/sim
```

The [simulation](board/sim/bench_sim.py) reads the Python blocks on this
page, builds the Pico folder from scratch and feeds the SPI bytes into
the Verilog through the header at 1 MHz. It uses the source list from
the Quartus project, a simulated PLL and digital peers. It waits for a
five-clock link pulse, checks ARP and five echo replies on both TX pins,
then enumerates the keyboard and checks press and release reports.
Expect two passes. To use the original four-state board model, append
`SIM=icarus`. That run is slower.

**What this does not check.** The long cable trial, the actual SPI and
Pico execution times, Quartus fit and timing, the board PLL, bias,
signal levels and pad behaviour still need the bench. The full-speed
USB check is digital only.
