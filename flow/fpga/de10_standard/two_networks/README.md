# Two networks at once, then no host

*For the bench, about an hour. Needs what [the board's page](../README.md)
lists for its steps 3 and 5.*

A laptop sends a line of text into the chip's Ethernet cable. The chip
checks each packet and hands the text back to the laptop as a USB device.
Then the Pico that loaded the chip is unplugged, and it goes on. The whole
loop then runs on the chip's four state machines alone.

**Status: rehearsed in simulation, not yet run on a board.** "What was
tried", at the end, says what that covers.

The text goes in on Ethernet and out on USB. It cannot be typed the other
way round: in USB the computer asks and the device answers.

The chip in this build is [version E1](../../../../experiments/design3/README.md),
unchanged. The board adds two things around it, both in
[`two_networks.v`](two_networks.v):

- **Link pulses.** An Ethernet port wants a short pulse every 16 ms or it
  calls the cable dead. All four machines are busy, so the board sends the
  pulses. In a product the Ethernet line chip does that.
- **A cut.** `SW8` up disconnects the Pico's four wires inside the FPGA, so
  that a wire left hanging cannot select the chip.

## Wiring

Everything is 3.3 V. **Header pin 11 is 5 V: nothing goes there.** The USB
plug's red wire (5 V) stays open.

| Header pin | FPGA | Goes to |
| --- | --- | --- |
| 1 | `GPIO[0]` | Pico GP17 (chip select) |
| 2 | `GPIO[1]` | Pico GP18 (clock) |
| 3 | `GPIO[2]` | Pico GP19 (data to the chip) |
| 4 | `GPIO[3]` | Pico GP16 (data from the chip) |
| 15 | `GPIO[12]` | 33 Ω, then the USB plug's D− |
| 16 | `GPIO[13]` | 33 Ω, then the USB plug's D+. Also 1.5 kΩ from D+ to pin 29 |
| 17 | `GPIO[14]` | 47 Ω, then terminal 1 of the Ethernet socket |
| 18 | `GPIO[15]` | 47 Ω, then terminal 2 |
| 19 | `GPIO[16]` | 330 Ω, then terminal 3 |

- **Ethernet input:** 100 Ω between terminals 3 and 6. At terminal 6,
  2.2 kΩ to pin 29, 1 kΩ to ground and 100 nF to ground.
- **Pin 29 is 3.3 V, from the board.** It feeds the 1.5 kΩ and the 2.2 kΩ,
  so both stay powered without the Pico.
- **Grounds:** pin 12 to the Pico, pin 30 to the USB plug and the Ethernet
  input. The USB plug's ground stays when the Pico goes.

## Steps

Every command is for a terminal in this directory. `py -m mpremote` talks
to the Pico, `py` runs on the laptop.

1. **Measure**, with the board on and the Ethernet cable and USB plug out.
   Pin 29: 3.3 V. Pin 19: about 1.0 V. If pin 19 is above 1.3 V, a
   resistor is wrong. Pin 16: 3.3 V.

2. **Build and load.** Open `two_networks.qpf` in Quartus Prime Lite and
   start the compilation. In the Timing Analyzer's summary no setup or
   hold slack may be negative, at any corner. Load
   `output_files/two_networks.sof` with the Programmer. All switches down.
   Lights 0, 2 and 9 are on, light 1 blinks.

3. **Ethernet cable in.** The port's light comes on, and Windows shows a
   connection at 10 Mbit/s. Give it a minute to choose its own address
   (169.254 and two more numbers).

4. **Copy the loader to the Pico.**

   ```
   py -m mpremote cp -r pico/mimic :
   py -m mpremote cp pico/pico_fpga.py pico/resident.py pico/resident_image.py pico/two_networks.py :
   ```

   This replaces the `mimic` library on the Pico. Copy the usual one back
   before you use another build of the chip.

5. **Start the laptop's side**, in its own window:

   ```
   py -m pip install pyusb libusb-package
   py pc/two_networks.py
   ```
   ```
   Ethernet from 169.254.41.37
   sending greetings on Ethernet and waiting for the USB device
   ```

6. **Start the Pico's side**, in a second window:

   ```
   py -m mpremote exec "import two_networks; two_networks.run()"
   ```
   ```
   1 of 3: waiting for a packet from the laptop
   learned from 169.254.41.37 to 169.254.255.255, after 0 other and 0 damaged frames
   2 of 3: USB
   plug in the USB plug now
   ```

7. **USB plug in.** The Pico prints the laptop's requests. The first time,
   Windows may take a minute to find its own driver. Then both sides go on
   by themselves, and the Pico ends with

   ```
   3 of 3: the chip is on its own, as USB device 24 (loaded in 1.2 s)
   put SW8 up, then unplug the Pico
   ```

8. **`SW8` up**, light 8 comes on. **Unplug the Pico's USB cable**, then
   pull its four signal wires off the header. Press Enter in the laptop's
   window:

   ```
   Two packets with a wrong mark and a wrong port were refused. A right one came back.
   Type a line and press Enter, or /500 for a count. Ctrl-Z and Enter ends.
   ```

9. **Type.** Each line of text goes out seven letters at a time, and light
   3 flickers:

   ```
      Ethernet > hello f   USB < hello f  1.4 ms
      Ethernet > rom Mim   USB < rom Mim  1.2 ms
   ```

10. **Count.** Type `/500`. The three lines at the end are the result. Copy
    them down as they are:

    ```
    500 messages: 500 came back on USB with the same bytes, 0 never did
    sent again: 0. Wrong bytes: 0
    Ethernet to USB: 1.3 ms typical, 2.9 ms at most
    ```

11. **Show that it is the chip.** Press and release `KEY0`, which stops it.
    Type a line: `nothing came back`. Only the Pico can start it again
    (`SW8` down, wires back, USB plug out, from step 5).

The times and addresses above are examples. Do not close the laptop's
program between steps 7 and 11: nobody is left to set the USB side up
again.

## When something does not work

| What you see | Look at |
| --- | --- |
| No light at the Ethernet port | Terminals 1 and 2, light 9. Another cable. The port must allow 10 Mbit/s |
| `none yet. Is the cable in?` | Wait a minute. Or give the address: `py pc/two_networks.py --ip` and the number `ipconfig` shows |
| The Pico stays at `1 of 3`, no frames counted | Terminals 3 and 6, the voltage at pin 19 |
| The same, with damaged frames counted | Shorter wires at pin 19, the 100 Ω, the resting voltage |
| The same, with other frames counted | The laptop sends on another adapter: `--ip` |
| `the chip does not answer` | `SW8` down, the four Pico wires, the ground at pin 12 |
| Windows says "device not recognised" | D+ and D− swapped, the 1.5 kΩ. Another port. Start again from step 5 |
| Requests come, but the laptop's program does not go on | In the Device Manager the device should have the driver WinUSB. If not: [Zadig](https://zadig.akeo.ie), product 1209:0002, WinUSB |
| `passed nothing` in step 8 | `SW8` went up after the wires came off. Start again from step 5 |
| Many `sent again` | Write the count down. A few are expected if other programs use that port |

If USB fails altogether, steps 3 to 6 still show Ethernet coming in. If
Ethernet fails, the board's page has a USB demonstration that needs none.

## What the chip checks

A packet is passed on only if its Ethernet checksum, IP header and header
checksum, both addresses, both ports, the UDP checksum and a mark of ten
bytes are all right. The addresses come from the laptop's first packet
(step 6), so the chip then answers to that laptop and no other. On USB it
repeats a report until the laptop has acknowledged it.

One limit, found in the rehearsal: a message that arrives within
60 µs of another 60-byte packet can be dropped. The laptop's program
sends it again after a quarter of a second and counts it.

## What was tried

All of it in simulation, with the files in this directory:

| Test | What it does |
| --- | --- |
| [`test_bench_session.py`](sim/test_bench_session.py) | The Pico's script runs steps 5 to 11 on the chip's model against a laptop that behaves like Windows: its requests in the recorded order, its other packets, the longest and shortest frames, damaged ones, lost acknowledgements. 21 messages return in order. After step 7 no register is touched. With the chip stopped nobody answers |
| the same, `-p recorder` | Every clock of that session is the same on E1's Verilog |
| [`bench_board.py`](sim/bench_board.py) | `two_networks.v` through its header pins: SPI as the Pico sends it, `SW8`, the four wires pulled low and then left open, `KEY0`, the link pulses |
| [`test_micropython.py`](sim/test_micropython.py) | The Pico's folder in MicroPython with as much memory as a Pico W has |
| [`test_resident.py`](sim/test_resident.py) | What the loader writes equals the [tested program](../../../../experiments/design3/overlap/README.md) except for the page that holds the laptop's address |
| [`test_pc.py`](sim/test_pc.py), [`test_files.py`](sim/test_files.py) | The laptop's program against pretended cables, and that these files are E1's |

To repeat it, from the repository's root:

```
python3 experiments/design3/stage.py /tmp/e1 --variant e1
MIMIC_CHIP=/tmp/e1 python3 -m pytest flow/fpga/de10_standard/two_networks/sim
MIMIC_CHIP=/tmp/e1 make -C flow/fpga/de10_standard/two_networks/sim      # half an hour
```

**Not checked:** Quartus and its timing for this build, any real wire,
Windows' choice of driver for this device, and how long the loop runs
without a fault.
