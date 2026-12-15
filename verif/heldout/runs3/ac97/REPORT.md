# AC’97 digital link, round 3

**Speaks it** for the active, fixed-rate, point-to-point AC-link. Two
instances of `mimic.sim.Sim`, one in each role, exchange stereo PCM and
primary register commands and responses at **12.288 MHz BIT_CLK and
48 kHz SYNC**. This uses a shared **24.576 MHz chip clock**. The run at
40 MHz is slower and outside the specified timing. The verdict rests on
the full-rate run.

The program follows the supplied [AC’97 Component Specification, rev. 2.2,
September 2000](https://sunsite.icm.edu.pl/Linux/alsa/manuals/intel/ac97r22.pdf),
§3.2, chapter 4 and §10.2. It starts on an active link with RESET# high,
a ready primary codec, fixed sample rate and converters already available.

## Clock and pads

| Chip clock | Divider | BIT_CLK | High and low each | Frames/s |
|---|---:|---:|---:|---:|
| 24.576 MHz | 1 | 12.288 MHz | 40.69 ns | 48,000 |
| 40 MHz | 2 | 10 MHz | 50 ns | 39,062.5 |

10 MHz is the fastest demonstrated here at 40 MHz. Table 47 specifies
36–45 ns for each half-cycle and at most 750 ps jitter. At 40 MHz every
PIO pad transition is on a 25 ns grid. Neither 25 nor 50 ns fits. A
fractional divider can mix those lengths but cannot put an edge between
them. To keep a 40 MHz system clock and generate a conforming BIT_CLK,
the chip would need a separate audio clock domain or equivalent clock
and I/O timing hardware. For the full-rate test I clocked both chips
from the same oscillator frequency the specification gives the codec.

The codec drives GPIO 0 (BIT_CLK) and 3 (SDATA_IN). The controller drives
1 (SYNC), 2 (SDATA_OUT) and 4 (RESET#). Both see the other's previous
pad levels before stepping. Input synchronisers are bypassed on the
synchronous signals. The controller finds the first low-to-high clock
edge, then counts from that phase. Both endpoints need the common time
base and aligned ticks. The programs cannot track independent oscillator
drift or a stopped clock.

SYNC rises with BIT_CLK one bit before the tag MSB, stays high 16 bits
and low 240. Both data lines launch on rising edges and are sampled on
falling edges (Figures 11 and 13). The tests check these edges and output
enables separately from sigrok. The model gives zero launch delay and
40.69 ns of setup and hold at nominal rate. This is a digital simulation.
Pad delay, loading and physical jitter have not been measured.

## Programs and data paths

| Endpoint | Machine | Program | Instructions | Job |
|---|---:|---|---:|---|
| Controller | 0 | `frame_sync` | 6 | Generate SYNC |
| Controller | 1 | `duplex` | 4 | Shift out and in on alternate ticks |
| Codec | 0 | `bit_clock` | 25 | Drive BIT_CLK by side-set, collect playback L/R |
| Codec | 1 | `command` | 32 | Check tags, extract command and write data |
| Codec | 2 | `status_reply` | 32 | Access registers and transmit tag and status |
| Codec | 3 | `adc` | 15 | Transmit record L/R and pad with zeros |

The controller takes two machines and 10 instructions. The codec takes
four and 104. They are separate chips. Once enabled, neither needs host
access during the exchange.

* The controller streams 16 words per frame out of store addresses
  0–511 and captures 16 per frame at 512–1023. Each frame starts with a
  16-bit tag followed by twelve 20-bit slots, MSB first. Slots 3 and 4
  carry PCM16 shifted left four. Unused slots and padding are zero.
* The codec streams ADC pairs from address 128 onward. Its playback
  FIFO holds eight stereo pairs. A nonblocking push drops later pairs
  if nobody drains it, so the bit clock never stalls.
* Codec machine 1 sends one word per frame to machine 2 via TXLINK.
  Zero means no command. Bit 26 marks a write with address above the
  16-bit data. A read uses the low seven address bits plus bit 10,
  outside the lookup address, to distinguish a read of zero from idle.
  Machine 2 pushes the request to the store with LOOK and WRITES enabled.
  It consumes any answer before the next command arrives. The next frame
  echoes the address and data for reads only (§4.5.3). Table 11 gives
  the primary read tag with slot 2 invalid, more specifically than §4.2.2.
* No page swapping, PIN_MATCH or four-line host transfers. The tests use
  the model's register bus for setup and readout.

## Judge and checks

From the repository root with pytest and sigrok-cli installed, set
`SIGROKDECODE_DIR` to the `decoders` directory of an unmodified
libsigrokdecode checkout at `71f451443029322d57376214c330b518efd84f88`.

```sh
python3 -m pytest -q verif/heldout/runs3/ac97/test_ac97.py sw/tests/test_heldout_3.py
```

Eight run tests and ten round checks passed. The official pioasm and
Mimic assembler also agreed on all six programs. The judge was run
without inspecting its source. It receives all five pad traces at one
sample per actual chip clock through `sw/tests/sigrok.py`.

Seed `0xAC97` gives three six-frame exchanges at each clock setting.
Each writes two different stereo volume registers (fields from §5.7.5),
reads both back in consecutive frames and sends two more frames of
audio. Both directions carry independently drawn stereo samples throughout.
The tests compare every sigrok raw slot in order, including zeros, with
expected values computed separately from the driver. They also check the
controller capture, codec playback FIFO and stored registers. No decoder
warnings or errors appeared in those exchanges.

Selected `slots-out` and `slots-in` annotations from the first exchange,
grouped by frame, with numbers in hex as printed:

```text
1 out  READY: 1  VALID: f00  CODEC: 0  WRITE  ADDR: 18  DATA:  80f  688c0 4b760
2 out  READY: 1  VALID: f00  CODEC: 0  WRITE  ADDR: 12  DATA: 8902  e2d70 b3560
3 out  READY: 1  VALID: b00  CODEC: 0  READ   ADDR: 18             74620 1c0a0
4 out  READY: 1  VALID: b00  CODEC: 0  READ   ADDR: 12             74c60 378b0
4 in   READY: 1  VALID: f00  CODEC: 0  ADDR: 18  REQ:   0  DATA:  80f  993f0 cdc20
5 in   READY: 1  VALID: f00  CODEC: 0  ADDR: 12  REQ:   0  DATA: 8902  f4890 c0330
```

The negative test reassembles `duplex` with its startup delay changed
from 2 to 4 extra ticks. Both data shifts start one bit late. Sigrok
still returns six output frames, but the first tag is `7c00` instead
of `f800`. The content comparison rejects it. A separate 32-frame test
fills both halves of the controller store and checks the clock and data
through codec FIFO overflow.

## Limits and time

The burst limit is 32 frames of full-duplex controller data. Longer
continuous captures would need timely draining and refilling or more
buffering. The codec provides a register image for exercising the link.
It does not implement mixer effects, read-only masks or all register
defaults. There is no reset or power sequencing, variable-rate negotiation,
secondary codec, modem or analog conversion in this test. These are scope
limits. The 40 MHz edge grid is the hardware limit demonstrated here.

About ten minutes from branch setup to final verification on 2026-12-14,
excluding cloud startup.
