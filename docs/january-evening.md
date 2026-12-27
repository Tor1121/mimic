# January evening on the DE10-Standard

**Simulation only.** Allow 135 minutes plus an optional hour. Freeze these twelve IDs in order before starting. Record every row, including FAIL and OPEN, even after an early stop. [Preparation, choices and rehearsal](../flow/fpga/de10_standard/captures/README.md) cover advance image builds and extra parts.

| min | step or filename stem | trigger and observed lines in channel order | pass or action |
|---:|---|---|---|
| 15 | Analyzer alone | Install PulseView and sigrok-cli. Plug in only the analyzer. For an FX2 clone use Zadig → List All Devices → identify by unplugging → WinUSB **only on that device**. In PulseView connect via fx2lafw, USB, Scan, select the reconnected device. | Run without trigger, D0 grounded then on a verified 3.3 V source through 10 kΩ with common ground. See low then high. If missing, check driver, firmware and direct USB port. Stop on drops. |
| 25 | Wire, copy, load 24, gates | Fixed map below, no USB fixture yet | Three IDs, self-test and all five store checks. Stop on any miss. |
| 10 | uart | D4↓ TX | 750000 8N1, `00 ff 55 aa 4d 69 6d 63` and True. Stop until correct. |
| 20 | usb | D2↑, D2–3 D+ D− | Low-speed SETUP DATA0 end to ACK start 32–104 samples. If fixture absent mark OPEN. |
| 10 | Load 40 | Remove USB fixture first. Repeat gates. | Stop on failure. |
| 5 | aud | D4↓, D0–5 data 0–3, clock, sync | 1 MHz branch 12345678 hex |
| 5 | tdm | D2↑, D0–2 data, clock, frame | 1 MHz slots 123 and 456 |
| 5 | flexray | D0↓, D0–1 TX, enable | 2.5 Mbit/s header vector |
| 10 | dual | D0↑, D0–3 DATA CLK LOAD LDAC, D4 board TX, D6 Pico TX | TLC5620 overlaps board UART. Both UARTs independently decode 55 hex at 500000. **Useful stop here**, go to archive. |
| 4 | xy | D0↑, D0–3 clock, sync, X, Y | 1 MHz, 123 and 456 |
| 4 | nec | D0↓, D0 envelope | address 1, command 2 |
| 4 | microwire | D2↑, D0–2 DI, SK, CS | 9-bit request 155 hex only |
| 4 | miller | D0↓, D0 TX | 1 Mbit/s, 00 55 hex |
| 4 | tlc | D0↑, D0–3 as dual | channel 2, code 90 |
| 4 | caliper | D0↑, D0–1 data, clock | 123 and 456 |
| 6 | Archive | Run all below, annotate reasons and Pico outcomes. | Reopen files, back up folder to second disk. |
| +60 | [Optional keyboard](../flow/fpga/de10_standard/net_keyboard/README.md) | Power off, remove analyzer and pull-up. Use only the isolated solderless fixture and keyboard image. From captures run `cd ../net_keyboard` and follow linked steps 1–11. | Handoff under 28 ms, 500/500, exact text after isolation, reset stops it. Save failures. |

**Fixed wiring.** Power off before wiring. Verify pin 1 and 3.3 V ratings. No supplies joined, no analyzer power lead, avoid header 11 (5 V). Common ground at 12/30 with Pico pins 23/28 and analyzer ground. Short Pico GP17/18/19/16 → GPIO[0–3] header 1–4 (CS, SCK, MOSI, MISO). Separate clock from data. D0–5 → GPIO[10–15] header 13–18 respectively (chip pads 0–5). Weak 10 kΩ pull-up from 17 to 29 for UART idle. D6 → Pico GP2 physical 4 only. D7 spare. Never join outputs. USB row only, power off to add 33 Ω each from 15/16 to breakout D+/D−, 1.5 kΩ from D− to 29, ground 30, VBUS insulated. Leave unplugged. Reload after every power cycle.

**PowerShell from repo root**, Python 3.10+, MicroPython on a dedicated clean Pico W, close serial monitors. Run once. Stop on any copy error or fewer than ten vectors. Keep the transcript and copy REPL output separately.

```powershell
$Images = 'C:\January\approved'  # only image selection, one reviewed build set
$E = "$HOME\January-$(Get-Date -Format yyyyMMdd-HHmmss)"
mkdir $E
Start-Transcript "$E\bench.txt"
git rev-parse HEAD
Get-ChildItem $Images -Recurse -Filter *.sof | Get-FileHash
py -m pip install mpremote
sigrok-cli --version
cd flow/fpga/de10_standard/captures
$env:PYTHONPATH = (Resolve-Path ../../../../sw).Path + ";" + (Resolve-Path ../../../../sw/board).Path
py stage.py "$E/pico"
Push-Location "$E/pico"
py -m mpremote connect COM9 cp -r mimic :
py -m mpremote connect COM9 cp -r jan_vectors :
py -m mpremote connect COM9 cp january.py pico_fpga.py programs.py selftest.py store_demo.py witness.py usb_demo.py :
py -m mpremote connect COM9 ls :jan_vectors
Pop-Location
py -m mpremote connect COM9 repl
```

**Load** in Quartus Programmer, switches down, USB-Blaster → Auto Detect → 5CSXFC6D6 → Change File → select `24/de10_mimic.sof` or `40/de10_mimic.sof` under $Images as listed → Program/Configure → Start. Require 100%, LEDR0 on, 1 blinking and 2 on after KEY0 release. Stop and recheck chain and timing if wrong. Tap KEY0 before every run. Reconnect REPL after power-up. Run these lines at the Pico prompt with m set to the loaded MHz. The store test erases both banks.

```python
import pico_fpga, selftest, store_demo, january, usb_demo
from mimic import regs as R
m = 24
h = pico_fpga.connect(clk_hz=m*1000000)
print([hex(h.bus.read(R.ID)) for i in range(3)])
print(selftest.run(h))
print(store_demo.run(h))
```

Require 4d494d43 three times and both True. Recheck grounds, CS/SCK spacing and COM9 on error. **PulseView** enable D0–D7 in order (names 0–7 or D0–D7), 24 MHz, 10% pretrigger, 4 M samples (USB 12 M), no decimation. Arm listed edge then run `print(selftest.run(h))` for uart. For usb run `usb_demo.run(h)` first, arm at “waiting for the computer”, then plug into a powered hub. Unplug before Ctrl+C. For each 40 MHz ID enter `go = january.load("aud")` with that ID, arm, then `go()` once. Save native single-device sessions as ID.sr in $E, e.g. uart.sr. In a second PowerShell in captures set $E to the folder path printed by mkdir. Substitute the ID below.

```powershell
py check.py aud "$E/aud.sr" | Tee-Object -Append "$E/checks.txt"
py check.py all "$E" | Tee-Object -Append "$E/report.txt"
```

Require PASS and exit 0. Blind rows compare frozen edge intervals. On failure keep the original, check pin order, idle, clock and clipping, retry once as `aud-2.sr`, then continue unless a gate failed. Never discard a failure. Missing first files stay OPEN. Archive even on stop. Exit REPL with Ctrl+] then `Stop-Transcript`. No full-speed USB, 10 Mbit Ethernet or analog verdict from these samples.
