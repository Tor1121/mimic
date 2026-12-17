# Ten reported faults at ac074b8

See the [complete hardware verdict table](results.md) for the follow-up, including the longer rerun.

For the four-machine chip, eight changes are equivalent (a), one changes
a documented transaction (b), and one is observable only with startup
outside mode 0 (b*). As in [window](../window/README.md), the last one
counts as observable at the RTL pins. The existing window host bench
already detects 648:55 in the opposite direction (page 0 becomes 8).
The new test checks retention of a one and changes the low bits too.

| Place | Edit | Verdict | Proof or observed clean → planted result |
|---|---|---|---|
| mimic_sm.v:648:55 | `3'd3 → 3'd2` | b | After a four-pin SET selects page 8, a three-pin SET PINS,1 at base 27 with PAGES enabled should select page 9. The extra mask bit clears bit 3 and selects page 1. SM_INSTR reads `0000e029 → 0000e021`. |
| mimic_spi.v:142:22 | `3'b000 → 3'b1` | b* | Start selected with SCK already high. The mutant recognizes the rise one clock early while still deselected. On the first fall the original shifts status F0 and the mutant loads zero. Next eight MISO samples give `e0 → 00`. P proves equality with a quiet start. |
| mimic_spi.v:142:59 | `2'b00 → 2'b1` | a | P. The altered MOSI sample reaches stage two while CS is still inactive and shifts out before the earliest selected rise. |
| mimic_spi.v:145:76 | `1'b0 → 1'b1` | a | P. The extra load captures CTRL at reset release. All enables reset low, so this writes the same zero as the reset read word. Loading alone issues no read strobe. |
| mimic_sm.v:602:35 | `30'd0 → 30'd1` | a | S. During the Manchester flip only the two-bit run is written. Rotated bit 2 misses the run even across pin 31 and no direction write is enabled. |
| mimic_sm.v:615:37 | `27'd0 → 27'd1` | a | S. Rotated bit 5 lies outside both side-set masks. Count saturates at five and zero count disables side-set even if the optional-enable subtraction wraps. |
| mimic_store.v:190:46 | `- → +` | a | T. PAGE_LOAD grows from 32 to 40 bits. Assignment discards eight leading zeros, leaving the same four pending-or-held flags and 28 zeros. |
| mimic_store.v:208:21 | `1'b0 → 1'b1` | a | B. BIST_EN is low, so CLK_MUX still follows A_CLK. |
| mimic_store.v:209:61 | `16'd0 → 16'd1` | a | B. BIST_EN is low, so BM_MUX still selects the all-ones functional write mask. |
| mimic_store.v:339:22 | `16'd0 → 16'd1` | a | T. E_LOOK requires ans_have. The first answer bypasses ans_q through m_dout and replaces ans_q before any delayed delivery. |

## Reproduce

Run from the repository root with Icarus Verilog, SymbiYosys, Yosys,
ABC and Bitwuzla. Set PDK_SRAM to the sg13cmos5l_sram Verilog directory
for both B proofs. Without it the runner reports those two as skipped.

```sh
python3 verif/mutation/unnoticed/host.py
python3 verif/mutation/unnoticed/prove.py
```

The host runner requires a clean pass and a separate failure with the
listed values for each planted fault. All edits use temporary copies.

- P compares every SPI output every active clock after reset for shared
  arbitrary inputs. Only 142:22 requires SCK low on the first active
  sample and the reset filter enabled through the second sample. Only
  145:76 assumes zero read data on the first active clock. The SPI
  address is then zero, the store passes CTRL through, and the core
  returns the reset value of sm_enable with zero padding. The separate
  startup proof checks both bus data and filter timing on the connected
  RTL with arbitrary external pins and arbitrary Manchester receiver
  outputs (the receiver uses both clock edges).
- S checks both possible changed bit positions against the actual pin
  and direction masks in the machine. CRC and page paths use separate
  fields, independent of these two padded words.
- T reuses the window store comparison. Both copies see the same
  arbitrary memory response. Every output must match, including the
  address, data and strobes sent to memory.
- B checks the clock, enables, address, data and mask after the BIST
  muxes in the functional SRAM model with each planted store connection.
  The array build omits those ports.

No full mutation campaign, combined faults, alternate chip sizes, timing
simulation or hardware measurements.
