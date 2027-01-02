# Three tests at 48 MHz, with one wiring

**At the end, the chip as we submit it has answered 300 pings, been a USB
keyboard, and done both at once.** About two hours. Do these first. [Five real
parts](parts-evening.md) come on a second evening, the eleven [invented protocols](../verif/invented/board/README.md)
on a third, and the [long January list](january-evening.md) after that.

| Test | What it shows | So far |
| --- | --- | --- |
| 1. 300 pings | Ethernet on a real cable at 48 MHz | 300 of 300 on a trial version, 300 of 300 on this chip in simulation |
| 2. USB keyboard | Full-speed USB on a real computer | On an earlier version |
| 3. Keys over Ethernet | Ethernet in and USB out at the same time, also without the Pico | Simulation only |

Write down the first result of each test, also if it fails and a second try works.

## Before the evening

1. Build two images in Quartus, from the same commit of `main`, in
   `flow/fpga/de10_standard`. The second line runs in its folder `net_keyboard`.

   ```
   quartus_sh --flow compile de10_mimic -c de10_mimic_48
   quartus_sh --flow compile net_keyboard
   ```

2. In both timing reports, look for a 20.833 ns clock and for no negative slack.
3. Note the commit: `git rev-parse HEAD`.
4. Copy the files to the Pico, from the folder `sw`:

   ```
   py -m mpremote connect COM9 cp -r mimic :
   py -m mpremote connect COM9 cp board/eth_ping48.py board/eth48_programs.py board/eth_ping.py board/programs.py board/pico_fpga.py board/witness.py board/selftest.py board/keyboard_demo.py :
   ```

## Wire it once

Use the [table of the network keyboard](../flow/fpga/de10_standard/net_keyboard/README.md#wiring) with all power off.
It fits all three tests. Use a direct cable to the laptop, never a shared network.

With the board on, and the Ethernet cable and the USB plug out, measure against ground:

| Header pin | Should be | If not |
| --- | --- | --- |
| 29 | 3.3 V | Wrong pin |
| 19 | About 1.0 V, at most 1.3 V | One resistor is wrong. In December a 220 Ω was in place of the 2.2 kΩ, and the chip heard nothing |
| 16 | 3.3 V | The 1.5 kΩ is missing |

## 1. 300 pings

Load `output_files/de10_mimic_48.sof`, press KEY0, open the Pico's prompt with
`py -m mpremote connect COM9 repl` and enter:

```python
import eth_ping48, selftest
h = eth_ping48.connect()
print(selftest.run(h))
eth_ping48.run(h)
```

Good: `48 MHz receiver found`, `True`, `listening at 48 MHz`. Plug in the Ethernet
cable and wait for an address that starts with `169.254.`. On the laptop:

```
ping -n 5 -l 56 169.254.77.77
ping -n 300 -l 56 169.254.77.77
```

Save both windows. Stop the Pico with Ctrl-C.

## 2. The USB keyboard

Unplug the Ethernet cable. Press KEY0 and enter at the Pico's prompt:

```python
import pico_fpga, keyboard_demo
keyboard_demo.run(pico_fpga.connect(clk_hz=48000000))
```

Plug the USB into the hub when it says that it is waiting. Open an editor. Raise SW9, then
SW0 to SW4 one at a time: they type a to e. Unplug the USB before Ctrl-C.

## 3. Both at once: film this one

Load `net_keyboard/output_files/net_keyboard.sof` and follow
[parts 10B to 10E](january-evening.md#10b-load-the-keyboard) of the long list. For the film, in one take:

1. The two cables, and the Pico plugged in.
2. Type on the laptop. The text goes in over Ethernet and comes out as keys.
3. SW8 up, then unplug the Pico.
4. Type again. It still works.
5. Press KEY0. It stops, so the chip did the work.

## What to keep

The commit, both timing reports, the text of every window, photos of the wiring and the
film. Failures too.
