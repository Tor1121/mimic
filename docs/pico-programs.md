# Pico programs with measured timing

**All 56 programs produced the expected data or pin patterns in both modes.**
One result differs between the modes. At one clock per instruction, an I²C
data bit takes 33 clocks with Pico timing and 32 without. The bytes are
right in both, and the Verilog has the same extra clock.

The count is right. The pinned files contain 34 programs from pico-examples
and 22 from three other projects. We count each program declaration once,
including the two different programs called `probe` and the two tables of
instructions that other programs execute. Several programs work together
in one test. There are fewer than 56 independent protocols.

## What changed for I²C

The [original timing test](../sw/tests/test_i2c.py)
`test_start_and_stop_are_as_long_as_the_program_makes_them` runs one
instruction tick per chip clock. Count from zero at the first clock of
`write_blocking`, after the test clears its wire recording.

* **First difference, tick 7.** At address 15, `OUT NULL, 32` takes the
  output shift count past the threshold of 16. With both bits off the
  machine refills immediately and the count becomes zero. With `0x50` it
  stays at 32 until tick 8. The output enable first differs at tick 9.
  The bench sees START at tick 10 with the bits off and 11 with them on.
  This moves the transfer by one clock without changing the bit period.
* **First extra wait, tick 47.** With `0x50`, the bench sees the clock
  line SCL rise at tick 45. At tick 47, address 5 (`WAIT 1 PIN, 1`) still
  sees low through the extra input stage. It advances at 48. With the
  bits off, SCL rises at 44 and the wait succeeds on its first try at 46.
  This repeats on each data bit. The test subtracts 140 from 172 with the
  bits off and 144 from 177 with them on.

**The test first expected 32 in both modes, and failed.** Repeating the transfer
with the input stage alone (`0x10`) gave 33 clocks. With the other rules alone
(`0x40`) it gave 32. START hold and STOP setup were both ten clocks in all
four runs. The [driver](../sw/mimic/drivers/i2c.py) leaves the input
synchronisers enabled. The extra clock follows the [input timing rule](registers.md)
even when the slave releases SCL immediately. A driver calculating speed
from 32 clocks per bit would overestimate it here.

**A Pico shows the same later look.** On the owner's Pico, `WAIT PIN` went on
one clock after `WAIT GPIO` for the same edge
([readings](../verif/silicon/pio_input_age-2026-12-26.txt)). The I²C program
itself was not timed on a Pico at one clock per instruction. The test now
expects 33 there and 32 without Pico timing. No driver, model or program was
adjusted.

**At two clocks per instruction or more the modes agree.** The later look
then falls inside the same instruction. The test checks this at 2, 3 and 8.
A bus at 400 kbit/s needs a divider of 3 or more on this chip.

## What each test checks

The [fixture](../sw/tests/conftest.py) writes and reads back `PIO_COMPAT`
on each simulated chip before the peer starts. It compares the instruction
memory addresses and words across the two runs, including the HUB75 example's
own bit-plane patches. A pass covers the exchange or measurement in the last
column. For example, SD sends a complete reset command, which has no reply.
It does not transfer a data block. Video tests cover a horizontal line and
six pixels on eight output pads. They do not drive a whole display.

The source **P** means pico-examples. Test names omit the prefix `test_`.
An unmarked name is in [official examples](../sw/tests/test_official_examples.py).
**M** means [more examples](../sw/tests/test_official_examples_more.py),
**I** [I²C](../sw/tests/test_i2c.py), **T** [third-party tests](../sw/tests/test_third_party.py)
and **S** [sigrok](../sw/tests/test_sigrok.py). The 16 rows marked **new**
previously had [instruction comparisons](../verif/oracle/differential.py)
only. The other 40 already had a behavior check.

| Program | Source | Protocol or task | Off | 0x50 | Test and check |
| --- | --- | --- | --- | --- | --- |
| `addition` | P | sum | pass | pass | `addition`, integer sum |
| `apa102_mini` | P | APA102 | pass | pass | `apa102_mini`, rising-edge frames |
| `apa102_rgb555` | P | APA102 | pass | pass | `M/apa102_rgb555_frames`, rising-edge frames |
| `clocked_input` | P | clocked input | pass | pass | `clocked_input`, scripted clock and bytes |
| `differential_manchester_tx` | P | differential Manchester | pass | pass | `differential_manchester_tx_to_rx`, paired machines |
| `differential_manchester_rx` | P | differential Manchester | pass | pass | `differential_manchester_tx_to_rx`, paired machines |
| `hello` | P | GPIO | pass | pass | `hello`, driven levels |
| `hub75_row` | P | HUB75 | pass | pass | `M/hub75_row_select_and_output_enable_pulse`, row and enable times |
| `hub75_data_rgb888` | P | HUB75 | pass | pass | `M/hub75_pixel_data_with_the_bit_plane_patched_into_the_program`, pixel samples after same patch |
| `i2c` | P | I²C | pass | pass, 33 clocks a bit at divider one | `I/write_then_read_back`, I2CSlave and decode_i2c and timing test above |
| `set_scl_sda` | P | I²C START and STOP | pass | pass | `I/write_then_read_back`, I2CSlave and decode_i2c |
| `nec_receive` | P | NEC infrared | pass | pass | `M/nec_infrared_remote_through_a_demodulating_receiver`, demodulator and frame comparison |
| `nec_carrier_burst` | P | NEC infrared | pass | pass | `M/nec_infrared_remote_through_a_demodulating_receiver`, demodulator and frame comparison |
| `nec_carrier_control` | P | NEC infrared | pass | pass | `M/nec_infrared_remote_through_a_demodulating_receiver`, demodulator and frame comparison |
| `manchester_tx` | P | Manchester | pass | pass | `manchester_tx_to_rx`, paired machines |
| `manchester_rx` | P | Manchester | pass | pass | `manchester_tx_to_rx`, paired machines |
| `onewire` | P | 1-Wire | pass | pass | `M/onewire_reset_write_and_read`, scripted device |
| `blink` | P | GPIO | pass | pass | `blink`, pulse lengths |
| `pwm` | P | PWM | pass | pass | `pwm`, period and duty |
| `quadrature_encoder` | P | quadrature | pass | pass | `quadrature_encoder_beside_another_program`, scripted rotation |
| `quadrature_encoder_substep` | P | quadrature | pass | pass | `M/quadrature_encoder_substep_counts_both_ways`, scripted rotation |
| `spi_cpha0` | P | SPI | pass | pass | `spi`, loopback and edge samples |
| `spi_cpha1` | P | SPI | pass | pass | `spi`, loopback and edge samples |
| `spi_cpha0_cs` | P | SPI | pass | pass | `spi_with_chip_select`, loopback and edge samples |
| `spi_cpha1_cs` | P | SPI | pass | pass | `spi_with_chip_select`, loopback and edge samples |
| `squarewave` | P | square wave | pass | pass | `squarewave`, pulse lengths |
| `squarewave_fast` | P | square wave | pass | pass | `squarewave_variants`, pulse lengths |
| `squarewave_wrap` | P | square wave | pass | pass | `squarewave_variants`, pulse lengths |
| `st7789_lcd` | P | LCD serial | pass | pass | `st7789_lcd`, rising-edge bytes |
| `uart_rx_mini` | P | UART | pass | pass | `uart_tx_to_uart_rx`, paired machines and decode_uart |
| `uart_rx` | P | UART | pass | pass | `uart_tx_to_uart_rx`, paired machines and decode_uart |
| `uart_tx` | P | UART | pass | pass | `uart_tx_to_uart_rx`, paired machines and decode_uart |
| `ws2812` | P | WS2812 | pass | pass | `ws2812`, pulse widths |
| `ws2812_parallel` | P | WS2812 | pass | pass | `ws2812_parallel`, three pulse trains |
| `usb_edge_detector` | Pico-PIO-USB | full-speed USB | pass | pass | `T/pico_pio_usb_full_speed_packet_sent_and_received`, USB line decoder and RX |
| `usb_edge_detector_debug` | Pico-PIO-USB | full-speed USB | pass | pass | **new** `T/pico_pio_usb_full_speed_packet_sent_and_received`, USB line decoder, CRC and received bytes |
| `usb_nrzi_decoder` | Pico-PIO-USB | full-speed USB | pass | pass | `T/pico_pio_usb_full_speed_packet_sent_and_received`, USB line decoder and RX |
| `usb_nrzi_decoder_debug` | Pico-PIO-USB | full-speed USB | pass | pass | **new** `T/pico_pio_usb_full_speed_packet_sent_and_received`, USB line decoder, CRC and received bytes |
| `usb_tx_dpdm` | Pico-PIO-USB | full-speed USB | pass | pass | `T/pico_pio_usb_full_speed_packet_sent_and_received`, USB line decoder and RX |
| `usb_tx_pre_dpdm` | Pico-PIO-USB | full-speed USB | pass | pass | **new** `T/usb_pre`, SYNC, PRE PID and idle J on both wires |
| `usb_tx_dmdp` | Pico-PIO-USB | full-speed USB | pass | pass | **new** `T/pico_pio_usb_full_speed_packet_sent_and_received`, USB line decoder, CRC and received bytes |
| `usb_tx_pre_dmdp` | Pico-PIO-USB | full-speed USB | pass | pass | **new** `T/usb_pre`, SYNC, PRE PID and idle J on both wires |
| `autobaud` | debugprobe | UART baud rate | pass | pass | **new** `T/autobaud`, low times of two 8N1 frames |
| `probe` | debugprobe | SWD | pass | pass | `T/debug_probe_swd_reads_and_writes_a_target`, SwdTarget |
| `probe (probe_oen)` | debugprobe | SWD | pass | pass | **new** `T/probe_oen`, SwdTarget through active-low enable |
| `audio_i2s` | pico-extras | I2S | pass | pass | `S/i2s`, sigrok I2S |
| `audio_i2s_swapped` | pico-extras | I2S | pass | pass | **new** `S/i2s`, sigrok I2S with pins exchanged |
| `pwm_one_bit_dither` | pico-extras | PWM audio | pass | pass | **new** `T/audio_dither`, pulse lengths and period |
| `pwm_two_bit_dither` | pico-extras | PWM audio | pass | pass | **new** `T/audio_dither`, pulse lengths and period |
| `audio_spdif` | pico-extras | S/PDIF | pass | pass | `S/spdif`, sigrok S/PDIF |
| `video_24mhz_composable_default` | pico-extras | scanline | pass | pass | **new** `T/scanline`, low byte of six raw pixels |
| `video_24mhz_composable_raw1p_2cycle` | pico-extras | scanline | pass | pass | **new** `T/scanline`, low byte of six raw pixels |
| `sd_clk` | pico-extras | SD bus | pass | pass | **new** `T/sd_go_idle`, 48 bits of CMD0 on rising edges |
| `sd_cmd_or_dat` | pico-extras | SD bus | pass | pass | **new** `T/sd_go_idle`, 48 bits of CMD0 on rising edges |
| `video_htiming` | pico-extras | VGA timing | pass | pass | **new** `T/video_line`, visible pixels, porches, sync and flags |
| `video_htiming_states` | pico-extras | VGA timing | pass | pass | **new** `T/video_line`, visible pixels, porches, sync and flags |

## What the tests would catch

[Five faults](../sw/tests/pico_faults.py) changed the model in memory, one
rule per run, with the register still reading `0x50`. **Only the I²C
period test noticed one of them.** It fails when the extra input clock is
removed.

Restoring the old `IRQ WAIT` behavior, dropping the parent delay before
`EXEC`, applying the fractional divider carry early or refilling immediately
past the pull threshold each went unnoticed here. A change in the
first edge can leave every decoded byte intact. Keep the dedicated
[instruction timing tests](../sw/tests/test_silicon_readings.py).

## Repeating the comparison

Set up the [pinned sources and assembler](check-it-yourself.md#pico-programs)
and install sigrok-cli. The two-mode run also checks the words. The single-mode
run below measures just the Pico timing clocks.

```sh
make -C verif/replay
cd sw
python3 -m pytest -q -rs tests -k 'compat00 or compat50'
PYTHONPATH=../verif/replay:. REPLAY_LOG=pico.tsv python3 -m pytest -q -p recorder tests -k compat50
for rule in input irq exec divider refill
do
    PYTHONPATH=tests:. PICO_FAULT=$rule python3 -m pytest -q -p pico_faults tests -k compat50
done
```

**The Verilog agreed on all 1,227,047 clocks** across 136 simulated chips
in 125 cases with Pico timing. The [recorder](../verif/replay/README.md)
checked pad values, output enables and host read answers. The 120 cases
using the imported programs account for 1,083,405 clocks. Five local
controls (one LED program and four I²C settings) add 143,642. All 125 cases
passed in both modes. This comparison uses simulation only.
