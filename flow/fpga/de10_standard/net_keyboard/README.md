# A keyboard that is typed on over Ethernet

*For the bench, about an hour. Needs what [the board's page](../README.md)
lists for its steps 3 and 5.*

A program on the laptop sends text into the chip's Ethernet cable. The chip
checks each packet and presses the keys: to the computer on its other side
it is an ordinary USB keyboard, and the text appears in whatever window is in
front. Then the Pico that loaded the chip is unplugged, and it goes on.

Both cables may go to the same laptop. With two computers it is easier to
see: type on one, watch the other.

**Status: rehearsed in simulation, not yet run on a board.** "What was
tried", at the end, says what that covers.

## How it works

A USB keyboard sends eight bytes whenever its keys change: one for Shift and
its neighbours, one unused, six for the keys that are down. The laptop's
program puts exactly these eight bytes at the end of a UDP packet. So the
chip needs to know nothing about letters. It checks the packet and hands the
eight bytes on.

- **Machine 0** receives the Ethernet packet and makes a USB packet.
- **Machine 1** checks the packet, then turns the USB packet into USB's line
  code.
- **Machine 2** sends it. **Machine 3** listens for the computer's question,
  "anything new?".

The programs are in [`resident.pio`](resident.pio), 32 pages of up to 32
instructions in the chip's own memory. The machines change pages by
themselves. On the 4 KB chip those 32 pages occupy all 1,024 words of the
lower half. Reset selects that half for the host, transmit, receive and
page loads. The demo leaves those selections alone. It assumes a fresh
reset if another program has changed `STORE_BANK` (`0x66`).

**The Pico introduces the keyboard.** When a keyboard is plugged in, the
computer asks what it is, some fifteen questions. The Pico answers those,
with other programs in the chip. Then the programs are changed while the
computer goes on asking. It asks 31 times a second and would give the
keyboard up after a few questions without an answer. The Pico waits until a
question has just been answered and changes everything before the next one,
32 ms later. The change is 11.5 ms of data on the wires.

**Every state of the keys is sent twice.** A packet says which keys are
down, not "type an a". Receiving it twice types nothing twice, and one lost
Ethernet packet loses nothing.

The board adds two things around the chip, both in
[`net_keyboard.v`](net_keyboard.v):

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

These are the wires of the board's own USB keyboard and Ethernet steps, both
at once.

## Steps

Use only an isolated direct link, never a shared network. A received packet
can type into the focused window. Close sensitive applications. Power off
before moving leads. Keep the USB plug out during configuration.

For January use the approved keyboard SOF in the selected image folder at
step 2. Require positive setup and hold slack and a 48 MHz derived clock.
With the January files already on the Pico, replace step 4 with
`py -m mpremote connect COM9 cp pico/resident.py pico/resident_image.py pico/net_keyboard.py :`.

Every command is for PowerShell in this directory. `py -m mpremote` talks to
the Pico, `py` runs on the laptop. Set the laptop's keyboard layout to
English (US), and keep it from going to sleep.

1. **Measure**, with the board on and the Ethernet cable and USB plug out.
   Pin 29: 3.3 V. Pin 19: about 1.0 V. If pin 19 is above 1.3 V, a
   resistor is wrong. Pin 16: 3.3 V.

2. **Build and load.** Open `net_keyboard.qpf` in Quartus Prime Lite and
   start the compilation. In the Timing Analyzer's summary no setup or
   hold slack may be negative, at any corner. Load
   `output_files/net_keyboard.sof` with the Programmer. All switches down.
   Lights 0, 2 and 9 are on, light 1 blinks.

3. **Ethernet cable in.** The port's light comes on, and Windows shows a
   connection at 10 Mbit/s. Give it a minute to choose its own address
   (169.254 and two more numbers).

4. **Copy the files to the Pico.** For standalone setup use a clean, dedicated Pico as the only serial device.

   ```
   py -m mpremote mkdir :mimic
   py -m mpremote mkdir :mimic/drivers
   py -m mpremote cp ../../../../sw/mimic/__init__.py ../../../../sw/mimic/isa.py ../../../../sw/mimic/regs.py ../../../../sw/mimic/program.py ../../../../sw/mimic/host.py ../../../../sw/mimic/spi.py :mimic/
   py -m mpremote cp ../../../../sw/mimic/drivers/__init__.py ../../../../sw/mimic/drivers/usb_device.py ../../../../sw/mimic/drivers/usb_reports.py :mimic/drivers/
   py -m mpremote cp ../../../../sw/board/pico_fpga.py pico/resident.py pico/resident_image.py pico/net_keyboard.py :
   ```

5. **Start the laptop's side**, in its own window:

   ```
   py pc/type_over_ethernet.py
   ```
   ```
   Ethernet from 169.254.41.37
   Sending an empty keyboard report twice a second. Start the Pico's side now.
   When the Pico says 3 of 3, press Enter here.
   ```

6. **Start the Pico's side**, in a second window:

   ```
   py -m mpremote connect COM9 exec "import net_keyboard; net_keyboard.run()"
   ```
   ```
   1 of 3: waiting for a packet from the laptop
   learned from 169.254.41.37 to 169.254.255.255, after 0 other and 0 damaged frames
   2 of 3: USB
   plug in the USB plug now
   ```

7. **USB plug in.** The Pico prints the computer's requests. Two seconds
   after the last one it goes on by itself:

   ```
   3 of 3: the chip is on its own, as USB device 31 (changed over in 20 ms, 28 allowed)
   put SW8 up, then unplug the Pico
   ```

   **Write the first number down.** Windows must not play its "device
   removed" sound now. In the Device Manager "HID Keyboard Device" stays.

8. **`SW8` up**, light 8 comes on. **Unplug the Pico's USB cable**, leave the signal wires in place until power is off.

9. **Count.** Press Enter in the laptop's window, then type `/count 10`
   and touch nothing. The chip types ten lines of digits into that window:

   ```
   10 lines of 50 digits: 10 right, 0 not
   500 keys went out on Ethernet and came in from the USB keyboard, none lost, none twice
   ```

   It takes about 25 seconds. Copy the lines down as they are. Before the
   first digit it sends two packets the chip must refuse. If it does not,
   the first line has a 9 too many.

10. **Type.** Open Notepad. In the laptop's window write a line, press
    Enter, and click into Notepad within five seconds. This is the part to
    film. With a second computer on the USB plug no click is needed.

11. **Show that it is the chip.** Press and release `KEY0`, which stops it.
    Send a line: nothing appears, and Windows says the device is gone. Only
    the Pico can start it again (`SW8` down, wires back, USB plug out, from
    step 5).

**It passes if** the switch in step 7 stays below 28 ms with the keyboard
still there, step 9 says 500 keys with none lost, and step 10 types the line
with the Pico unplugged. Keep the output also when it fails.

## When something does not work

| What you see | Look at |
| --- | --- |
| No light at the Ethernet port | Terminals 1 and 2, light 9. Another cable. The port must allow 10 Mbit/s |
| `none yet. Is the cable in?` | Wait a minute. Or give the address: `py pc/type_over_ethernet.py --ip` and the number `ipconfig` shows |
| The Pico stays at `1 of 3`, no frames counted | Terminals 3 and 6, the voltage at pin 19 |
| The same, with damaged frames counted | Shorter wires at pin 19, the 100 Ω, the resting voltage |
| The same, with other frames counted | The laptop sends on another adapter: `--ip` |
| `the chip does not answer` | `SW8` down, the four Pico wires, the ground at pin 12 |
| Windows says "device not recognised" in step 7, before `3 of 3` | D+ and D− swapped, the 1.5 kΩ. Another port. Start again from step 5 |
| The same, right after `3 of 3` | The switch was too slow or came late. Note its time, start again from step 5 |
| Nothing is typed after `3 of 3`, Windows keeps the keyboard | The window in front. `SW8` went up after the wires came off |
| Wrong letters, right digits | The keyboard layout |
| Lines that differ in step 9 | Write the count down. Another key pressed at the same time counts too |

If USB fails altogether, steps 3 to 6 still show Ethernet coming in. If
Ethernet fails, the board's page has a USB keyboard that needs none.

## Limits

- **Only the first conversation is answered.** After the switch the chip
  answers the computer's repeated question and nothing else. A program that
  asks the keyboard for its name, a computer that wakes from sleep, or
  another port would need the Pico again.
- **One sender.** A packet must have the right Ethernet, IP and UDP
  checksums, the addresses and ports of the laptop's first packet, and a
  mark of ten bytes. Nobody else on that cable can type. There is no secret
  in it: whoever copies those fields could.
- **One report at a time.** A packet that comes while the last one has not
  been collected is dropped. The laptop's program leaves 40 ms.
- **A single lost USB acknowledgement can cost a key.** The keyboard may
  still be waiting for the previous report to be accepted when the next
  key arrives.
- **About 20 characters a second**, because the computer is told to ask only
  every 32 ms. That is what gives the switch its time.

## What was tried

The results below are from #200. In its main 4 KB simulation, the keyboard answered all 121 questions
at endpoint 1. The switch took 94,563 clocks, with no question during
the switch. The script reported 20 ms of the 28 ms allowed on its scaled
clock. “3 of 3” in the log marks the last setup step of that session.

A separate run filled the upper half with 1,024 unrelated words and
restored the reset bank selections. The simulated laptop received `Hi 1`
and all 1,024 words read back unchanged. The Verilog replay includes
the writes and reads.

The header-pin test checks the signals and the text received. Its script
clock advances by 1 ms every 24 chip clocks, so its log warns that the
switch took 3,967 ms. This artificial clock cannot verify the 28 ms limit.

| Test | What it does |
| --- | --- |
| [`test_bench_session.py`](sim/test_bench_session.py) | The Pico's script runs steps 5 to 11 on the chip's model against a laptop that asks what Windows asked on December 21 and never stops asking. Text is typed between other packets, with one copy of most packets damaged and lost acknowledgements. Every question gets an answer, also around the switch |
| the same, `-p recorder` | Every clock of that session is the same on the chip's Verilog |
| [`bench_board.py`](sim/bench_board.py) | `net_keyboard.v` through its header pins: SPI as the Pico sends it, `SW8`, the four wires pulled low and then left open, `KEY0`, the link pulses |
| [`test_micropython.py`](sim/test_micropython.py) | The Pico's files in MicroPython with as much memory as a Pico W has |
| [`test_files.py`](sim/test_files.py) | The switch writes all 32 pages and fits into the gap at 1 MHz, if the Pico needs no more than 80 µs around each of its 168 transactions. That figure is an estimate |
| [`test_pc.py`](sim/test_pc.py) | The laptop's program: every printable character comes back as itself |

To repeat it, from this directory:

```
make -C ../../../../verif/replay
PYTHONPATH=../../../../verif/replay:../../../../sw python3 -m pytest -p recorder sim/test_bench_session.py
python3 -m pytest sim
make -C sim
```

**Not checked:** Quartus and its timing for this build, any real wire, how
long the switch takes on a real Pico, and what Windows does if a question
goes unanswered. In the simulation SPI runs at 6 MHz and the computer asks
more often, so that the switch takes the same share of the gap as on the
bench.
