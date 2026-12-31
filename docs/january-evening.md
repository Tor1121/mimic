# January evening on the DE10-Standard

**First do the [three tests at 48 MHz](bench-48mhz.md), then the [eleven invented protocols](../verif/invented/board/README.md), then [five real parts](parts-evening.md).** All three matter more than this list.

**135 minutes at the bench.** Add 60 minutes for the optional keyboard.
Allow separate preparation time. These tests have run in simulation only.

The Pico tells the FPGA what to send. The analyzer listens. PulseView saves
what it heard. The checker reads that file.

**Tonight's list, in order**

| Part | Captures | Needs the USB breakout? |
|---|---|---|
| 5 | 1. `uart` | No |
| 6 | 2. `usb` | Yes |
| 8, first four | 3. `aud`, 4. `tdm`, 5. `flexray`, 6. `dual` | No |
| 8, last six | 7. `xy`, 8. `nec`, 9. `microwire`, 10. `miller`, 11. `tlc`, 12. `caliper` | No |

**Useful stopping point → after `dual`, go to [Archive](#9-archive).**
Without the USB parts you can still do all eleven other captures.

A tick means you recorded the outcome. Keep **PASS**, **FAIL** and **OPEN**
(unrun or missing). Keep the first failure even if a retry passes.
**Stop** means stop testing, make the bench safe and archive whatever you have.

## 1. Before the evening

**30 minutes plus build time · Finish with the parts, approved images and a list of twelve runs.**

### 1A. Pack the bench

1. [ ] Pack the DE10-Standard, its manual, power supply and USB-Blaster cable.
2. [ ] Pack a dedicated clean Pico W with headers fitted and MicroPython installed.
3. [ ] Pack its USB data cable.
4. [ ] Pack the eight-channel 24 MHz digital analyzer with ground lead and USB cable.
5. [ ] Pack a meter, breadboard, short jumpers and a 10 kΩ resistor.
6. [ ] Pack a second disk for the evidence.
7. [ ] For `usb`, add a solderless USB breakout, powered hub, two 33 Ω resistors and one 1.5 kΩ resistor.
8. [ ] For the keyboard, add the USB parts and a terminal-block Ethernet socket.
9. [ ] Add a short Ethernet cable and an isolated adapter that supports 10 Mbit/s.
10. [ ] Add two 47 Ω resistors, one each of 100 Ω, 330 Ω, 1 kΩ and 2.2 kΩ, and a 100 nF capacitor.
11. [ ] Copy tonight's list into your notes with all twelve IDs marked OPEN.

**If this fails** — Missing headers or basic measurement tools? Stop. No soldering.
Missing USB or Ethernet parts? Skip only the affected rows. Keep them OPEN.

### 1B. Check the images

An image is a file ending in `.sof`. Its folder tells you the FPGA clock.
The analyzer stays at 24 MHz throughout.

| File under the approved folder | Derived clock period | Used for |
|---|---:|---|
| `24/de10_mimic.sof` | 41.667 ns | UART and low-speed USB |
| `40/de10_mimic.sof` | 25 ns | All ten captures in part 8 |
| `keyboard/net_keyboard.sof` | 20.833 ns | Optional 48 MHz keyboard only |

1. [ ] Match all images to one reviewed source revision using the [build notes](../flow/fpga/de10_standard/captures/README.md#before-the-evening).
2. [ ] Keep the source SHA, build logs, pin reports and timing reports with the images.
3. [ ] Check each report for the 50 MHz input and the derived period above.
4. [ ] Check for positive setup and hold slack at every corner.

**If this fails** — A missing timing report or wrong clock leaves the image OPEN.
Never substitute another clock or a previous build. Stop without the 24 MHz image.
Without 40 MHz, archive after part 6.

### 1C. Prepare the computer

1. [ ] Check that Windows has Git, Python 3.10 or newer and Quartus Programmer with Cyclone V support.
2. [ ] Install PulseView.
3. [ ] Install sigrok-cli.
4. [ ] Open **PowerShell** in the repository root.
5. [ ] Run each line separately.

```powershell
py --version
py -m pip install mpremote
sigrok-cli --version
```

**Good** — Python reports 3.10 or newer. The install succeeds or says already satisfied.
The last command prints a sigrok-cli version.

**If this fails** — Check the Python launcher and the sigrok-cli folder on PATH.
Reopen PowerShell. Stop if a command still fails.

### 1D. Only if repeating the offline simulation

1. [ ] In **PowerShell** with the rehearsal tools on PATH, run `verilator --version`.
2. [ ] Match the tested build, **Verilator 5.049 devel**, revision `v5.048-166-ge965fb92d (mod)`.
3. [ ] Follow the [offline rehearsal in Bash](../flow/fpga/de10_standard/captures/README.md#repeat-offline-from-this-directory).

**If this fails** — Ubuntu's packaged build can stop on warnings. Use the tested
build. Keep the warnings enabled. Stop the rehearsal until it builds.
Verilator is unnecessary for checking saved files at the Windows bench.

## 2. Set up the analyzer

**15 minutes · Finish with a trace that shows a known low and a known high.**

### 2A. Find the device

1. [ ] Leave the FPGA and Pico disconnected.
2. [ ] Plug only the analyzer into a direct USB port.
3. [ ] For an FX2 clone, open Zadig.
4. [ ] In Zadig, select **Options → List All Devices**.
5. [ ] Unplug the analyzer to see which entry disappears.
6. [ ] Plug it back in to confirm the entry.
7. [ ] Install WinUSB **only on that identified analyzer** if needed.
8. [ ] In **PulseView**, open the device selector.
9. [ ] Choose the matching driver (`fx2lafw` for the FX2 clone).
10. [ ] Select USB.
11. [ ] Click **Scan**.
12. [ ] Select the reconnected analyzer.

**Good** — Eight digital traces appear. D0 means digital channel zero.

**If this fails** — Check the driver and FX2 firmware. Try a direct USB port.
Stop if identification is uncertain. Never replace another device's driver.

### 2B. Set up a short recording

1. [ ] In **PulseView**, enable all eight channels in order.
2. [ ] Keep the labels `0` through `7` or `D0` through `D7`.
3. [ ] Select **24 MHz** as the sample rate.
4. [ ] Select **4 M samples** as the length (about 167 ms).
5. [ ] Turn off decimation so every sample is kept.
6. [ ] Clear all triggers for this first test.

**If this fails** — Check that you selected the analyzer instead of the demo
device. Stop if the driver cannot record all eight channels at 24 MHz.

### 2C. Prove D0 works

**Power off before every wiring change.** Disconnect USB power as well.
Verify pin 1 against the board manual. Confirm the analyzer accepts 3.3 V
logic. Never join supplies. Never attach the analyzer power lead.
**Leave header pin 11 alone. It carries 5 V. Never join two outputs.**

1. [ ] With power off, connect the analyzer ground to header 30.
2. [ ] Connect D0 to the same ground through the breadboard.
3. [ ] Power the board from its supply.
4. [ ] Reconnect the analyzer to USB.
5. [ ] In **PulseView**, click **Run**.
6. [ ] Look for a flat low line on D0.
7. [ ] With the meter, confirm 3.3 V at header 29 relative to 30.
8. [ ] Turn off the board.
9. [ ] Disconnect the analyzer USB cable.
10. [ ] Move D0 from ground to header 29 **through 10 kΩ**.
11. [ ] Restore board power.
12. [ ] Reconnect the analyzer.
13. [ ] In **PulseView**, repeat the same recording.
14. [ ] Look for a flat high line on D0.

**If this fails** — Check the common ground and D0 label. Stop on a wrong
voltage, dropped samples or a missing level. Power off before correcting leads.

## 3. Wire the bench

**15 minutes · Finish with the fixed probes in place and ten files on COM9.**

### 3A. Fit the fixed wiring

1. [ ] Turn off the board.
2. [ ] Disconnect all USB power.
3. [ ] Remove the temporary D0 test connection.
4. [ ] Find pin 1 again. Pin 2 is across from it. Odd pins share pin 1's row.
5. [ ] Fit each connection below in order.

GP numbers are signal names. The Pico pin column counts physical legs.
The header column counts physical pins on the DE10. Use a breadboard
to share ground. Use short leads. Keep SCK and CS away from the data wires.

| From | To | Pico pin number | Header pin number | Why |
|---|---|---:|---:|---|
| Pico GND | Board GND | 23 | 12 | Common reference |
| Pico GND | Board GND | 28 | 30 | Second ground return |
| Analyzer GND | Common ground | — | 30 | Reference for every probe |
| Pico GP17 | GPIO[0] | 22 | 1 | CS selects the chip |
| Pico GP18 | GPIO[1] | 24 | 2 | SCK clocks each bit |
| Pico GP19 | GPIO[2] | 25 | 3 | MOSI carries commands |
| GPIO[3] | Pico GP16 | 21 | 4 | MISO carries replies |
| GPIO[10] | Analyzer D0 | — | 13 | Chip pad 0 |
| GPIO[11] | Analyzer D1 | — | 14 | Chip pad 1 |
| GPIO[12] | Analyzer D2 | — | 15 | Chip pad 2 |
| GPIO[13] | Analyzer D3 | — | 16 | Chip pad 3 |
| GPIO[14] | Analyzer D4 | — | 17 | Chip pad 4, UART |
| GPIO[15] | Analyzer D5 | — | 18 | Chip pad 5 |
| Pico GP2 | Analyzer D6 only | 4 | — | Independent Pico UART |
| Analyzer D7 | Leave free | — | — | Keep channel enabled |
| Board 3.3 V | GPIO[14] through 10 kΩ | — | 29 to 17 | UART idles high |

**If this fails** — Check for reversed header numbering or a GP number
mistaken for a physical pin. Stop until every wire agrees. Leave the USB
breakout off. No load, peripheral or second transmitter goes on these pads.

### 3B. Start the evidence folder

1. [ ] Open **PowerShell A** at the repository root.
2. [ ] Set the approved folder in the first line. This is the only image selection.
3. [ ] Run these lines one at a time in **PowerShell A**.

```powershell
$Images = 'C:\January\approved'
$E = "$HOME\January-$(Get-Date -Format yyyyMMdd-HHmmss)"
mkdir $E
Start-Transcript "$E\bench.txt"
git rev-parse HEAD
Get-ChildItem $Images -Recurse -Filter *.sof | Get-FileHash
cd flow/fpga/de10_standard/captures
$env:PYTHONPATH = (Resolve-Path ../../../../sw).Path + ";" + (Resolve-Path ../../../../sw/board).Path
py stage.py "$E/pico"
$E
```

**Good** — You see a commit SHA, a SHA-256 per image and a full folder
path ending in a timestamp. Keep that path. The staging command is quiet.

**If this fails** — Check the starting directory and image folder. Stop if
an expected file is missing or staging prints a traceback.

### 3C. Give the checker its own window

1. [ ] Open **PowerShell B** at the same repository root.
2. [ ] Run the first two lines below in **PowerShell B**.
3. [ ] Paste the full path printed by A when asked. Leave off the quotes.
4. [ ] Run the last line.

```powershell
cd flow/fpga/de10_standard/captures
$E = Read-Host 'Evidence folder'
Test-Path "$E/pico/jan_vectors"
```

**Good** — B prints `True`. Keep B for checking files. A will show the Pico prompt.

**If this fails** — A pasted quote or a different timestamp can point B
at the wrong folder. Stop until B prints `True`.

### 3D. Copy to the Pico

1. [ ] Set every board switch down.
2. [ ] Power the board from its supply.
3. [ ] Connect the analyzer to USB.
4. [ ] Connect the Pico by its data cable.
5. [ ] Confirm **COM9** in Windows Device Manager.
6. [ ] Close other serial monitors.
7. [ ] Run each line in **PowerShell A**. Stop at the first copy error.

```powershell
Push-Location "$E/pico"
py -m mpremote connect COM9 cp -r mimic :
py -m mpremote connect COM9 cp -r jan_vectors :
py -m mpremote connect COM9 cp january.py pico_fpga.py programs.py selftest.py store_demo.py witness.py usb_demo.py :
py -m mpremote connect COM9 ls :jan_vectors
Pop-Location
```

**Good** — Ten files appear, one per part 8 ID, such as `aud.txt` and `dual.txt`.

**If this fails** — Check for a busy COM9 or a charge-only cable. Stop on
any copy error or fewer than ten files. Return to the captures folder with
`Pop-Location` in A if still in the staging folder.

## 4. Load the 24 MHz image

**10 minutes · Finish with a running FPGA, three matching IDs and two passing tests.**

### 4A. Program the FPGA

1. [ ] Connect the USB-Blaster to the programming port.
2. [ ] Open **Quartus → Tools → Programmer**.
3. [ ] Select USB-Blaster under **Hardware Setup**.
4. [ ] Click **Auto Detect**.
5. [ ] Select **5CSXFC6D6** in the chain.
6. [ ] Click **Change File**.
7. [ ] Choose `24/de10_mimic.sof` under the approved folder.
8. [ ] Tick **Program/Configure**.
9. [ ] Click **Start**.
10. [ ] Wait for **100%**.
11. [ ] Press and release **KEY0**.

**Good** — LEDR0 stays on. LEDR1 blinks. LEDR2 goes off during reset
and comes back on after release.

**If this fails** — Check the USB-Blaster chain and the image's timing report.
Stop if programming or any light is wrong. **Reload after every power cycle.**

### 4B. Read the identity

1. [ ] In **PowerShell A**, run `py -m mpremote connect COM9 repl`.
2. [ ] Press Enter to see `>>>`. This is the **Pico prompt**.
3. [ ] Enter each line below at the **Pico prompt**.

```python
import pico_fpga, selftest, store_demo, january, usb_demo
from mimic import regs as R
h = pico_fpga.connect(clk_hz=24000000)
print([hex(h.bus.read(R.ID)) for i in range(3)])
```

**Good** — `['0x4d494d43', '0x4d494d43', '0x4d494d43']`.

**If this fails** — For no prompt, check COM9. For bad IDs, power down
and check both grounds and the SPI leads. Stop until all three match.

### 4C. Test the chip

1. [ ] At the **Pico prompt**, enter `print(selftest.run(h))`.
2. [ ] Check for `8 bytes, all correct` followed by `True`.

**If this fails** — Check the loaded clock and the separation of CS/SCK
from data. Stop. Never move a live wire.

### 4D. Test the memory

**This test erases both memory banks. Use only the disposable test setup.**

1. [ ] At the **Pico prompt**, enter `print(store_demo.run(h))`.
2. [ ] Check for five lines ending in `correct`.
3. [ ] Look for the final `True`.
4. [ ] Copy the Pico output separately into a text file under the evidence folder.

**Good** — The five checks are memory, streams, look-up, pages and upper half.
PowerShell's transcript may miss Pico text.

**If this fails** — A stale Pico library or wrong image can cause a mismatch.
Keep the output. Stop on any missing check or a false result.

## 5. UART

**10 minutes · Finish with the first verified file, `uart.sr`, and its SHA-256.**

### 5A. Arm the analyzer

A trigger tells PulseView which change to wait for. A falling edge (↓)
goes from high to low. A rising edge (↑) goes from low to high.
Pretrigger keeps a little of the quiet time before that change.

1. [ ] Press and release KEY0.
2. [ ] In **PulseView**, reselect the analyzer if it was unplugged.
3. [ ] Check all eight channels in order at 24 MHz with no decimation.
4. [ ] Set **4 M samples**.
5. [ ] Set **10% pretrigger** in the device settings.
6. [ ] Clear any old triggers.
7. [ ] Click the **D4** channel label.
8. [ ] Choose the **falling edge** symbol.
9. [ ] Click **Run**. This arms the analyzer.

**Good** — PulseView waits for D4 to go low. The Pico has not sent anything yet.

**If this fails** — Check the selected device and D4's idle pull-up.
Stop if pretrigger is unavailable or the recording finishes before you send.

### 5B. Send and save

1. [ ] At the **Pico prompt**, enter `print(selftest.run(h))` once.
2. [ ] Check for eight correct bytes and `True`.
3. [ ] In **PulseView**, wait for the recording to finish.
4. [ ] Zoom in on the first transition on D4.
5. [ ] Choose **File → Save As**.
6. [ ] Save a native single-device sigrok session as `uart.sr` in the folder printed by A.

**Good** — D4 starts high and shows short bursts. Keep all eight channels,
including unused ones. Save the original recording, never a screenshot or CSV alone.

**If this fails** — Check D4 on header 17 and the falling trigger.
Keep any partial trace. Stop on a bad self-test or dropped samples.

### 5C. Read the result

1. [ ] In **PowerShell B**, run these lines separately.

```powershell
py check.py uart "$E/uart.sr" | Tee-Object -Append "$E/checks.txt"
$LASTEXITCODE
```

**Good** — `PASS uart.sr … 8N1 00 ff 55 aa 4d 69 6d 63`, then `0`.
The dots stand for the SHA-256. The checker expects 750000 baud,
eight data bits, no parity and one stop bit. Keep `uart.sr.sha256` beside the file.

**If this fails** — Check channel order and the 24 MHz image. Keep the original.
Repeat 5A–5B once using `uart-2.sr`. In B change only the filename in
5C to `uart-2.sr`. Stop until the Pico and checker both pass.

## 6. USB

**20 minutes · Finish with a low-speed reply time or an OPEN row, and the USB fixture removed.**

**No USB parts?** Mark `usb` OPEN. Leave the fixed wiring alone. Go to part 7.

### 6A. Add the low-speed fixture

1. [ ] In A, leave the Pico prompt with **Ctrl+]**.
2. [ ] Switch off the board.
3. [ ] Disconnect all USB power.
4. [ ] Insulate the breakout's red **VBUS (5 V)** wire. Never connect it to the FPGA.
5. [ ] Fit only the additions in the middle column. Leave the breakout unplugged.

| Signal | Add before `usb` with power off | Take off after `usb` with power off |
|---|---|---|
| Ground | Breakout GND to common GND at header 30 | Breakout ground only |
| D+ | Header 15, GPIO[12], D2 through 33 Ω to breakout D+ | D+ jumper and 33 Ω. Keep D2. |
| D− | Header 16, GPIO[13], D3 through 33 Ω to breakout D− | D− jumper and 33 Ω. Keep D3. |
| Low-speed pull-up | Breakout D− through 1.5 kΩ to 3.3 V at header 29 | Entire 1.5 kΩ branch. Keep the 10 kΩ UART pull-up. |
| VBUS | Leave disconnected and insulated | Remove the insulated breakout |

**If this fails** — Check the D+ and D− labels and meter the unpowered wiring
for shorts. Stop if VBUS isolation is uncertain. Remove the fixture before continuing.

### 6B. Prepare the device

1. [ ] Restore board power with the breakout still unplugged.
2. [ ] Reconnect the analyzer.
3. [ ] Reconnect the Pico.
4. [ ] Reconnect the USB-Blaster.
5. [ ] Repeat 4A–4D at 24 MHz. The Pico needs a fresh prompt and imports.
6. [ ] Press and release KEY0.
7. [ ] At the **Pico prompt**, enter `usb_demo.run(h)`.
8. [ ] Wait for `waiting for the computer`.

**If this fails** — Check the reloaded image and Pico imports.
Stop on a failed part 4 test. Otherwise leave the breakout unplugged,
record the problem and go to 6E.

### 6C. Capture the reply

1. [ ] In **PulseView**, keep all eight channels at 24 MHz and 10% pretrigger.
2. [ ] Change the length to **12 M samples** (500 ms).
3. [ ] Clear the D4 trigger.
4. [ ] Select **D2 rising ↑**.
5. [ ] Click **Run**.
6. [ ] Only now plug the breakout into the powered USB hub.
7. [ ] Wait for the recording to finish.
8. [ ] Unplug the breakout **before** interrupting the Pico.
9. [ ] At the **Pico prompt**, press **Ctrl+C**.
10. [ ] In **PulseView**, save `usb.sr` in the same evidence folder.

**Good** — D2 and D3 show bursts. The Pico returns to `>>>` after interruption.

**If this fails** — Unplug the breakout before Ctrl+C even on a timeout.
Check D2 rising and the D− pull-up. Save any trace. Stop on dropped samples.
For a missed trigger, go to 6E before changing wires.

### 6D. Measure the gap

1. [ ] In **PowerShell B**, run each line.

```powershell
py check.py usb "$E/usb.sr" | Tee-Object -Append "$E/checks.txt"
$LASTEXITCODE
```

**Good** — For example, `PASS usb.sr … 1 ACK, max 50/16 = 3.125 bits`, then `0`.
The host sends SETUP and DATA0. The device acknowledges them with ACK.
The checker measures from DATA0's end to ACK's start. Accept **32–104 samples**
inclusive. Flag readings within one sample of either limit for faster confirmation.

**If this fails** — Look for a clipped exchange or a late ACK. Keep the failure.
Retry once from 6B with `usb-2.sr` if safe. Change only the filename in B.
Continue to removal even if the retry fails.

### 6E. Restore the fixed map

1. [ ] Confirm the breakout is unplugged.
2. [ ] Leave the Pico prompt with **Ctrl+]**.
3. [ ] Switch off the board.
4. [ ] Disconnect all USB power.
5. [ ] Remove every item in the last column of the USB table.
6. [ ] Compare the remaining wiring to part 3A.

**If this fails** — Look for a leftover 1.5 kΩ resistor or a displaced probe.
Stop until the fixed map is restored.

## 7. Load the 40 MHz image

**10 minutes · Finish with the 40 MHz image running and all tests passed again.**

### 7A. Change clocks

1. [ ] Confirm the USB fixture is absent.
2. [ ] If you skipped USB, leave the Pico prompt with **Ctrl+]**.
3. [ ] Restore board power if needed.
4. [ ] Reconnect the USB-Blaster if needed.
5. [ ] Reconnect the Pico if needed.
6. [ ] Reconnect the analyzer if needed.
7. [ ] Repeat 4A with **`40/de10_mimic.sof`** from the approved folder.
8. [ ] Confirm 100% and the same three LED checks.

**If this fails** — Both image files have the same name. Check the **40** folder
and the programming chain. Stop if the image or lights are wrong.

### 7B. Check the new clock

1. [ ] In **PowerShell A**, run `py -m mpremote connect COM9 repl`.
2. [ ] At the **Pico prompt**, enter each line.

```python
import pico_fpga, selftest, store_demo, january
from mimic import regs as R
h = pico_fpga.connect(clk_hz=40000000)
print([hex(h.bus.read(R.ID)) for i in range(3)])
```

3. [ ] Verify three copies of `0x4d494d43`.
4. [ ] Repeat 4C for the self-test.
5. [ ] Repeat 4D for the store test. It erases both banks again.

**Good** — Eight correct bytes, five correct memory checks and two `True` results.

**If this fails** — Check the value `40000000` and both ground leads.
Stop on any mismatch. Keep the analyzer at **24 MHz**.

## 8. The ten captures

**49 minutes · Finish with ten recorded outcomes. No USB breakout is needed.**

### 8A. Set PulseView once

1. [ ] In **PulseView**, select the analyzer again if necessary.
2. [ ] Check that all eight channels remain in order.
3. [ ] Restore **4 M samples** at **24 MHz**.
4. [ ] Keep 10% pretrigger and no decimation.

**If this fails** — A reconnect may have restored defaults. Check the
device and sample rate. Stop if either is wrong.

### 8B. Use this sequence for every row

The first row is worked out below. For later rows use the exact Pico line
in the table. The **ID** is also the filename before `.sr`.

1. [ ] Press and release **KEY0** before each run.
2. [ ] At the **Pico prompt**, enter the row's load line, for example `go = january.load("aud")`.
3. [ ] Wait for `>>>`. No other output is normal.

**If this fails** — Check the spelling and the corresponding file in
`jan_vectors`. Never call an old `go` after a failed load. Mark the row
OPEN if no file was captured. Stop if the SPI link has failed.

4. [ ] In **PulseView**, clear the previous trigger.
5. [ ] Choose the row's channel and edge.
6. [ ] Click **Run**.
7. [ ] At the **Pico prompt**, enter `go()` exactly once.
8. [ ] Wait for the recording to finish.
9. [ ] In **PulseView**, save the native session in the evidence folder, for example `aud.sr`.

**If this fails** — Check trigger direction and whether you armed before
`go()`. Keep any partial file. Reset before a retry. Stop on dropped samples.

10. [ ] In **PowerShell B**, set the row ID in the first line.
11. [ ] Run the check below in **PowerShell B**.

```powershell
$id = 'aud'
py check.py $id "$E/$id.sr" | Tee-Object -Append "$E/checks.txt"
$LASTEXITCODE
```

12. [ ] Record the result beside the ID before starting the next row.

**Good** — For example, `PASS aud.sr … 600 samples between first and last checked edges`,
then `0`. The count varies by program. The checker compares the first burst
with saved edge intervals. It does not certify the whole protocol.

**If this fails** — Check the idle level and channel order. Keep the first
file. Repeat 8B once, saving as `aud-2.sr` for the example. Keep the same
ID. In **PowerShell B**, use the following for a second file.

```powershell
py check.py $id "$E/$id-2.sr" | Tee-Object -Append "$E/checks.txt"
$LASTEXITCODE
```

**Good** — `PASS aud-2.sr …` and `0`. The original failure still counts.

**If this fails** — Record the second result. Go to the next ID if the
part 7 checks still hold. Stop on a bad link or unsafe wiring.

### 8C. First four rows · 25 minutes

Use [8B](#8b-use-this-sequence-for-every-row) once per row. The signal names follow the channel order shown.

| Run | Minutes | Pico prompt | PulseView trigger | What to look for |
|---|---:|---|---|---|
| 3. aud | 5 | `go = january.load("aud")` | D4 ↓ | D0–5 data 0–3, clock, sync. 1 MHz branch 0x12345678. |
| 4. tdm | 5 | `go = january.load("tdm")` | D2 ↑ | D0–2 data, clock, frame. 1 MHz slots 123 and 456. |
| 5. flexray | 5 | `go = january.load("flexray")` | D0 ↓ | D0–1 TX and enable. 2.5 Mbit/s header. |
| 6. dual | 10 | `go = january.load("dual")` | D0 ↑ | D0–3 DATA, CLK, LOAD, LDAC. D4 board TX. D6 Pico TX. |

1. [ ] Record `aud.sr` using 8B.
2. [ ] Record `tdm.sr` using 8B.
3. [ ] Record `flexray.sr` using 8B.
4. [ ] Record `dual.sr` using 8B.

**Good for dual** — The TLC5620 burst overlaps the board UART.
The same unmodified PIO program runs on the board and Pico.
Both UARTs send hex 55 at 500000 baud. Look for `8N1 55 / Pico 8N1 55`.
They need not start together.

**If this fails** — Check D6 on Pico physical pin 4 and D4 on header 17.
Never connect the two transmitters together. Use the 8B retry rule.

> **USEFUL STOP — after dual.** You have attempted the analyzer proof,
> the available USB test, three senders and the side-by-side run.
> Leave the last six OPEN if time is short. Go straight to [Archive](#9-archive).
> Reserve six minutes even if an earlier row failed.

### 8D. Last six rows · 24 minutes

Use [8B](#8b-use-this-sequence-for-every-row) once per row.

| Run | Minutes | Pico prompt | PulseView trigger | What to look for |
|---|---:|---|---|---|
| 7. xy | 4 | `go = january.load("xy")` | D0 ↑ | D0–3 clock, sync, X, Y. 1 MHz, 123 and 456. |
| 8. nec | 4 | `go = january.load("nec")` | D0 ↓ | D0 envelope. Address 1, command 2. |
| 9. microwire | 4 | `go = january.load("microwire")` | D2 ↑ | D0–2 DI, SK, CS. Nine-bit request 0x155 only. |
| 10. miller | 4 | `go = january.load("miller")` | D0 ↓ | D0 TX. 1 Mbit/s, hex 00 55. |
| 11. tlc | 4 | `go = january.load("tlc")` | D0 ↑ | D0–3 as in dual. Channel 2, code 90. |
| 12. caliper | 4 | `go = january.load("caliper")` | D0 ↑ | D0–1 data and clock. Values 123 and 456. |

1. [ ] Record `xy.sr` using 8B.
2. [ ] Record `nec.sr` using 8B.
3. [ ] Record `microwire.sr` using 8B.
4. [ ] Record `miller.sr` using 8B.
5. [ ] Record `tlc.sr` using 8B.
6. [ ] Record `caliper.sr` using 8B.

**If this fails** — Check for the previous row's trigger or a clipped burst.
Use the 8B retry rule. Never drop a failed row.

## 9. Archive

**6 minutes · Finish with all twelve outcomes and a second copy of the evidence.**

### 9A. Close the bench safely

1. [ ] Unplug the USB breakout if present.
2. [ ] If the USB demo is running, press **Ctrl+C** in A.
3. [ ] Save any remaining Pico output separately under the evidence folder.
4. [ ] Leave the Pico prompt with **Ctrl+]** if connected.
5. [ ] In **PowerShell A**, run `Stop-Transcript` if the transcript started.
6. [ ] Turn off the board.
7. [ ] Disconnect USB power before touching any leads.

**Good** — A reports that the transcript stopped. The boards are off.

**If this fails** — A closed terminal may have ended the transcript already.
Keep the available logs. Continue to the report even after a failed test.

### 9B. Account for every file

If you stopped before creating the evidence folder, keep the twelve OPEN
rows and the reason in your notes. Skip the commands below.

1. [ ] In **PowerShell B**, run each line.

```powershell
py check.py all "$E" | Tee-Object -Append "$E/report.txt"
$LASTEXITCODE
```

**Good** — Twelve first attempts appear, plus any retries. A fully passing
session ends in `0`. A failure or missing first file gives `1`.
For example, `OPEN usb` is expected without the breakout.
A successful retry never removes the original FAIL.

**If this fails** — Check the folder path and filenames. A changed hash
means the original file may have been overwritten. Keep both the file and
the existing hash. Record the problem. Continue to backup.

2. [ ] Compare the report with the twelve IDs at the top of this page.
3. [ ] Add reasons for every FAIL and OPEN to your notes.
4. [ ] Include any Pico failure even when the analyzer file passed.
5. [ ] Reopen the saved sessions in **PulseView**.
6. [ ] Check for a matching `.sr.sha256` beside each raw `.sr`.
7. [ ] Copy the entire evidence folder to the second disk.
8. [ ] Open the copied report from that disk.

**If this fails** — Check disk space and the destination path. Keep the
originals. Stop before the optional demo until the backup opens.

**Measurement limit** — This analyzer sees logic levels only. Do not claim
analog margins, full-speed USB timing or 10 Mbit Ethernet timing from
these traces. The optional demo tests behavior only.

## 10. Optional keyboard

**60 extra minutes · Finish with a logged keyboard handoff, a key count and a reset check.**

On any keyboard failure, skip to [shutdown](#10e-shut-down).

### 10A. Change the fixture

**Use an isolated direct Ethernet link only. Never use a shared network.**
A packet can type into the focused window. Keep the USB plug out during
configuration. Keep VBUS insulated. No soldering.

1. [ ] Close sensitive applications.
2. [ ] Set the Windows keyboard layout to English (US).
3. [ ] Verify all power is off.
4. [ ] Remove the analyzer.
5. [ ] Remove the 10 kΩ UART pull-up.
6. [ ] Fit the [keyboard wiring](../flow/fpga/de10_standard/net_keyboard/README.md#wiring).
7. [ ] Check the reversed USB polarity for this fixture. Header 15 is D−. Header 16 is D+.
8. [ ] Check that the 1.5 kΩ pull-up now goes to D+.
9. [ ] Set all switches down.
10. [ ] Power the board with both data plugs out.
11. [ ] Measure header 29 relative to ground. Expect 3.3 V.
12. [ ] Measure header 19 relative to ground. Expect about 1 V.
13. [ ] Measure header 16 relative to ground. Expect 3.3 V.

**If this fails** — Check the resistor values and USB polarity. Stop if
header 19 exceeds 1.3 V or any reading is wrong. Power down before changes.

### 10B. Load the keyboard

1. [ ] Reconnect the programming cable.
2. [ ] Reconnect the Pico.
3. [ ] Repeat 4A with the approved **`keyboard/net_keyboard.sof`** at 48 MHz.
4. [ ] Check lights 0, 2 and 9 are on and light 1 blinks.
5. [ ] Connect the isolated Ethernet cable.
6. [ ] Wait for a 10 Mbit/s link and a Windows address starting with `169.254.`.

**If this fails** — Check the selected image and adapter speed. Allow one
minute for the address. Stop if there is no link.

### 10C. Start both ends

1. [ ] In **PowerShell A** from captures, run these lines.

```powershell
cd ../net_keyboard
py -m mpremote connect COM9 cp pico/resident.py pico/resident_image.py pico/net_keyboard.py :
```

**Good** — All three files copy without errors. Keep the January Pico library.

**If this fails** — Check COM9 and close any old Pico prompt. Stop on a copy error.

2. [ ] In **PowerShell B** from captures, run these lines.

```powershell
cd ../net_keyboard
py pc/type_over_ethernet.py
```

**Good** — B prints `Ethernet from 169.254.…` and starts sending empty reports.

**If this fails** — Check the isolated adapter and its address.
Stop if the sender picks another network.

3. [ ] In **PowerShell A**, run the Pico side.

```powershell
py -m mpremote connect COM9 exec "import net_keyboard; net_keyboard.run()"
```

4. [ ] Wait for `2 of 3: USB` and `plug in the USB plug now`.
5. [ ] Connect the keyboard USB plug only now.
6. [ ] Record the changeover time printed at `3 of 3`.

**Good** — The changeover is **under 28 ms**. Windows keeps the HID keyboard.

**If this fails** — Check the Ethernet receiver if stuck at 1 of 3.
Check USB polarity if stuck at 2 of 3. Save the log. Stop on a slow
handoff or a Windows disconnect. Power off before moving leads.

### 10D. Prove the Pico is no longer needed

1. [ ] Raise SW8.
2. [ ] Check that light 8 comes on.
3. [ ] Unplug the Pico USB cable. Leave its signal wires in place until power is off.
4. [ ] Press Enter in **PowerShell B** at the sender's prompt.
5. [ ] Enter `/count 10` at that same sender prompt.
6. [ ] Leave the keyboard untouched for about 25 seconds.
7. [ ] Save the count output.

**Good** — `10 lines of 50 digits: 10 right, 0 not`. All 500 keys arrive once.

**If this fails** — Check SW8 and window focus. Stop on an incorrect count.
Keep the failed output.

8. [ ] Open a blank Notepad window.
9. [ ] At the sender prompt in B, submit `Hi 1`.
10. [ ] Focus Notepad within five seconds.
11. [ ] Verify the exact text `Hi 1`.
12. [ ] Press and release KEY0.
13. [ ] Send the same line again from B.
14. [ ] Return focus to Notepad.

**Good** — Windows removes the keyboard after reset. No second line appears.

**If this fails** — Check window focus and the reset button. Mark the demo
FAIL. See the [keyboard troubleshooting table](../flow/fpga/de10_standard/net_keyboard/README.md#when-something-does-not-work).

### 10E. Shut down

1. [ ] Save the demo outcome and both windows' output even on failure.
2. [ ] Unplug the keyboard USB plug.
3. [ ] Disconnect Ethernet.
4. [ ] Power off before removing wires.
5. [ ] Back up the new notes with the other evidence.

**If this fails** — Keep the original logs if the second disk is full.
Leave all power off.
