# Second protocol pool, December 19, 2026

Planned on main at dfd00b4. The [catalogue](../../docs/protocols.md) there
has 49 wire families and 34 devices. Batch 3 at 6bf0a29 brings devices to
39. Exclude the whole [first pool](protocol-candidates-2026-12-17.md),
including its misses, and all three held-out lists
([1](../../verif/heldout/specs.tsv), [2](../../verif/heldout/specs2.tsv),
[3](../../verif/heldout/specs3.tsv)). These are our own choices.

All 25 are wire candidates. No device additions on an existing transport
are proposed. None has a dedicated decoder in the [pinned inventory](../../verif/heldout/decoders-71f4514.tsv).
Each source below was fetched and readable here. For proprietary links
where the source is code, the named implementation defines the limited
interoperability profile. It gives no assurance about unlisted timings.
Linux links use v6.12 and MAME links use mame0280.

## Selected wire trials

These 15 have bounded digital transactions with identifiable fields,
manageable rates and enough pads. Check the pins against the cited rules,
reject a damaged capture and replay the same inputs against unchanged
Verilog. Count only passes. Assume appropriate external level conversion,
pull-ups and peers. No analog or board claims.

| Family | Specification and access | Proposed digital check |
| --- | --- | --- |
| EasyScale | Read [TI TPS61165 §7.5 and EasyScale protocol](https://www.ti.com/lit/ds/symlink/tps61165.pdf) | CTRL low/high ratios, address and brightness, no ACK request |
| EasySet | Read [TI TLC5973 §8.4.2 and table of GS fields](https://www.ti.com/lit/ds/symlink/tlc5973.pdf) | Edge pairs after rate training, command, three channels and latch gap |
| HDQ | Read [TI bq27000 figure 1 and pp. 24–25](https://www.ti.com/lit/ds/symlink/bq27000.pdf) | Open-drain break and LSB-first register write with HDQ timing |
| Ultrasonic trigger and echo | Read [HC-SR04 timing diagram](https://cdn.sparkfun.com/datasheets/Sensors/Proximity/HCSR04.pdf) | Trigger a synthetic echo and measure its duration |
| CC25xx debug | Read [TI SWRU191F chapter 3](https://www.ti.com/lit/ug/swru191f/swru191f.pdf) | Two-wire debug command, data turnaround and ready response in debug mode |
| Asynchronous parallel FIFO | Read [TI SN74ALS232B description and timing](https://www.ti.com/lit/ds/symlink/sn74als232b.pdf) | Parallel loads gated by active-low full flag |
| Multiplexed parallel ADC | Read [TI ADC0808 timing and figure 7](https://www.ti.com/lit/ds/symlink/adc0808-n.pdf) | Channel latch, conversion start, EOC and enabled data read |
| IEEE 1284 compatibility | Read [Linux parport_ieee1284_write_compat](https://raw.githubusercontent.com/torvalds/linux/v6.12/drivers/parport/ieee1284_ops.c) | Busy and fault check, parallel byte setup, strobe and hold |
| HDB3 | Read [ITU-T G.703 §11 and annex A.1](https://www.itu.int/rec/dologin_pub.asp?lang=e&id=T-REC-G.703-201604-I!!PDF-E&type=items) | 2048 kbit/s, both four-zero substitutions, logic before bipolar driver |
| 64 kbit/s codirectional | Read [ITU-T G.703 §6.2.1](https://www.itu.int/rec/dologin_pub.asp?lang=e&id=T-REC-G.703-201604-I!!PDF-E&type=items) | Four units per bit, octet polarity violations before line driver |
| TI-8x link | Read [MAME TI-8x bit and byte interfaces](https://raw.githubusercontent.com/mamedev/mame/mame0280/src/devices/bus/ti8x/ti8x.cpp) | Tip/ring open-drain request and acknowledgement for each bit |
| Genesis pad | Read [Linux DB9_GENESIS_PAD](https://raw.githubusercontent.com/torvalds/linux/v6.12/drivers/input/joystick/db9.c) | Select two parallel banks of active-low inputs |
| GamePad Cobra | Read [Linux cobra_read_packet and cobra_poll](https://raw.githubusercontent.com/torvalds/linux/v6.12/drivers/input/joystick/cobra.c) | Two toggle lines, synchronization and five groups of five bits |
| Gravis GrIP | Read [Linux grip_gpp_read_packet and grip_poll](https://raw.githubusercontent.com/torvalds/linux/v6.12/drivers/input/joystick/grip.c) | Falling-clock serial GamePad Pro stream, framing and controls |
| InterAct digital | Read [Linux interact_read_packet, connect and poll](https://raw.githubusercontent.com/torvalds/linux/v6.12/drivers/input/joystick/interact.c) | Triggered rising-clock transfer with three simultaneous MSB-first lanes and HammerHead ID |

## Wire reserves

These need more work on scope, speed, pin budget or peers. Recheck
overlap before counting, especially storage encodings and controller links.

| Family | Specification and access | Question for a trial |
| --- | --- | --- |
| Coded mark inversion | Read [ITU-T G.703 annex A.3](https://www.itu.int/rec/dologin_pub.asp?lang=e&id=T-REC-G.703-201604-I!!PDF-E&type=items) | Can the chip meet an actual interface rate? |
| Matrix keypad | Read [Linux matrix keypad scan](https://raw.githubusercontent.com/torvalds/linux/v6.12/drivers/input/keyboard/matrix_keypad.c) | Column release, settling and multiple keys |
| Floppy MFM | Read [MAME mfm_w and clock fixup](https://raw.githubusercontent.com/mamedev/mame/mame0280/src/lib/formats/flopimg.cpp) | Include missing clocks in address marks |
| Commodore GCR | Read [MAME gcr5_w and checksum](https://raw.githubusercontent.com/mamedev/mame/mame0280/src/lib/formats/flopimg.cpp) | Find a track timing reference for 4-to-5 encoding |
| Saturn serial pad | Read [Linux Saturn peripheral transfers](https://raw.githubusercontent.com/torvalds/linux/v6.12/drivers/input/joystick/db9.c) | Handshaken nibble mode and peripheral ID |
| Amiga CD32 pad | Read [Linux DB9_CD32_PAD](https://raw.githubusercontent.com/torvalds/linux/v6.12/drivers/input/joystick/db9.c) | Direction change between joystick and serial modes |
| SideWinder | Read [Linux sw_read_packet](https://raw.githubusercontent.com/torvalds/linux/v6.12/drivers/input/joystick/sidewinder.c) | Distinguish ID kick and repeated frames from other gameport traffic |
| Transparent readback latch | Read [TI SN74ALS990 function table](https://www.ti.com/lit/ds/symlink/sn74als990.pdf) | Bidirectional byte bus with separate readback enable |
| Hall commutation | Read [TI DRV8306 commutation table](https://www.ti.com/lit/ds/symlink/drv8306.pdf) | Three comparator signals, legal sector ordering and reversal |
| Parallel SCSI | Read [MAME narrow SCSI bus phases](https://raw.githubusercontent.com/mamedev/mame/mame0280/src/devices/machine/nscsi_bus.cpp) | REQ/ACK and bus phases, parity may exceed available bidirectional pins |
