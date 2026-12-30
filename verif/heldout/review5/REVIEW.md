**A — partly.** I reproduced 27/31 sends and 16/31 receives with the published map. Git cannot establish blindness. One field split exceeds a literal reading of the rules.

**B — confirmed** under that map. All 15 retries passed both ways. With the 16 earlier successes, that gives 31/31 on these inputs. The retries used facts measured from the same recordings.

**C — confirmed.** No differences anywhere in `src/` or `sw/mimic/` between `2e17f740` and `cead8f6b`. Both exports used the frozen chip and library.

### Results in simulation

“Now” means both ways under the published judges. In every row the chip builds and times the transmission, reads pulses and extracts fields. The processor loads programs, supplies send values and collects results. The last two columns describe the current programs. I found **no driver** where the processor times or decodes pulses, rejects damaged messages or knows the expected receive answer.

| Device | Blind send | Blind receive | Now | Chip on receive | Processor |
|---|---|---|---|---|---|
| acurite_th | Yes | No | Yes | Sum | Signed tenths |
| alectov1 | No | No | Yes | Rows, sum | Select units by type |
| ambient_weather | Yes | Yes | Yes | Manchester, CRC | Channel, °F |
| bresser_3ch | No | No | Yes | Copies, sum | Two groups, °F |
| companion_wtr001 | Yes | Yes | Yes | Vote, parity | Offset to °C |
| cotech_36_7959 | Yes | No | Yes | Manchester, CRC | UV cutoff, units |
| esperanza_ews | Yes | Yes | Yes | Rows, CRC | Channel, °F |
| esun_en2053 | Yes | No | Yes | Copies, parity, sum | Omit absent probes |
| fineoffset_WH2 | Yes | Yes | Yes | Variant, CRC | Model, sign, flags |
| funkbus_remote | No | No | Yes | Differential, checks | Label flags |
| gt_wt_02 | Yes | No | Yes | Rows, sum | Sign, humidity codes |
| lacrossetx | Yes | No | Yes | Sum, parity | Select units, round rain |
| martec_mplcd | Yes | No | Yes | Burst, sum, copies | Speed names |
| maverick_et73x | Yes | Yes | Yes | Recover ID | Load constants, °C, status |
| missil_ml0757 | Yes | Yes | Yes | Vote | Wind codes, rain, °C |
| opus_xt300 | Yes | Yes | Yes | Sum, bounds | Offset to °C |
| philips_aj3650 | Yes | Yes | Yes | Vote, CRC | Offset to °C |
| power_smart | No | No | Yes | Manchester, checks | Button text |
| prologue | Yes | Yes | Yes | Tally copies | Sign, optional humidity |
| regency_fan | Yes | Yes | Yes | Sum, ranges | Command text |
| rubicson | Yes | Yes | Yes | Copies, CRC | Sign, channel |
| shenzhen_wale_wl_th6r | Yes | Yes | Yes | Copies, sum | Read mailbox, flags |
| springfield | Yes | Yes | Yes | Rows, sum | Moisture, mode, °C |
| tfa_twin_plus_303049 | Yes | Yes | Yes | Copies, sum | Signed units |
| thermor | Yes | No | Yes | Rows, checks | Compute wind, rain, °C |
| tr_502msv | Yes | No | Yes | Gaps, check bits | Socket, command text |
| ts_ft002 | Yes | Yes | Yes | Sync, XOR | Offset to °C |
| vion_c6500 | Yes | No | Yes | Copies, sum | Halve speeds |
| wssensor | Yes | Yes | Yes | Match rows | Signed tenths |
| wt1024 | Yes | No | Yes | Pair, check bytes | Offset to °C |
| wt450 | Yes | No | Yes | Parity, bounds | Round °C, channel |

### Findings

Paths below start at `verif/heldout/` unless stated. Line references use [docs/held-out-5.md](../../../docs/held-out-5.md) at `cead8f6b`.

1. **One pass each way depends on interpretation.** Lines 407–413 allow renaming. [map5.json:2–17](../map5.json#L2) has six equivalent renames and one split. Regency’s `fan_speed: "speed 5"` becomes `command: "fan_speed", value: "speed 5"`. This preserves meaning but changes one field into two. [Without the split](regency.txt), 26 send and 15 receive on the first try, 30 both ways now. No wrong value became right. Extra fields still failed.
2. **Blindness remains unverified.** [History](history.txt) puts registration, deliveries, map and initial judge before the first results, and the rules and second judge before the second results. Dates are editable. Ancestry cannot establish dispatch, access or execution times (lines 341–351, 523–526, 542–545). [deliveries.sha256:1–31](../runs5/deliveries.sha256) names 31 absent ZIPs. All names match. The extracted files are unchanged since `4868076`. Separately, [five reported input ZIP hashes](inputs.tsv) differed on rebuild. Packaging differences alone can change hashes.
3. **Four reports, 11 seeds**, versus three reports at lines 551–554. [judge5.py:38–55](../judge5.py#L38) recovered declarations for Alecto, LaCrosse, Rubicson and WT450 in the first results commit. No existing expectation changed. Judge lines 81–83 accept the documented 6,118 clocks (runs5/vion_c6500/REPORT.md:158–162). Judge lines 118–122 preserve three refusals as misses and continue.
4. **The converter changed which files could run.** [second5/pads5_second.py:13–30](../second5/pads5_second.py#L13) omits checks on edge order, polarity and file completeness. I checked these separately. Two edges rounding to the same clock cancel. [All 90 accepted inputs matched](transport.txt). Acurite, GT and Esun lost 7, 2 and 1 high pulses respectively. The decoder itself agreed with all 93 answers. Other sampling phases can see short pulses. No answer was substituted.
5. **The headlines blur the retries.** The [sentence list](claims.tsv) covers all three pages. README.md:70–87 and web/front/index.html:99–108,252–254 lead with combined results. Both later mention known results but leave out measurements from the same files. The round page discloses them at lines 521–526, far below totals at 3–5 and 455–461.
6. **The evidence covers specific cases.** Lines 465–485 describe three messages each and assign every cause. The decoder returned 102 events from 93 send calls. Passing after multiple changes cannot isolate the reasons for failure. TR already allowed repeats (descriptions5/tr_502msv.txt:1,7). Martec missed separate bursts (second5/RULES.md:43–46). I found no recording-specific ID, measurement or message count beyond [RULES.md:14–64](../second5/RULES.md#L14) in retry code. The two rounding examples appear in tests (second5/lacrossetx/cases.py:8 and second5/wt450/cases.py:5–8).

[Program loads](loads.tsv) at setup confirm seven new receivers and unchanged transmit instructions. Each control changed chip instructions in the setup probe (first send seed and receive setup). On the processor, for example, Cotech omits light and UV above a threshold and Thermor computes wind speed (runs5/cotech_36_7959/driver.py:95–107 and runs5/thermor/driver.py:102–129).

### Checks and limits

I [reran both judges](run.sh) with the pinned decoder. [All 46 result rows](results.tsv) matched, including controls. The [independent comparison](compare.py) checked all fields, message order and repeats against send declarations and pinned receive answers. Verilog agreed across 21,801,321 first and 11,297,232 retry clocks. All 273 executed controls returned mismatches. The three refused recordings earned no credit. [Both judges failed without the decoder](missing.txt). I stopped a duplicate Thermor replay after moving four runs to a separate batch. I counted only complete replays and checked the final script’s case list separately.

I did not verify private sessions, original ZIP bytes, private proofs, capture provenance, unseen inputs or physical hardware.
