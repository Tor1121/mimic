# Delivery record · 22 December 2026

The [draw](README.md) fixed eight tasks. The organiser generated the
prompts at 18:45:02 UTC. The linked per-run ORGANISER.md files remain the
exact command output, including the final newline. All eight match the
[original hashes](prompts.sha256). The 4B writers also reproduced their
incoming prompts in their reports. All four copies matched byte for byte.

## What arrived

Times are UTC on December 22. Commit time is the Git committer time.
PR time is GitHub's creation time. Neither is an inferred chat start or
push time. The two branch-only deliveries count on the same terms as the
six drafts. The organiser did not open PRs on the writers' behalf.

| Prompt | Source | Original commit | Commit time | PR time | Writer's elapsed time |
| --- | --- | --- | --- | --- | --- |
| [Epson](../runs4/epson/ORGANISER.md) | [#173](https://github.com/Tor1121/mimic/pull/173) | `a5899c22b7278f690e59b9200bade6684861bf95` | 19:09:04 | 19:09:17 | ~10 min |
| [Xiaomi](../runs4/xiaomi/ORGANISER.md) | [#172](https://github.com/Tor1121/mimic/pull/172) | `d6fb62651c2a4b2be866a77c89fc610514fb9600` | 19:07:15 | 19:07:36 | ~7½ min |
| [XMP](../runs4/xmp/ORGANISER.md) | [#174](https://github.com/Tor1121/mimic/pull/174) | `f9badb44844fadafc1ad5f3b7f284db5366e5f52` | 19:12:28 | 19:12:48 | ~15 min |
| [Humax 4Phase](../runs4/humax_4phase/ORGANISER.md) | [#171](https://github.com/Tor1121/mimic/pull/171) | `219a2bdac09b2f1101c374de507c21df0b39e026` | 19:06:42 | 19:06:55 | ~9 min |
| [iec](../runs4b/iec/ORGANISER.md) | `heldout4b/iec` | `5bf4e0df2a59e3e59b9f0b59358b0123a85a55dd` | 19:04:51 | — | ~6 min 38 s |
| [mipi_rffe](../runs4b/mipi_rffe/ORGANISER.md) | [#170](https://github.com/Tor1121/mimic/pull/170) | `228c2dad47139f53c1a5f4682694218042730512` | 19:03:25 | 19:03:42 | ~5 min |
| [fsi](../runs4b/fsi/ORGANISER.md) | `heldout4b/fsi` | `677c306b538c40cc2617e8b6ed0570c3dbe01751` | 19:07:17 | — | ~7 min |
| [pxx1](../runs4b/pxx1/ORGANISER.md) | [#169](https://github.com/Tor1121/mimic/pull/169) | `ce27700ffe04baca9058a6170aae5b75a55d6f3e` | 19:00:35 | 19:00:50 | ~1 min |

Each commit has exactly one parent, `ae2ad2d47c53db8e519b83241db508e46aecd1e6`.
Each changes only its assigned directory by addition. The six PR heads
agreed with their branch tips. Commit `95f71872295ad4e203de3518590f5f7c46512cd3`
archives all 29 delivered files. Git comparison of each directory against
its source, excluding the organiser's pre-existing prompt, found no
differences. See [provenance](checks/provenance.txt) and the
[organiser's reruns](checks/README.md).

## Messages and limits of the record

This Codex session prepared the eight prompts and sent no subsequent
writer messages. The writers ran in other chats. Their individual
message timestamps, exact dispatch times, chat model versions and full
external transcripts were unavailable. FSI reports a worker window of
19:00–19:07 UTC. The writer-reported runtimes above are approximate and
exclude different amounts of setup and publication. The six drafts had
no conversation comments at collection.

[Xiaomi](../runs4/xiaomi/REPORT.md), [XMP](../runs4/xmp/REPORT.md) and
[Humax](../runs4/humax_4phase/REPORT.md) report no follow-up messages or
hints. [Epson](../runs4/epson/REPORT.md) supplies no separate chat log.
The available 4B progress messages below are copied verbatim in writer
order. Their original reports also contain the prompts. No independent
chat review has been performed in this organising session.

### [iec](../runs4b/iec/REPORT.md)

```text
I’ll read the pasted request and check the workspace for the files it refers to. I’m using the Cloud runtime skill for the workspace setup.

The checkout is on the requested commit. Both transport files and the IEC reference passed their SHA-256 checks, and the judge built successfully. I fixed the cases at device 8, secondary channel 1, with data bytes 121, 58, and 154. I’ll also test Mimic as the addressed listener.

I’ve read the four project guides and sections 1–6 of the IEC reference. I’ll run the talker and listener on separate state machines and pad groups. That lets the tests check which side pulled DATA low for each bit and acknowledgement, with both roles running on the frozen model.

The first capture exposed a polarity issue. With DATA pulled low for a one, DSView read `D7 9E 86` instead of `28 61 79`, though it recognized EOI. I’ll retain that miss and change the PIO so serial byte bits use the voltage level while control signals and acknowledgements stay active-low.

The corrected capture decoded as `L8`, `R1`, and `79` with EOI. The listener also returned `79` through its RX FIFO. I’m running all three inputs at 40 and 48 MHz, then repeating them with one payload instruction changed to check that the decoder rejects the wrong bytes.

All 12 cases passed. With unchanged inputs, the mutant preserved both commands and EOI, and DSView read `86`, `C5`, and `65`. The same comparison rejected each wrong payload. I’m rerunning the suite and comparing capture hashes before I prepare the report and draft PR.

The rerun passed all 12 cases, and every capture and decoder output matched the first run byte for byte. I also reproduced the initial polarity miss. The exchange took 4.230 ms at both clocks, with a 70 µs CLK-low interval at the reference limit. I’ll document that timing constraint and check the four-file diff before pushing.
```


### [mipi_rffe](../runs4b/mipi_rffe/REPORT.md)

```text
I’ll read the pasted request and use the Cloud environment skill to check the workspace and available tools.

The checkout is on the requested base, and the reference and both transport files passed their SHA-256 checks. I’m fixing the addressed write at slave ID `0x5`, register `0x12`, with ten 40 MHz clocks per SCLK half-period before running the judge.

The native DSView decoder loaded successfully. The seed produced `0x74`, `0xF3`, and `0x7F`. I’ll use Mimic’s one-bit CRC setting to generate odd parity on the chip and test the opposite role with a second simulated Mimic receiving the same pad samples.

DSView read all three intended bytes on the first run. With the PIO mutation and unchanged host inputs, it read `0x8B`, `0x0C`, and `0x80` in otherwise valid frames. I’ll make pytest require those specific mismatches and check the pad timing and output enables independently.

All nine tests passed. The separate receiver stayed high-impedance and wrote each byte to register `0x12`, leaving the other 31 registers clear. I’ll include the six complete decoder transcripts, capture hashes, and timing measurements in the report.

I replayed all six captures in fresh decoder processes. Every transcript matched byte for byte. I’ll check that the commit adds only the four requested files, then push once and open the draft PR.
```

### [fsi](../runs4b/fsi/REPORT.md)

```text
I’ll read the pasted brief and check the workspace for the files it references.

The checkout is clean and `main` fetched successfully. I’ll switch to the pinned commit, extract the two transport files outside the checkout, and verify their hashes before building the judge.

All three references passed SHA-256 verification, and the pinned DSView build loaded `fsi` with two channels. The derived bytes are `0x33`, `0xAC`, and `0xC9`. I’ll use slave ID 0, absolute address `0x12345`, 16 clocks for each direction change, and two idle response slots before ACK. I’ll keep those inputs fixed for the mutation.

The request and response programs assemble to 30 and 22 instructions. Mimic’s CRC unit generates the command checksum and checks the reply. I’ll now verify the actual pad levels and output enables, then run the first capture through DSView.

DSView read `0x33` in the absolute byte-write frame and marked both CRCs good. The first local check caught an extra clock counted by the simulated peer during setup. I corrected that before decoding. The reverse-role program now receives all three writes and drives the ACK on the pads.

All 20 tests passed. DSView read `0x33`, `0xAC`, and `0xC9` at both model clocks. Changing one PIO instruction produced `0x19`, `0x56`, and `0x64`. Each mutated frame still had a valid CRC and ACK, so the decoder comparison rejected it specifically for the wrong byte. I also verified setup and readback through the simulated SPI port.

I’ve recorded the pad timing, resource use, host service, and both local failures in the report. I’ll compare the saved judge output with the report, check that the diff contains only the four requested files, then push once and open the draft PR.
```

### [pxx1](../runs4b/pxx1/REPORT.md)

```text
I’ll read the pasted request and check the workspace for any files it references.
```

```text
I found the Mimic repository. The attachment preview cuts off at “Your scor…”, so I’ll use the Cloud runtime skill to check where the full text is available.
```

```text
All four OpenTX files and both transport files passed their hash checks, and DSView loaded `pxx1`. The OpenTX files name `crc16tab_1189` but omit its entries and generation rule. I’ll document why that prevents verification under the stop rule and prepare the requested draft PR.
```

```text
The report records the three model IDs, the judge’s load output and the missing CRC definition. I’ll check the reproduction commands and confirm the report is the only change before the single push.
```
