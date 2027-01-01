The reviewed source matches the December 29 build, which passed the required flow and precheck at 48 MHz.
I found 212 named simulation examples and would defend 194 under the narrower rule below.
The biggest risks are overstating complete protocols, physical timing and Pico agreement.

## Correct before submission

Line numbers refer to `85e05c86`. Quotes use the visible text, including captions and table entries.

1. **Say what 212 counts.** [Inventory](inventory.tsv) gives 64 + 39 + 38 + 31 + 40. For my count, group the two USB speeds, keep the original blind tasks, require clear compliance with the published processor rule and require the delivered interrupt setup to work. That gives 63 + 39 + 36 + 31 + 25. These include single operations, line codes and distinct devices on one bus. The competition sets no such counting rule.

   | File and line | Old | New |
   |---|---|---|
   | web/front/index.html 51 | One chip. 212 protocols. | One chip. 212 simulation examples. |
   | README.md 22 | In simulation, on one chip: 64 wire protocols, 39 chips and devices that use them, 69 from the blind rounds and 40 that were invented to test it. | The 212 simulated examples comprise 64 wire entries including two USB speeds, 39 device transactions, 38 earlier trials, 31 last-round devices and 40 invented tasks. |
   | docs/tour.md 13 | 212 protocols and devices work in simulation, each counted once: the whole list. | The whole list contains 212 named simulation examples, including two USB speeds. |
   | docs/everything.md 3 | Each is counted once. | Each name appears once, including separate names for the two USB speeds. |
   | docs/everything.md 6 | What works only in part is not on this list. | Two retries show a changed task. |
   | web/front/index.html 82 | Many work on one end of the wire only, and what works only in part is not here. | Many show just one end, and two earlier trials show only a revised task. |
   | docs/everything.md 142 | It worked on a later try, not on the blind one. | The retry decoded converted positions but still misread the original scale. |
   | docs/everything.md 156 | It worked on a later try, not on the blind one. | A closed 9 passed, but the requested open 9 still read as q. |

   See both second-attempt reports and docs/held-out-3.md 580–583. Apply these labels to the generated cards and dots too.

2. **Separate correct replies from compliance.** The score file records all 8,000 answers. The review rejects ten and leaves four open. The additional interrupt test fails for Nighthawk and Birch Delta as delivered. The latter already fails the rule.

   | File and line | Old | New |
   |---|---|---|
   | README.md 24, web/front/index.html 58 | 40 of 40 invented protocols work | All 40 passed the reply tests and 26 clearly met the processor rule |
   | web/front/index.html 152 | 40 new protocols, and all 40 work | All 40 produced the expected replies |
   | STATUS.md 3–4 | In simulation this chip speaks 212 protocols and devices, all 40 invented ones included. | The 212 simulated examples include all 40 inventions, with processor limits scored separately. |
   | docs/invented.md 3 | All 40 work. | All 40 passed the reply tests. |

3. **Describe timing as simulated.** The same reset test misses the sample in all three delay corners. No measurement supports a universal wire limit.

   | File and line | Old | New |
   |---|---|---|
   | README.md 69 | It passes all 68 pin tests, and 67 of them with the real wire delays. | All 68 pin tests pass without delays and 67 pass with estimated layout delays. |
   | STATUS.md 16 | With the real wire delays 67 do, and the other one has a 1 ns limit that no real wire can keep. | With estimated delays 67 pass and the reset test samples the outputs too early, after 1 ns. |
   | STATUS.md 41 | Every check passed at 48 MHz | The required 48 MHz build and precheck passed |
   | README.md 69 | The routed circuit is proven equal to the Verilog. | The proof compares digital logic between defined boundaries and excludes memory internals and timing. |

4. **Limit the Pico claim to observed fields.** Of 270 public cases, only 174 score full-speed end state. In 38 cases even the two physical readings differ. The saved prediction originally missed one scored case. The current model matches it after a fix.

   | File and line | Old | New |
   |---|---|---|
   | README.md 28 | With one setting on, the chip's model keeps the timing of a Pico, clock for clock. | With PIO_COMPAT set to 0x50, the current model matches the scored observations in 14,414 recorded cases. |
   | web/front/index.html 138 | With one setting on, the model printed the same every time | The current model matches the scored fields, which exclude some unstable readings |
   | README.md 40 | A Pico's processor checks the packets and decides. | In our USB comparison the Pico processor checks the packet, though Pico DMA can compute some checksums. |

5. **Correct resources and pictured operations.**

   | File and line | Old | New |
   |---|---|---|
   | README.md 81 | 4 KB for data and 64 more pages of program | 4 KB shared between data and up to 64 program pages |
   | web/front/index.html 345 | 16 pins, and any machine can use any of them. | Each machine can read 16 inputs, but some output positions serve the host. |
   | docs/everything.md 38, web/front/protocols.json 194 | Reads the battery gauge of a device over one wire. | Writes a battery gauge register over one wire. |
   | web/front/index.html 355 | The checksum units judge each packet, so the answer starts on time. | The program matches prepared tokens and checks data CRCs in time to reply. |
   | web/front/index.html 54 | Seven pins in simulation: UART, SPI, DMX and PS/2 at the same time | Six traces from seven assigned pins show UART, SPI, DMX and PS/2 together |
   | README.md 16 | Seven wires of one chip that sends a serial character, talks SPI, sets stage lights and plays a keyboard at the same moment | Six traces show simultaneous serial, SPI, lighting and keyboard signals. |
   | README.md 105, web/front/index.html 185 | Everything here is simulation or an FPGA board. | Mimic has run in simulation and on an FPGA board, with separate measurements on a real Pico. |

## Good improvements

1. Put the 26 send and 15 receive blind scores beside 31/31. State that retries reused recordings.
2. Link each card to its operation and result. Point 372/556 at the comparison table.
3. Hide the old proof on empty search and accept I²C.
4. Light the keyboard store and the watchdog where used. Explain token matching separately from data checksums.
5. Enlarge mobile bit targets, update accessible values and explain why bit 80 turns only one red.
6. Show what a Python-only quick run omits and how to add pytest.
7. State that simultaneous Ethernet and USB means receiving frames and sending keys.
8. Distinguish the older 72 harmless edits from the final 80 in detailed status.

## Fifteen-minute judge read

I used only README and the tour for this timed pass.

1. Existing programs and unfamiliar tasks show flexibility. The FPGA trials give concrete evidence. Both are visible in a minute. Local decisions under tight deadlines stand out later, especially the CAN acknowledgement at the start of the tour.
2. “The routed circuit is proven equal to the Verilog.” It sounds broader than a digital comparison with assumptions. Tell me where the proof stops.
3. I found the required submission materials. The [FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/) also covers reset, reloading after power loss and external parts. Those paths are hard to find here. Link the starter buses, SPI modes 0–3 and I2C at 100/400 kHz. Concurrent and dual roles are bonuses.
4. README 81 sounds additive. Tour 238 says “or”. README 40 overlooks the Pico DMA discussion at tour 228. The different ping totals describe different runs.
5. Explain PIO (programmable input/output), FIFO (ordered queue), CRC (error check), arbitration (who sends first), setup and hold (time data must stay steady around a clock edge), and precheck (layout submission checks).

## Extent

- **Ran** both quick paths, software tests (4,063 passed, 32 expected failures, zero failed or skipped), 52 layout tests, [23 samples](samples.tsv), saved Pico comparisons, local browser checks and [recounts](recount.py).
- **Read** build, proof and board records, competition rules and processor review. See [claims](claims.tsv) and [run notes](NOTES.md).
- **Did not check** fresh hardware, fabrication, live Pages, private session isolation or every protocol individually. I did not rerun the physical flow, formal proofs or mutation campaign.
