# Which tests catch changes to the register contract?

*The eight sentences found false or unclear have been corrected in the manual
since. The findings below quote the manual as it was at the audit.*

## Counterexamples and qualifications

Against `bd4c4ca`. R means [registers](../../docs/registers.md), A means [architecture §7](../../docs/architecture.md#7-extensions-for-usb-ethernet-and-can), S means [store study](../../docs/store-study.md). Numbers are lines at that revision. These are observations on the unchanged design. The package cases go through SPI and external pads. The tests preserve the traces so a change in either direction is visible.

| Claim | Short trace | What the caller can rely on |
| --- | --- | --- |
| R145,189–195,418. Watchdog fires when the count reaches the limit | `timeouts`. SET high, WAIT on grounded GPIO, vector to SET low. With LOG2=0 and EXACT limit register=0 the two output bits (exact, log) read 11, 11, 01, 00. At LOG2=2 the model remains at WAIT for four stalls and decides on tick five. | Exact mode vectors on stall 1, log mode on stall 2 in the pin example. “After” and “on” differ by a tick. The log comparator tests completed waits. [watch](#m-watch), [watchExact](#m-watchexact), [wdtPow](#m-wdtpow) |
| R397–424, A2201–12. A coded IN waits for the Manchester receiver | `receiver`. CODER_CTRL=0x420, both EXTCTRL=0x4000, pad 0 high without edges. Force 0x4001 on SM0 and SM1. DBG_STATE reads 0x0a002000 and 0x2001 respectively. ISR1 reads 0x80000000. | Only SM0 waits for this receiver. SM1 shifts the pin. [mrxOnly](#m-mrxonly), [mrxWait](#m-mrxwait) |
| R501–505, S22,120. First instruction 100 clocks after page request | `page_time`. MOV high, SET page 0, new page MOV low. Restart divider with enable. At INT=1 high lasts 101 clocks, at INT=3 it lasts 105. Subtract one divider period to get 100 and 102. | The grant and copy can finish between ticks. Specify divider and phase for first execution. [page_time](#m-page_time), [delay100](#m-delay100) |
| R564–569, S79–90. Any host use costs a lookup one clock | `collision`. Hold PUSH against an IRQ_FORCE write of zero. Move the write across take, SRAM read and delivery. SET high before PUSH through SET low after PULL lasts 7, 6, 7 clocks. | Only take and delivery need the core bus. The memory read overlaps the unrelated write. The FIFO gets the answer in clock three and a waiting PULL consumes it in clock four. [collision](#m-collision), [collisionRead](#m-collisionread), [lookDelivery](#m-lookdelivery) |
| S23–27,146–72. 1,024 samples in one half | `test_study_capacity`. Ask for 1,024 ordinary RX words from 0. Register 31 reads zero. Same for narrow TX. RX from 1 for 1,023 reads 0x80000001. | Capacity and maximum single transfer differ. Equal endpoints disable both ordinary streams. Only wide TX supports one complete turn. [rxLimit](#m-rxlimit), [emptyTX](#m-emptytx), [emptyRX](#m-emptyrx), [wideTurn](#m-wideturn) |
| R82,484–493. A read returns the stored word and reset preserves it | `reset_store`. Write BEEF at zero, reset, read PTR=0, DATA=0, write PTR=0, read DATA=BEEF. | RAM survives. Reset also clears the read-ahead latch. Follow the prose instruction to write PTR first, even at zero. [resetPtr](#m-resetptr) |
| R545–550,478. RUN zero and busy | `test_narrow_last_word`. Fill TX, start one narrow word at 0. STREAM_TX=0x10001, request bank 2, bank stays 0. PULL frees space and the last entry still arrives. | A pending narrow word keeps its bank after RUN clears. [pendingTX](#m-pendingtx), [lastTX](#m-lasttx) |
| R SPI framing. Every pause below three clocks merges frames | `gap`. Filter enabled, clean 20 ns clock. Write INTE=0x1234, CS high for exactly two sampled clocks, then read ID=0x4d494d43 and INTE=0x1234. The one-sample pause in select_gap merges. | Three clocks is the specified margin. Two good samples suffice at this phase. [filter](#m-filter), [spike](#m-spike) |

## Reading the evidence

The table records **318 failing test/change pairs** from 292 distinct substitutions and 181 test selectors. Existing tests account for 146 pairs. New software tests account for 119 and new package cases for 53. Repeated substitutions count once per selector. The totals include the counterexample checks and the UART host example. They measure the experiments here, not the fraction of promises already covered.

The index groups repeated claims. Each link goes to one failing test and one literal substitution in the [experiment table](#experiments). A failure covers that change only. The same test can appear many times. A protocol failure can show a dependency without establishing every timing margin quoted for the protocol.

- Each row has a passing run on unchanged sources and a failing run with the substitution in a temporary copy. Replace **all** literal occurrences in the named file. Python files are relative to `sw/mimic`, Verilog files to `src`. Discard the copy after each run. The UART transaction-log row changes the host helper, so it checks the published example separately from hardware coverage.
- Python rows give pytest selectors relative to `sw/tests`. From `sw` run `python -m pytest -xq tests/<selector>`. For a parameterized function without brackets the selector runs the group until the first failure. For `package[name]` run `python -m pytest -q 'tests/test_register_claims.py::test_package[name]'`. The fixture uses Icarus and [the pin bench](../../test/register_promises.sv). To run all additions use `python -m pytest -q tests/test_register_claims.py`.
- For `test/module.py / case`, from `test` run `make -B COCOTB_TEST_MODULES=module COCOTB_TEST_FILTER='case$'`. Use a matching cocotb and simulator runtime. Some software cases require sigrok and its decoders. Model tests that seed internal state mark it by hand where appropriate. They check boundaries such as the last two counts at 0xffffff without claiming a 16-million-clock pin run.
- I counted neither skips, build errors, runner timeouts nor survivors. I tried targeted tests, without searching for every other possible witness. “New” means [test_register_claims.py](test_register_claims.py) or its pin bench. It does not imply that every other test would pass.

Specific gaps in the original choices mattered. The existing host-priority page test survived letting the engine use the bus ahead of a host read. The new test checks FSTAT and the delayed word. The existing question-after-write test includes a MOV between the PUSHes. It survived allowing the next question to be taken too soon. The new test uses consecutive PUSHes. The shared-address pin test samples after ten clocks, so it survived removing bypass and INPUT_STAGE. The new comparator test samples every edge.

## Register and machine index

| Lines | Behaviour exercised | Experiments |
| --- | --- | --- |
| R19–48,753–758 | UART writes including enable, divider and flag clear. Command address, little-endian data, identity, status and burst widths | [uart](#m-uart), [spiEndian](#m-spiendian), [id](#m-id), [status](#m-status), [narrow1](#m-narrow1), [narrow2](#m-narrow2) |
| R50–70 | Enable and restart controls, divider restart, TX and RX depth, empty/full, levels and join depth. Debug sticky bits and write-one clear | [restart](#m-restart), [edgeRestart](#m-edgerestart), [txFull](#m-txfull), [rxFull](#m-rxfull), [level](#m-level), [depth](#m-depth), [over](#m-over), [under](#m-under), [txStall](#m-txstall), [autopush](#m-autopush), [watchClr](#m-watchclr) |
| R57–69 | IRQ force and clear, raw low flags and watchdog sources, mask and output mux. Pin sampling, loopback, pad latches vs inverted outputs and enables, configuration identity | [irq_force](#m-irq_force), [irq_clear](#m-irq_clear), [intr](#m-intr), [wdtPin](#m-wdtpin), [INTE](#m-inte), [irq](#m-irq), [SYSCFG](#m-syscfg), [INPUT_SYNC_BYPASS](#m-input_sync_bypass), [loop](#m-loop), [latchOut](#m-latchout), [latchOe](#m-latchoe), [debugOut](#m-debugout), [debugOe](#m-debugoe), [cfg](#m-cfg) |
| R70–75,704–713 | Pointer reset mask, independent program memories, broadcast, truncation and wrap 31→0, write-only data and stopped JMP readback. Pad inversion registers | [imask](#m-imask), [mask](#m-mask), [wrap](#m-wrap), [IMEM_DATA](#m-imem_data), [spiReg](#m-spireg), [PAD_OUT_INV](#m-pad_out_inv), [PAD_IN_INV](#m-pad_in_inv), [PAD_OE_INV](#m-pad_oe_inv), [inv](#m-inv) |
| R97–127 | Machine stride, reset and field readback, read-only PC, force slot, scratch and shifts, debug state fields, timeout width | [CLKDIV](#m-clkdiv), [EXECCTRL](#m-execctrl), [SHIFTCTRL](#m-shiftctrl), [SM_ADDR](#m-sm_addr), [SM_INSTR](#m-sm_instr), [PINCTRL](#m-pinctrl), [EXTCTRL](#m-extctrl), [SM_DBG_X](#m-sm_dbg_x), [SM_DBG_Y](#m-sm_dbg_y), [dbgISR](#m-dbgisr), [dbgOSR](#m-dbgosr), [dbg_forced](#m-dbg_forced), [phase](#m-phase), [exec_valid](#m-exec_valid), [dbg_delay](#m-dbg_delay), [osr_cnt](#m-osr_cnt), [isr_cnt](#m-isr_cnt), [wdtLimit](#m-wdtlimit) |
| R116–127 | A join change flushes both queues, unchanged joins keep data. Coincident raw host, machine, stream and lookup words. SET, side-set, RX half and polynomial use the old configuration on the change edge | [flushTX](#m-flushtx), [flushRX](#m-flushrx), [joinStable](#m-joinstable), [joinArrival](#m-joinarrival), [flushPush](#m-flushpush), [streamFlush](#m-streamflush), [lookupFlush](#m-lookupflush), [oldMap](#m-oldmap), [oldSide](#m-oldside), [oldTop](#m-oldtop), [oldPoly](#m-oldpoly) |
| R128–168 | PEEK retains head even after refill. Narrow TX replication and RX top. Links 0→3, no wrap, rate and back pressure, host write and read priority including reserved and empty reads, source and destination flush | [peek](#m-peek), [peekAuto](#m-peekauto), [narrow1](#m-narrow1), [narrow2](#m-narrow2), [narrowTop](#m-narrowtop), [link0](#m-link0), [linkRate](#m-linkrate), [txlinkBoth](#m-txlinkboth), [linkTX](#m-linktx), [linkHost](#m-linkhost), [linkHold](#m-linkhold), [linkPop](#m-linkpop), [miss](#m-miss), [linkFlush](#m-linkflush), [sourceFlush](#m-sourceflush) |
| R169–200, A1487–1536,1722–69 | External first-input edges, half divider, fraction reset, driven edge inhibition, host restart, drift. Selected IRQ augments FIFO status. Exact and power limits, last-tick success, non-wait reset, IRQ and receiver waits | [edge](#m-edge), [edgeOff](#m-edgeoff), [edgeHalf](#m-edgehalf), [fracEdge](#m-fracedge), [selfEdge](#m-selfedge), [edgeRestart](#m-edgerestart), [stat](#m-stat), [veto](#m-veto), [exact](#m-exact), [watchMax](#m-watchmax), [watchReady](#m-watchready), [logMax](#m-logmax), [logClear](#m-logclear), [irqDelay](#m-irqdelay), [wdtManchester](#m-wdtmanchester) |
| R201–234 | Two masked comparators, empty mask, inverted and looped inputs, shared pads, sync/bypass, optional extra stage, WAIT to output | [PIN_MATCH](#m-pin_match), [PIN_MATCH_B](#m-pin_match_b), [matchReset](#m-matchreset), [match](#m-match), [inv](#m-inv), [loop](#m-loop), [sync](#m-sync), [matchB](#m-matchb), [matchBoth](#m-matchboth), [matchStage](#m-matchstage), [matchBypass](#m-matchbypass) |
| R235–321, A1376–1486 | Two polynomial/residue/seed sets, write-only words, width from low term, left shift feedback, bit orders, initial override, first comparison, residue and retained result | [CRC_CTRL](#m-crc_ctrl), [CRC_POLY_A](#m-crc_poly_a), [CRC_POLY_B](#m-crc_poly_b), [CRC_RES_A](#m-crc_res_a), [CRC_RES_B](#m-crc_res_b), [CRC_INIT_A](#m-crc_init_a), [CRC_INIT_B](#m-crc_init_b), [crcWidth](#m-crcwidth), [crcPoly](#m-crcpoly), [crcPoly32](#m-crcpoly32), [crcSeed](#m-crcseed), [firstSeed](#m-firstseed), [startSet](#m-startset), [crcStep](#m-crcstep), [crcOK](#m-crcok), [crcOff](#m-crcoff) |
| Same | Attachment, SET and side-set, simultaneous lower owner, other controls and shifts ignored, single-bit data, SEND inversion and zero fill, data ignored, no stall or OSR consumption, background refill | [attach](#m-attach), [crcPin](#m-crcpin), [crcOrder](#m-crcorder), [ownerCtl](#m-ownerctl), [crcOwner](#m-crcowner), [crcOther](#m-crcother), [crc1](#m-crc1), [crcIn](#m-crcin), [sendInv](#m-sendinv), [crcSent](#m-crcsent), [sendData](#m-senddata), [sendNoStall](#m-sendnostall), [sendOSR](#m-sendosr), [sendAuto](#m-sendauto) |
| Same | Routing with readback, either busy unit locks changes, auxiliary off, status when disabled | [route](#m-route), [crcLock](#m-crclock), [auxLock](#m-auxlock), [auxOff](#m-auxoff), [bitOff](#m-bitoff) |
| R322–347 | Shared mask, sticky and qualified outputs, reverse/invert, forced delay, physical-only pins, IN_BASE age vs immediate inputs, IRQ release, interrupted delay, EXEC child, divider carry, threshold crossing, PC read, V0 and watchdog residual delay | [mode](#m-mode), [sticky](#m-sticky), [qualify](#m-qualify), [mov](#m-mov), [delay](#m-delay), [pad](#m-pad), [input](#m-input), [irqRelease](#m-irqrelease), [forced](#m-forced), [execDelay](#m-execdelay), [frac](#m-frac), [refill](#m-refill), [execRead](#m-execread), [v0dirs](#m-v0dirs), [v0wait](#m-v0wait), [irqAfter](#m-irqafter) |
| R348–396,430–450, A1537–1587,2020–87 | NRZI, level stuffing, dropped RX bit, idle reset, loop jumps and packet boundary, differential Manchester polarity and second half on stall, pin or direction conflict and side priority | [CODER_CTRL](#m-coder_ctrl), [nrziRx](#m-nrzirx), [stuffTx](#m-stufftx), [rx6](#m-rx6), [levelsTx](#m-levelstx), [levelsRx](#m-levelsrx), [rxEOP](#m-rxeop), [txIdle](#m-txidle), [stuffJump](#m-stuffjump), [usbEnd](#m-usbend), [manchPol](#m-manchpol), [eth](#m-eth), [manchStall](#m-manchstall), [manch](#m-manch), [manchSS](#m-manchss) |
| R397–429, A2185–2220 | Machine restriction, mode decode and write interlock, both samples, drift, fixed 7–12, tracking increment and correction, preamble threshold, frame indication, overwrite, end retention and new-frame discard | [mrxOnly](#m-mrxonly), [mrxWait](#m-mrxwait), [clock](#m-clock), [clock2](#m-clock2), [rxHalf](#m-rxhalf), [rxDrift](#m-rxdrift), [ageMin](#m-agemin), [ageMax](#m-agemax), [mrxPhase](#m-mrxphase), [mrxAdj](#m-mrxadj), [mrxAdj2](#m-mrxadj2), [mrxStart](#m-mrxstart), [ethFrame](#m-ethframe), [mrxLatest](#m-mrxlatest), [mrxEnd](#m-mrxend), [mrxReset](#m-mrxreset), [ethRx](#m-ethrx) |

## Store and host index

| Lines | Behaviour exercised | Experiments |
| --- | --- | --- |
| R81–96,452–493, S17–90 | Two 1,024-word halves, host read/write increment and wrap, reset retention, invalid bank writes ignored, refetch on host change, independent stream, lookup and page banks including busy protection | [twoBanks](#m-twobanks), [wrapHost](#m-wraphost), [resetPtr](#m-resetptr), [bankInvalid](#m-bankinvalid), [bankChange](#m-bankchange), [bankAhead](#m-bankahead), [bankBusy](#m-bankbusy), [bankHold](#m-bankhold), [bankRX](#m-bankrx), [bankTX](#m-banktx), [txBank](#m-txbank), [rxBank](#m-rxbank), [pgBank](#m-pgbank) |
| R494–524, S109–145 | Page 31, 32 words, hold, busy mask, entry at zero, preserved X/Y/ISR/OSR, FIFO contents, settings and host pointer, other machine runs. Program enable, SET, side-set, partial page number, re-request, host wins tie | [pgLast](#m-pglast), [pgBusy](#m-pgbusy), [pgJump](#m-pgjump), [pgJump0](#m-pgjump0), [pgData](#m-pgdata), [pgQueue](#m-pgqueue), [pgPtr](#m-pgptr), [pgOther](#m-pgother), [pgEn](#m-pgen), [side](#m-side), [partial](#m-partial), [pgHold](#m-pghold), [pgWins](#m-pgwins) |
| Same | Simultaneous low-first grants, fair rotation, wrap, fresh idle start, hold from request, 99-clock handoffs. With a pending read-ahead and four simultaneous requests the last release takes 397 clocks. This exercises one schedule | [fair](#m-fair), [turns](#m-turns), [lowFirst](#m-lowfirst), [pageHold](#m-pagehold), [pageDelay](#m-pagedelay), [pgPriority](#m-pgpriority), [fairLimit](#m-fairlimit), [fairIdle](#m-fairidle), [page_time](#m-page_time) |
| R525–551, S146–173 | Narrow repetition and two-clock rate, wide low/high order and stalled high pointer, equal and mismatched endpoints, stop and restart, wrap, RX every clock and exclusive end | [txDup](#m-txdup), [txRate](#m-txrate), [txStop](#m-txstop), [order](#m-order), [full](#m-full), [widePtr](#m-wideptr), [wideBad](#m-widebad), [parity](#m-parity), [wideTurn](#m-wideturn), [equal](#m-equal), [capture](#m-capture), [rxEnd](#m-rxend) |
| R552–585,659–703 | LOOK until stopped, ignores end, low ten bits or byte selector, response duplication and latency, independent TX, 8048/8049 timing | [lookStop](#m-lookstop), [lookupMask](#m-lookupmask), [bytes](#m-bytes), [lookup](#m-lookup), [lookupRep](#m-lookuprep), [lookData](#m-lookdata), [dual](#m-dual), [readByteAddr](#m-readbyteaddr) |
| R586–653 | WRITES gating, bit 26, address/data split independent of TOP, no reply, current and last address, two-clock write, adjacent question, refetch after writes, simultaneous restart/drop/commit, RAM pin timing | [writes](#m-writes), [byteWrite](#m-bytewrite), [rxWrites](#m-rxwrites), [writeAddr](#m-writeaddr), [writeTop](#m-writetop), [rxReadback](#m-rxreadback), [writeLatency](#m-writelatency), [rxSerial](#m-rxserial), [rxLookup](#m-rxlookup), [backToBack](#m-backtoback), [stale](#m-stale), [rxStale](#m-rxstale), [cancel](#m-cancel), [commit2](#m-commit2), [storeRam](#m-storeram) |
| R614–628,697–702,715–751, S79–120 | Host SRAM write and refill ahead of page, RX ahead of TX. Bus priority and overlap. Sequenced write latency and exclusion, retry behind page, new access replaces pending write | [cost](#m-cost), [pageCost](#m-pagecost), [refillOrder](#m-refillorder), [pgOrder](#m-pgorder), [rxOrder](#m-rxorder), [hostPriority](#m-hostpriority), [collision](#m-collision), [collisionRead](#m-collisionread), [seq](#m-seq), [seqLate](#m-seqlate), [hostWait](#m-hostwait), [hostReplace](#m-hostreplace), [host_gap](#m-host_gap) |
| R753–837 | Single-line command, status, word order, CS gap, SCK spike rejection, lost short level, speed selection and polling | [status](#m-status), [spiEndian](#m-spiendian), [filter](#m-filter), [spike](#m-spike), [spiFast](#m-spifast), [spiPoll](#m-spipoll) |
| R838–end | FIFO-only four-wire selection, high nibble first, pad ownership and release with filter on/off, fast writes, non-FIFO access, continuous audio vs gaps | [quadW](#m-quadw), [quadR](#m-quadr), [quadRelease](#m-quadrelease), [spiFour](#m-spifour), [spiMode](#m-spimode), [spiTop](#m-spitop), [spiReg](#m-spireg), [spiAudio](#m-spiaudio), [audio](#m-audio), [audioOne](#m-audioone) |

## Program claims in architecture §7

| Lines | Behaviour exercised | Experiments |
| --- | --- | --- |
| A1297–1375,1625–2019 | Token relay, checksum rejection, control transfer, enumeration with slow polling, address change, stale response veto, STALL recovery, end-of-packet reset discrimination and stuffing at CRC boundary | [usb](#m-usb), [usbCrc](#m-usbcrc), [usbEnum](#m-usbenum), [usbAddress](#m-usbaddress), [veto](#m-veto), [stall](#m-stall), [usbReset](#m-usbreset), [usbEnd](#m-usbend) |
| A2020–2255,2350–70, S357–419,832–end | Manchester frame, padding and link pulses, RX, bad checksum, single unread ping frame, 15-frame burst, separate full-size frame paths | [eth](#m-eth), [ethLimit](#m-ethlimit), [ethPulse](#m-ethpulse), [ethRx](#m-ethrx), [rxFcs](#m-rxfcs), [ethGap](#m-ethgap), [burst](#m-burst), [ethTx](#m-ethtx), [rxCap](#m-rxcap) |
| A2256–2333 | CAN ACK slot and losing arbitration. Modbus device and quiet timer. HDLC stuffing, flags and residue. DALI varying lengths and reply time | [can](#m-can), [arb](#m-arb), [modbus](#m-modbus), [modbusTimer](#m-modbustimer), [hdlcTx](#m-hdlctx), [hdlcRx](#m-hdlcrx), [dali](#m-dali), [daliTime](#m-dalitime) |
| A2334–2370 | Autopush retries sample again. Full-speed missing-ACK retransmission and report endpoint tested separately | [resample](#m-resample), [retry](#m-retry), [usbReport](#m-usbreport) |

## Limits

The study explicitly preserves a proposal. S49–57 and S819–end include equivalence, physical timing, build gates and historical results. S174–787 concerns implementation trials, checking physical supply connections, rejecting markers outside SRAM or on Metal4, temporary outlines and restoration. These need build or layout evidence. Changing functional RTL or the interpreter cannot test an old build, a cleanup script, a board observation or an analog margin. S788–818 and A2371 onward include alternatives. I did not treat those as current chip guarantees.

This is a focused audit, not a proof of all inputs. In particular:

- A model check missed a competing reader. The existing model link test accepted removal of the host RX exclusion. Both exclusion and the earlier copy reservation were separately necessary in the SPI test. The link, stream and lookup collision cases use specific clock offsets. They do not cover every order of three or more clients.
- I did not establish every reserved bit, every CLR/IRQ coincidence, every comparator consumer on all four machines, every CRC control mapping and inactive status combination, or all combinations of stuffing, autopull, end detection and multi-listener state. The direct model snapshots and selected pin timings differ in scope. Some mutants change more than one path. In particular a damaged-frame test only shows that its verdict matters.
- The port-order tests cover selected conflicts. An ordinary RX write and a lookup request cannot both occupy the same RX holding slot. I did not exhaust all arbitration alignments, prove the numerical grant bounds, verify every no-write case, or prove the minimum spacing for all SPI masters. The ordinary SPI simulator approximates elapsed clocks. I did not reproduce the formal proofs, exhaustive spike-pattern counts, out-of-spec speed margins, all board phases, or pad behavior with real disturbances.
- Architecture §7 includes historical measurements and negative limits. I did not rerun every USB phase, jitter and turnaround table, test simultaneous retry plus reports, establish unsupported control transfers, verify every FIFO-only frame-size limit or exercise all CAN errors. The program rows show the particular effects exposed by the substitutions. No new silicon, physical-design, routed-netlist or hardware results are claimed.

## Experiments

| Key | Failing test | Copy | Replace | With |
| --- | --- | --- | --- | --- |
| <a id="m-agemax"></a>ageMax | `test_mrx48.py::test_transition_age_in_half_clocks` | `model.py` | `7 <= age <= 12` | `7 <= age <= 11` |
| <a id="m-agemin"></a>ageMin | `test_mrx48.py::test_transition_age_in_half_clocks` | `model.py` | `7 <= age <= 12` | `8 <= age <= 12` |
| <a id="m-arb"></a>arb | `test_can.py::test_both_start_at_once_and_the_lower_identifier_goes_first` | `model.py` | `self.pins_now = pins & ~0xFFFF \| sampled` | `self.pins_now = 0` |
| <a id="m-attach"></a>attach | `test_crc.py::test_only_attached_machines_and_only_one_bit_shifts` | `model.py` | `sm.crc_attach and 0 <= k` | `0 <= k` |
| <a id="m-audio"></a>audio | `test_heldout_followup.py::test_on_four_lines_the_full_rate_stream_is_unbroken` | `spi.py` | `clocks // 4` | `clocks` |
| <a id="m-audioone"></a>audioOne | `test_heldout_followup.py::test_on_one_line_the_same_host_cannot_keep_it_fed` | `spi.py` | `self.write_byte_clocks = None if write_clk_per_bit is None else 8 * write_clk_per_bit` | `self.write_byte_clocks = 1` |
| <a id="m-autopush"></a>autopush | `test_defined_behaviour.py::test_rule1_in_autopush_with_rx_full_runs_again` | `model.py` | `e.rxstall = True` | `e.rxstall = False` |
| <a id="m-auxlock"></a>auxLock | `package[crc]` | `mimic_core.v` | `!aux_ctrl_rd[16] &&` | delete |
| <a id="m-auxoff"></a>auxOff | `package[crc]` | `mimic_core.v` | `\|crc_route ? aux_value : 32'd0` | `aux_value` |
| <a id="m-backtoback"></a>backToBack | `test_register_claims.py::test_handoff_word` | `store.py` | `return not rx.have` | `return True` |
| <a id="m-bankahead"></a>bankAhead | `package[bank]` | `mimic_store.v` | `if (bank_write && h_wdata[0] != bank[0])` | `if (0)` |
| <a id="m-bankbusy"></a>bankBusy | `test_store_banks.py::test_a_stalled_pair_keeps_its_bank` | `store.py` | `int(self.tx.run or self.tx.have)` | `0` |
| <a id="m-bankchange"></a>bankChange | `test_store_banks.py::test_bank_switch_refills_at_the_old_pointer` | `store.py` | `if (data ^ self.bank) & 1:` | `if False:` |
| <a id="m-bankhold"></a>bankHold | `test_store_banks.py::test_a_page_in_progress_is_wholly_from_one_bank` | `store.py` | `int(bool(self.hold))` | `0` |
| <a id="m-bankinvalid"></a>bankInvalid | `package[bank]` | `mimic_store.v` | `&& h_wdata[31:4] == 28'd0` | delete |
| <a id="m-bankrx"></a>bankRX | `package[bank]` | `mimic_store.v` | `if (!rx_run) bank` | `if (1) bank` |
| <a id="m-banktx"></a>bankTX | `package[bank]` | `mimic_store.v` | `if (!tx_run && !tx_have)` | `if (1)` |
| <a id="m-bitoff"></a>bitOff | `test_register_claims.py::test_machine_words` | `model.py` | `if not self.crc_en:` | `if False:` |
| <a id="m-burst"></a>burst | `test_board_limits.py::test_minimum_gap_burst_capacity` | `store.py` | `self.rx.addr = (self.rx.addr + 1) % WORDS` | `self.rx.addr = (self.rx.addr + 1) % 1019` |
| <a id="m-bytes"></a>bytes | `test_store_lookup.py::test_bytes` | `store.py` | `2 * WORDS - 1` | `2 * WORDS - 2` |
| <a id="m-bytewrite"></a>byteWrite | `package[streams]` | `mimic_store.v` | `&& !h_wdata[STREAM_BYTES_LSB]` | delete |
| <a id="m-can"></a>can | `test_can.py::test_the_ack_is_one_bit_time_in_the_slot` | `model.py` | `self._cod_stuff_due(sm, "rx")` | `False` |
| <a id="m-cancel"></a>cancel | `test_register_claims.py::test_write_restart` | `store.py` | `self.have = self.ans_have = False` | `self.ans_have = False` |
| <a id="m-capture"></a>capture | `test_store.py::test_a_capture_of_every_clock_goes_into_the_store` | `store.py` | `elif self._rx_can_take(fetch)` | `elif not self.rx.have and self._rx_can_take(fetch)` |
| <a id="m-cfg"></a>cfg | `test_register_claims.py::test_registers` | `model.py` | `self.imem_size << 16` | `0` |
| <a id="m-clkdiv"></a>CLKDIV | `test_register_claims.py::test_machine_words` | `model.py` | `if off == R.SM_CLKDIV:` | `if False:` |
| <a id="m-clock"></a>clock | `package[modes]` | `mimic_core.v` | `&& !mrx_on` | delete |
| <a id="m-clock2"></a>clock2 | `package[modes]` | `mimic_core.v` | `bus_wdata == 32'd2` | `bus_wdata[1]` |
| <a id="m-coder_ctrl"></a>CODER_CTRL | `test_register_claims.py::test_registers` | `model.py` | `if addr == R.CODER_CTRL:` | `if False and addr == R.CODER_CTRL:` |
| <a id="m-collision"></a>collision | `package[collision]` | `mimic_store.v` | `if (!h_bus && !(own && bank_addr))` | `if (!(own && bank_addr))` |
| <a id="m-collisionread"></a>collisionRead | `package[collision]` | `mimic_store.v` | `wire f_look  = !h_mem_wr` | `wire f_look  = !h_bus && !h_mem_wr` |
| <a id="m-commit2"></a>commit2 | `test_register_claims.py::test_write_restart` | `store.py` | `self._memory(RX_BANK)[addr] = self.rx.word` | `self._memory(RX_BANK)[addr] = 0 if "stream" in nxt else self.rx.word` |
| <a id="m-cost"></a>cost | `test_register_claims.py::test_write_contention` | `store.py` | `if port_free and self.refill:` | `if False:` |
| <a id="m-crc1"></a>crc1 | `test_crc.py::test_only_attached_machines_and_only_one_bit_shifts` | `model.py` | `sm.crc_attach and n == 1` | `sm.crc_attach` |
| <a id="m-crc_ctrl"></a>CRC_CTRL | `test_register_claims.py::test_registers` | `model.py` | `if addr == R.CRC_CTRL:` | `if False and addr == R.CRC_CTRL:` |
| <a id="m-crc_init_a"></a>CRC_INIT_A | `test_register_claims.py::test_debug_fields` | `model.py` | `if addr == R.DBG_CFGINFO:` | `if addr in (R.DBG_CFGINFO, R.CRC_INIT_A):` |
| <a id="m-crc_init_b"></a>CRC_INIT_B | `test_register_claims.py::test_debug_fields` | `model.py` | `if addr == R.DBG_CFGINFO:` | `if addr in (R.DBG_CFGINFO, R.CRC_INIT_B):` |
| <a id="m-crc_poly_a"></a>CRC_POLY_A | `test_register_claims.py::test_debug_fields` | `model.py` | `if addr == R.DBG_CFGINFO:` | `if addr in (R.DBG_CFGINFO, R.CRC_POLY_A):` |
| <a id="m-crc_poly_b"></a>CRC_POLY_B | `test_register_claims.py::test_debug_fields` | `model.py` | `if addr == R.DBG_CFGINFO:` | `if addr in (R.DBG_CFGINFO, R.CRC_POLY_B):` |
| <a id="m-crc_res_a"></a>CRC_RES_A | `test_register_claims.py::test_debug_fields` | `model.py` | `if addr == R.DBG_CFGINFO:` | `if addr in (R.DBG_CFGINFO, R.CRC_RES_A):` |
| <a id="m-crc_res_b"></a>CRC_RES_B | `test_register_claims.py::test_debug_fields` | `model.py` | `if addr == R.DBG_CFGINFO:` | `if addr in (R.DBG_CFGINFO, R.CRC_RES_B):` |
| <a id="m-crcin"></a>crcIn | `test_crc.py::test_bits_shifted_in_go_through_the_unit_too` | `model.py` | `elif sm.crc_attach and n == 1:` | `elif False:` |
| <a id="m-crclock"></a>crcLock | `package[crc]` | `mimic_core.v` | `!crc_ctrl_rd[16] &&` | delete |
| <a id="m-crcoff"></a>crcOff | `test_crc.py::test_the_result_stays_readable_after_the_unit_is_switched_off` | `model.py` | `self.crc_was_en = self.crc_en` | `self.crc_was_en = self.crc_en; self.crc_reg *= int(self.crc_en)` |
| <a id="m-crcok"></a>crcOK | `test_crc.py::test_crc_ok_decides_on_a_usb_data_packet_and_a_token` | `model.py` | `self.crc == self.crc_res[self.crc_set]` | `True` |
| <a id="m-crcorder"></a>crcOrder | `package[crc]` | `mimic_crc.v` | `m = 0; m < N_SM; m = m + 1` | `m = N_SM-1; m >= 0; m = m - 1` |
| <a id="m-crcother"></a>crcOther | `package[crc]` | `mimic_crc.v` | `step[owner]` | `(\|step)` |
| <a id="m-crcowner"></a>crcOwner | `test_crc.py::test_the_unit_belongs_to_the_machine_that_switched_it_on` | `model.py` | `if i != self.crc_owner:` | `if False:` |
| <a id="m-crcpin"></a>crcPin | `test_crc.py::test_side_set_can_drive_the_controls_and_other_writes_cannot` | `model.py` | `cm, cv = crc_pins(field_, sm.sideset_base, data_bits)` | `cm, cv = 0, 0` |
| <a id="m-crcpoly"></a>crcPoly | `test_crc.py::test_published_check_values` | `model.py` | `poly if fb else 0` | `0` |
| <a id="m-crcpoly32"></a>crcPoly32 | `test_crc.py::test_published_check_values` | `model.py` | `(poly if fb else 0)` | `(poly & 0xfffffffe if fb else 0)` |
| <a id="m-crcseed"></a>crcSeed | `test_crc.py::test_flexray_check_values` | `model.py` | `return self.crc_seed[k]` | `return self.crc_seed[0]` |
| <a id="m-crcsent"></a>crcSent | `test_crc.py::test_crc_send_appends_the_crc_to_what_the_program_sent` | `model.py` | `crc = (now << 1) & MASK32` | `crc = now` |
| <a id="m-crcstep"></a>crcStep | `test_crc_seed_paths.py::test_first_comparison_and_step` | `model.py` | `self.crc_en and self.crc_was_en` | `self.crc_en` |
| <a id="m-crcwidth"></a>crcWidth | `test_crc.py::test_the_start_value_covers_exactly_the_width` | `model.py` | `MASK32 & ~(low - 1)` | `MASK32` |
| <a id="m-dali"></a>dali | `test_dali_rx.py::test_the_length_of_a_frame_is_what_arrived` | `model.py` | `sm.wdt_cnt >> sm.wdt_log2` | `sm.wdt_cnt >> 0` |
| <a id="m-dalitime"></a>daliTime | `test_dali_rx.py::test_the_lamp_answers_in_time` | `model.py` | `sm.wdt_cnt >> sm.wdt_log2` | `sm.wdt_cnt >> 0` |
| <a id="m-dbg_delay"></a>dbg_delay | `test_register_claims.py::test_debug_fields` | `model.py` | `sm.delay << 16` | `0` |
| <a id="m-dbg_forced"></a>dbg_forced | `test_register_claims.py::test_debug_fields` | `model.py` | `int(sm.forced) << 27` | `0` |
| <a id="m-dbgisr"></a>dbgISR | `test_isa_claims.py::test_debug_reads_of_shift_registers` | `model.py` | `return sm.isr` | `return 0` |
| <a id="m-dbgosr"></a>dbgOSR | `test_isa_claims.py::test_debug_reads_of_shift_registers` | `model.py` | `return sm.osr` | `return 0` |
| <a id="m-debugoe"></a>debugOe | `test_register_claims.py::test_debug_fields` | `model.py` | `return self.pad_oe ^ self.oe_inv` | `return self.pad_oe` |
| <a id="m-debugout"></a>debugOut | `test_register_claims.py::test_debug_fields` | `model.py` | `return self.pad_out ^ self.out_inv` | `return self.pad_out` |
| <a id="m-delay"></a>delay | `test_output_controls.py::test_only_the_forced_delay_is_optional` | `model.py` | `skip = sm.forced and` | `skip = False and` |
| <a id="m-delay100"></a>delay100 | `test_store.py::test_a_program_goes_on_in_another_page_by_itself` | `store.py` | `self.pg_word == PAGE_WORDS and` | `self.pg_word == PAGE_WORDS - 1 and` |
| <a id="m-depth"></a>depth | `test_register_claims.py::test_join_at_bus` | `model.py` | `2 * self.depth if self.join_tx` | `self.depth if self.join_tx` |
| <a id="m-dual"></a>dual | `test_store_lookup.py::test_a_stream_out_runs_beside_it` | `store.py` | `if port_free and self.tx.run` | `if port_free and not self.rx.look and self.tx.run` |
| <a id="m-edge"></a>edge | `test_edgesync.py::test_at_eight_clocks_a_bit` | `model.py` | `if sm.edgesync and` | `if False and` |
| <a id="m-edgehalf"></a>edgeHalf | `package[edge]` | `mimic_sm.v` | `div_m1[15:1]` | `div_int[15:1]` |
| <a id="m-edgeoff"></a>edgeOff | `test_edgesync.py::test_without_it_the_same_loop_loses_the_line` | `model.py` | `if sm.edgesync and` | `if True and` |
| <a id="m-edgerestart"></a>edgeRestart | `package[edge]` | `mimic_sm.v` | `if (clkdiv_restart) begin` | `if (clkdiv_restart && !edge_sync) begin` |
| <a id="m-emptyrx"></a>emptyRX | `package[streams]` | `mimic_store.v` | `\|\| h_wdata[9:0] != h_wdata[25:16]` | `\|\| 1'b1` |
| <a id="m-emptytx"></a>emptyTX | `package[streams]` | `mimic_store.v` | `: h_wdata[9:0] != h_wdata[25:16]` | `: 1'b1` |
| <a id="m-equal"></a>equal | `test_store.py::test_a_stream_with_nothing_to_move_does_not_start` | `store.py` | `self.addr != self.end` | `True` |
| <a id="m-eth"></a>eth | `test_ethernet.py::test_a_frame_goes_out_in_one_burst_with_its_crc` | `model.py` | `if sm.cod_tx_flip and enabled` | `if False and enabled` |
| <a id="m-ethframe"></a>ethFrame | `test_ethernet_rx.py::test_pin_27_is_up_from_the_start_of_a_frame_to_its_end` | `model.py` | `self.mrx[1] == MRX_DATA if` | `False if` |
| <a id="m-ethgap"></a>ethGap | `test_ping_store.py::test_third_request_while_second_unread` | `model.py` | `self.mrx_bit if mrx` | `0 if mrx` |
| <a id="m-ethlimit"></a>ethLimit | `test_ethernet.py::test_a_short_frame_is_padded_and_a_long_one_refused` | `model.py` | `if sm.cod_tx_flip and enabled` | `if False and enabled` |
| <a id="m-ethpulse"></a>ethPulse | `test_ethernet.py::test_a_link_pulse_every_13_ms_while_nothing_is_sent` | `model.py` | `wait_stall and sm.wdt_en` | `wait_stall and False` |
| <a id="m-ethrx"></a>ethRx | `test_ethernet_rx.py::test_a_frame_arrives` | `model.py` | `self.mrx_bit if mrx` | `0 if mrx` |
| <a id="m-ethtx"></a>ethTx | `test_store.py::test_an_ethernet_frame_of_full_size_goes_out_of_the_store_from_one_machine` | `store.py` | `self.tx.word = self._memory(TX_BANK)[addr]` | `self.tx.word = self._memory(TX_BANK)[addr % 512]` |
| <a id="m-exact"></a>exact | `test_watchdog_ticks.py::test_watchdog_takes_the_vector_on_the_requested_tick` | `model.py` | `sm.wdt_cnt >= sm.wdt_limit` | `sm.wdt_cnt > sm.wdt_limit` |
| <a id="m-exec_valid"></a>exec_valid | `test_register_claims.py::test_debug_fields` | `model.py` | `int(sm.exec_valid) << 25` | `0` |
| <a id="m-execctrl"></a>EXECCTRL | `test_register_claims.py::test_machine_words` | `model.py` | `if off == R.SM_EXECCTRL:` | `if False:` |
| <a id="m-execdelay"></a>execDelay | `test_register_claims.py::test_measured` | `model.py` | `exec_new is not None and not self.measured` | `exec_new is not None` |
| <a id="m-execread"></a>execRead | `test_register_claims.py::test_measured` | `model.py` | `sm.exec_valid and not self.measured else` | `sm.exec_valid else` |
| <a id="m-extctrl"></a>EXTCTRL | `test_register_claims.py::test_machine_words` | `model.py` | `if off == R.SM_EXTCTRL:` | `if False:` |
| <a id="m-fair"></a>fair | `test/page_pins.py / fair_through_spi` | `mimic_store.v` | `fair_pages && pg_busy` | `0 && pg_busy` |
| <a id="m-fairidle"></a>fairIdle | `test_register_claims.py::test_fair_deadlines` | `store.py` | `first = 0` | `first = self.pg_sm` |
| <a id="m-fairlimit"></a>fairLimit | `test_register_claims.py::test_fair_deadlines` | `store.py` | `if port_free and self.refill:` | `if port_free and self.refill and not self.pg_busy:` |
| <a id="m-filter"></a>filter | `test/filter_frames.py / select_gap` | `mimic_core.v` | `assign hostfilt    = ~syscfg[SYSCFG_HOSTFILT_OFF_LSB]` | `assign hostfilt = 0` |
| <a id="m-firstseed"></a>firstSeed | `test_crc.py::test_start_words_are_independent_and_reloaded_only_on_enable` | `model.py` | `if flags & 4:` | `if False:` |
| <a id="m-flushpush"></a>flushPush | `package[flush]` | `mimic_fifo.v` | `if (flush) begin` | `if (flush && !rx_push) begin` |
| <a id="m-flushrx"></a>flushRX | `test_register_claims.py::test_fifo_fields` | `model.py` | `self.rx.clear()` | `pass` |
| <a id="m-flushtx"></a>flushTX | `test_register_claims.py::test_fifo_fields` | `model.py` | `self.tx.clear()` | `pass` |
| <a id="m-forced"></a>forced | `test_register_claims.py::test_measured` | `model.py` | `if not (self.measured and sm.forced):` | `if True:` |
| <a id="m-frac"></a>frac | `test_register_claims.py::test_fraction` | `model.py` | `sm.div_late if self.measured` | `sm.div_late if False` |
| <a id="m-fracedge"></a>fracEdge | `test_register_claims.py::test_fraction` | `model.py` | `sm.div_frac = sm.div_late = 0` | `sm.div_late = 0` |
| <a id="m-full"></a>full | `test/test_store_chip.py / wide_stream_through_the_pins` | `mimic_store.v` | `&& !tx_full[tx_sm]` | delete |
| <a id="m-hdlcrx"></a>hdlcRx | `test_hdlc.py::test_frames_arrive_with_the_chip_s_verdict` | `model.py` | `poly if fb else 0` | `0` |
| <a id="m-hdlctx"></a>hdlcTx | `test_hdlc.py::test_frames_as_the_definition_has_them` | `model.py` | `stuffed = coded and` | `stuffed = False and` |
| <a id="m-host_gap"></a>host_gap | `package[host_gap]` | `mimic_store.v` | `h_we && !own && seq_target && \|ew` | `1'b0` |
| <a id="m-hostpriority"></a>hostPriority | `test_register_claims.py::test_store_bus_priority` | `store.py` | `if host_bus is None and not waiting` | `if not waiting` |
| <a id="m-hostreplace"></a>hostReplace | `test_host_write_waits.py::test_a_new_access_takes_the_waiting_write_s_place` | `store.py` | `self.wait is not None and bus is None` | `self.wait is not None` |
| <a id="m-hostwait"></a>hostWait | `test_host_write_waits.py::test_a_write_at_every_clock_of_a_swap` | `store.py` | `if (self.waits and` | `if (False and` |
| <a id="m-id"></a>id | `test/filter_frames.py / filter_frames` | `mimic_core.v` | `bus_rdata = ID_VALUE` | `bus_rdata = 0` |
| <a id="m-imask"></a>imask | `package[modes]` | `mimic_core.v` | `imem_mask <= {N_SM{1'b1}}` | `imem_mask <= 1` |
| <a id="m-imem_data"></a>IMEM_DATA | `test_register_claims.py::test_debug_fields` | `model.py` | `if addr == R.DBG_CFGINFO:` | `if addr in (R.DBG_CFGINFO, R.IMEM_DATA):` |
| <a id="m-input"></a>input | `test_silicon_readings.py::test_when_each_instruction_sees_a_pin` | `model.py` | `phys = self.input_stage` | `phys = phys` |
| <a id="m-input_sync_bypass"></a>INPUT_SYNC_BYPASS | `test_register_claims.py::test_registers` | `model.py` | `if addr == R.INPUT_SYNC_BYPASS:` | `if False and addr == R.INPUT_SYNC_BYPASS:` |
| <a id="m-inte"></a>INTE | `test_register_claims.py::test_registers` | `model.py` | `if addr == R.INTE:` | `if False and addr == R.INTE:` |
| <a id="m-intr"></a>intr | `test_register_claims.py::test_registers` | `model.py` | `(self.irq & 0xF) << 8` | `0` |
| <a id="m-inv"></a>inv | `test_pin_match.py::test_the_inversion_of_inputs_comes_first` | `model.py` | `return value ^ self.in_inv` | `return value` |
| <a id="m-irq"></a>irq | `test/test.py / host_interrupt_pin` | `mimic_core.v` | `intr & inte` | `intr` |
| <a id="m-irq_clear"></a>irq_clear | `test_register_claims.py::test_registers` | `model.py` | `host["irq_clear"] = data & 0xFF` | `host["irq_clear"] = 0` |
| <a id="m-irq_force"></a>irq_force | `test_register_claims.py::test_registers` | `model.py` | `host["irq_force"] = data & 0xFF` | `host["irq_force"] = 0` |
| <a id="m-irqafter"></a>irqAfter | `test_register_claims.py::test_watchdog_irq_delay` | `model.py` | `e.nxt.update(pc=sm.wdt_vec, phase=False` | `e.nxt.update(delay=0, pc=sm.wdt_vec, phase=False` |
| <a id="m-irqdelay"></a>irqDelay | `test_register_claims.py::test_watchdog_irq_delay` | `model.py` | `if waiting and sm.wdt_en and due:` | `if False:` |
| <a id="m-irqrelease"></a>irqRelease | `test_silicon_readings.py::test_release_of_irq_wait` | `model.py` | `if self.measured and sm.phase and not sm.forced:` | `if False:` |
| <a id="m-isr_cnt"></a>isr_cnt | `test_register_claims.py::test_debug_fields` | `model.py` | `return (sm.isr_cnt` | `return (0` |
| <a id="m-joinarrival"></a>joinArrival | `test_register_claims.py::test_join_at_bus` | `model.py` | `if (jt, jr) != (f.join_tx, f.join_rx):` | `if (jt, jr) != (f.join_tx, f.join_rx) and "tx_push" not in host:` |
| <a id="m-joinstable"></a>joinStable | `test_register_claims.py::test_join_at_bus` | `model.py` | `if (jt, jr) != (f.join_tx, f.join_rx):` | `if True:` |
| <a id="m-lasttx"></a>lastTX | `test_register_claims.py::test_narrow_last_word` | `store.py` | `self.tx.have = not self.tx.wide` | `self.tx.have = False` |
| <a id="m-latchoe"></a>latchOe | `test_register_claims.py::test_debug_fields` | `model.py` | `return self.pad_oe` | `return 0` |
| <a id="m-latchout"></a>latchOut | `test_register_claims.py::test_debug_fields` | `model.py` | `return self.pad_out` | `return 0` |
| <a id="m-level"></a>level | `test_register_claims.py::test_fifo_fields` | `model.py` | `(8 * k + 4)` | `(8 * k + 3)` |
| <a id="m-levelsrx"></a>levelsRx | `test_coder.py::test_receive_with_stuffing_on_levels` | `model.py` | `and not self.cod_levels and not mrx` | `and not mrx` |
| <a id="m-levelstx"></a>levelsTx | `test_coder.py::test_transmit_with_stuffing_on_levels` | `model.py` | `0 if stuffed else int(data == sm.cod_tx_level)` | `data` |
| <a id="m-link0"></a>link0 | `test_fifo_link.py::test_it_is_a_chain_and_machine_0_is_its_first_link` | `model.py` | `if i == 0:` | `if False:` |
| <a id="m-linkflush"></a>linkFlush | `package[link_flush]` | `mimic_core.v` | `& ~fifo_flush[g]` | delete |
| <a id="m-linkhold"></a>linkHold | `test/host_reads.py / a_linked_machine_reads_too` | `mimic_core.v` | `& ~rx_held[PREV]` | delete |
| <a id="m-linkhost"></a>linkHost | `package[link]` | `mimic_core.v` | `& ~host_txf[g]` | delete |
| <a id="m-linkpop"></a>linkPop | `test/host_reads.py / a_linked_machine_reads_too` | `mimic_core.v` | `& ~host_rxf[PREV]` | delete |
| <a id="m-linkrate"></a>linkRate | `test_fifo_link.py::test_a_word_a_clock` | `model.py` | `if (sm.txlink and` | `if (False and` |
| <a id="m-linktx"></a>linkTX | `test_fifo_link.py::test_the_host_keeps_its_access` | `model.py` | `host.get("txf_wr") != i` | `True` |
| <a id="m-logclear"></a>logClear | `test_register_claims.py::test_log_limit` | `model.py` | `nxt["wdt_cnt"] = 0` | `nxt["wdt_cnt"] = sm.wdt_cnt` |
| <a id="m-logmax"></a>logMax | `test_register_claims.py::test_log_limit` | `model.py` | `min(_bits(s.extctrl, 24, 5), 23)` | `min(_bits(s.extctrl, 24, 5), 22)` |
| <a id="m-lookdata"></a>lookData | `package[lookup]` | `mimic_store.v` | `{ans, ans}` | `{16'd0, ans}` |
| <a id="m-lookdelivery"></a>lookDelivery | `package[lookup]` | `mimic_store.v` | `ans_have && !tx_full[rx_sm]` | `ans_have && !tx_full[rx_sm] && last_rd != F_LOOK` |
| <a id="m-lookstop"></a>lookStop | `test_store_lookup.py::test_the_register_and_stopping` | `store.py` | `self.look or self.wide or` | `self.wide or` |
| <a id="m-lookup"></a>lookup | `test_store_lookup.py::test_the_answer_takes_four_clocks` | `store.py` | `and not self.rx.ans_have:` | `and False:` |
| <a id="m-lookupflush"></a>lookupFlush | `package[lookup_flush]` | `mimic_fifo.v` | `if (flush) begin` | `if (flush && !tx_push) begin` |
| <a id="m-lookupmask"></a>lookupMask | `test_store_lookup.py::test_only_the_address_bits_count` | `store.py` | `(self.rx.word & (WORDS - 1))` | `(self.rx.word & (WORDS - 2))` |
| <a id="m-lookuprep"></a>lookupRep | `test_store_lookup.py::test_a_program_reads_the_word_it_names` | `store.py` | `word << 16` | `word << 15` |
| <a id="m-loop"></a>loop | `test_pin_match.py::test_jmp_pin_takes_it_and_the_chips_own_pads_count` | `model.py` | `if self.syscfg & 1:` | `if False:` |
| <a id="m-lowfirst"></a>lowFirst | `test_register_claims.py::test_page_turns` | `store.py` | `i = (first + offset) % n` | `i = (first - offset - 1) % n` |
| <a id="m-manch"></a>manch | `test_register_claims.py::test_manchester` | `model.py` | `if not e.w_used:` | `if True:` |
| <a id="m-manchpol"></a>manchPol | `test_register_claims.py::test_manchester` | `model.py` | `level = data ^ 1` | `level = data` |
| <a id="m-manchss"></a>manchSS | `test_register_claims.py::test_manchester` | `model.py` | `rotl32(3, sm.out_base) & ~e.pins_mask` | `rotl32(3, sm.out_base)` |
| <a id="m-manchstall"></a>manchStall | `test_register_claims.py::test_manchester` | `model.py` | `if sm.cod_tx_flip and enabled` | `if sm.cod_tx_flip and not e.stalled and enabled` |
| <a id="m-mask"></a>mask | `test_register_claims.py::test_registers` | `model.py` | `self.iw_mask >> i` | `0` |
| <a id="m-match"></a>match | `test_pin_match.py::test_every_pad_counts_alone_and_with_all_the_others` | `model.py` | `mask = config >> R.PIN_MATCH_MASK_LSB` | `mask = config >> R.PIN_MATCH_MASK_LSB & 0x7fff` |
| <a id="m-matchb"></a>matchB | `test/match_pins.py / shared_address` | `mimic_core.v` | `match_b_q, aux_send_bit` | `1'b0, aux_send_bit` |
| <a id="m-matchboth"></a>matchBoth | `package[match]` | `mimic_core.v` | `match_b_q, aux_send_bit` | `1'b0, aux_send_bit` |
| <a id="m-matchbypass"></a>matchBypass | `package[match]` | `mimic_core.v` | `raw_in & sync_bypass` | `sync1 & sync_bypass` |
| <a id="m-matchreset"></a>matchReset | `test_pin_match.py::test_the_register_reads_back_and_starts_at_nothing` | `model.py` | `mask != 0 and (pins ^ config)` | `(pins ^ config)` |
| <a id="m-matchstage"></a>matchStage | `package[match]` | `mimic_core.v` | `? input_stage : sampled` | `? sampled : sampled` |
| <a id="m-miss"></a>miss | `test/host_reads.py / the_word_that_follows_an_empty_read` | `mimic_core.v` | `&& !rx_miss[g]` | delete |
| <a id="m-modbus"></a>modbus | `test_modbus.py::test_the_device_answers_reads_and_writes` | `model.py` | `poly if fb else 0` | `0` |
| <a id="m-modbustimer"></a>modbusTimer | `test_modbus.py::test_what_ends_a_frame` | `model.py` | `sm.wdt_cnt >> sm.wdt_log2` | `sm.wdt_cnt >> 0` |
| <a id="m-mode"></a>mode | `package[modes]` | `mimic_core.v` | `& PIO_COMPAT_WMASK[7:0]` | delete |
| <a id="m-mov"></a>mov | `test_output_controls.py::test_reserved_mov_uses_both_operations` | `model.py` | `if mop == 3 and` | `if False and` |
| <a id="m-mrxadj"></a>mrxAdj | `test_mrx_track.py::test_compare_windows_on_identical_independent_edges` | `model.py` | `adjust if take else 0` | `0` |
| <a id="m-mrxadj2"></a>mrxAdj2 | `test_register_claims.py::test_mrx_boundaries` | `model.py` | `24 <= q < 44` | `24 <= q < 43` |
| <a id="m-mrxend"></a>mrxEnd | `test_register_claims.py::test_mrx_retention` | `model.py` | `or got == "start"` | `or got in ("start","end")` |
| <a id="m-mrxlatest"></a>mrxLatest | `test_register_claims.py::test_mrx_retention` | `model.py` | `if isinstance(got, tuple):` | `if isinstance(got, tuple) and not self.mrx_valid:` |
| <a id="m-mrxonly"></a>mrxOnly | `package[receiver]` | `mimic_core.v` | `.MRX(g == 0)` | `.MRX(1)` |
| <a id="m-mrxphase"></a>mrxPhase | `test_mrx_track.py::test_compare_windows_on_identical_independent_edges` | `model.py` | `q + 5 +` | `q + 4 +` |
| <a id="m-mrxreset"></a>mrxReset | `test_register_claims.py::test_mrx_retention` | `model.py` | `or got == "start"` | delete |
| <a id="m-mrxstart"></a>mrxStart | `test_register_claims.py::test_mrx_boundaries` | `model.py` | `elif x and alt >= 6:` | `elif x and alt >= 7:` |
| <a id="m-mrxwait"></a>mrxWait | `package[receiver]` | `mimic_sm.v` | `if (mrx_wait)` | `if (0)` |
| <a id="m-narrow1"></a>narrow1 | `package[narrow]` | `mimic_spi.v` | `{4{rx_byte}}` | `{24'd0,rx_byte}` |
| <a id="m-narrow2"></a>narrow2 | `package[narrow]` | `mimic_spi.v` | `bus_wdata[31:24] <= rx_byte; end` | `bus_wdata[31:24] <= 0; end` |
| <a id="m-narrowtop"></a>narrowTop | `package[narrow]` | `mimic_spi.v` | `is_fifo && rx_top` | `1'b0` |
| <a id="m-nrzirx"></a>nrziRx | `test_coder.py::test_receive_undoes_it_with_a_clock_that_is_off` | `model.py` | `same if self.cod_nrzi else level` | `level` |
| <a id="m-oldmap"></a>oldMap | `package[old_map]` | `mimic_core.v` | `.setup(sw_setup & sw_mine & (sw_off == A_SM_PINCTRL))` | `.setup(sw_go & sw_mine & (sw_off == A_SM_PINCTRL))` |
| <a id="m-oldpoly"></a>oldPoly | `package[old_poly]` | `mimic_crc.v` | `setb ? poly_b : poly_a` | `setb ? poly_b : (sw_setup && sw_addr == A_CRC_POLY_A ? sw_data : poly_a)` |
| <a id="m-oldside"></a>oldSide | `package[old_side]` | `mimic_core.v` | `.setup(sw_setup & sw_mine & (sw_off == A_SM_PINCTRL))` | `.setup(sw_go & sw_mine & (sw_off == A_SM_PINCTRL))` |
| <a id="m-oldtop"></a>oldTop | `package[old_top]` | `mimic_store.v` | `n_rx_word = rx_top[rx_sm] ?` | `n_rx_word = ((seq_setup && seq_addr == A_SM_BASE+A_SM_EXTCTRL) ? seq_data[10] : rx_top[rx_sm]) ?` |
| <a id="m-order"></a>order | `test/test_store_chip.py / wide_stream_through_the_pins` | `mimic_store.v` | `tx_wide ? tx_low` | `tx_wide ? tx_word` |
| <a id="m-osr_cnt"></a>osr_cnt | `test_register_claims.py::test_debug_fields` | `model.py` | `sm.osr_cnt << 8` | `0` |
| <a id="m-over"></a>over | `test_register_claims.py::test_fifo_fields` | `model.py` | `R.FDEBUG_TXOVER_LSB + i` | `R.FDEBUG_TXOVER_LSB + 0` |
| <a id="m-ownerctl"></a>ownerCtl | `test_crc.py::test_the_unit_belongs_to_the_machine_that_switched_it_on` | `model.py` | `if was & 1 and self.crc_owner != i:` | `if False:` |
| <a id="m-pad"></a>pad | `test_output_controls.py::test_padding_hides_only_the_virtual_inputs` | `model.py` | `1 << R.PIO_COMPAT_PAD_INPUTS_LSB` | `0` |
| <a id="m-pad_in_inv"></a>PAD_IN_INV | `test_register_claims.py::test_registers` | `model.py` | `if addr == R.PAD_IN_INV:` | `if False and addr == R.PAD_IN_INV:` |
| <a id="m-pad_oe_inv"></a>PAD_OE_INV | `test_register_claims.py::test_registers` | `model.py` | `if addr == R.PAD_OE_INV:` | `if False and addr == R.PAD_OE_INV:` |
| <a id="m-pad_out_inv"></a>PAD_OUT_INV | `test_register_claims.py::test_registers` | `model.py` | `if addr == R.PAD_OUT_INV:` | `if False and addr == R.PAD_OUT_INV:` |
| <a id="m-page_time"></a>page_time | `package[page_time]` | `mimic_store.v` | `n_pg_word = pg_word + 6'd1` | `n_pg_word = pg_word + 6'd2` |
| <a id="m-pagecost"></a>pageCost | `test_register_claims.py::test_write_contention` | `store.py` | `if port_free and self.pg_busy` | `if False and self.pg_busy` |
| <a id="m-pagedelay"></a>pageDelay | `test_register_claims.py::test_page_turns` | `store.py` | `self.pg_word == PAGE_WORDS and` | `self.pg_word == PAGE_WORDS - 1 and` |
| <a id="m-pagehold"></a>pageHold | `test_register_claims.py::test_page_turns` | `store.py` | `self.hold \|= 1 << i` | `self.hold \|= 1` |
| <a id="m-parity"></a>parity | `package[streams]` | `mimic_store.v` | `h_wdata[0] == h_wdata[16]` | `1'b1` |
| <a id="m-partial"></a>partial | `test_register_claims.py::test_partial_page` | `store.py` | `return (was & ~mask) \| (val & mask)` | `return (val & mask)` |
| <a id="m-peek"></a>peek | `test_pull_peek.py::test_only_one_reserved_encoding_changes` | `model.py` | `e.pop = not peek` | `e.pop = True` |
| <a id="m-peekauto"></a>peekAuto | `test_pull_peek.py::test_peek_reloads_even_when_autopull_has_filled_the_osr` | `model.py` | `osr_cnt == 0 and not peek` | `osr_cnt == 0` |
| <a id="m-pendingtx"></a>pendingTX | `test_register_claims.py::test_narrow_last_word` | `store.py` | `self.tx.run or self.tx.have` | `self.tx.run` |
| <a id="m-pgbank"></a>pgBank | `test_store_banks.py::test_a_page_in_progress_is_wholly_from_one_bank` | `store.py` | `self._memory(PAGE_BANK)[addr]` | `self.mem[addr]` |
| <a id="m-pgbusy"></a>pgBusy | `test_register_claims.py::test_page_contents` | `store.py` | `(self.hold & _mask(n))` | `0` |
| <a id="m-pgdata"></a>pgData | `test_register_claims.py::test_page_contents` | `store.py` | `self.swaps += 1` | `self.swaps += 1; core.sm[self.pg_sm].isr = 0` |
| <a id="m-pgen"></a>pgEn | `test_store.py::test_without_the_bit_the_page_pins_are_not_there` | `store.py` | `self.pages_en[i] = on` | `self.pages_en[i] = True` |
| <a id="m-pghold"></a>pgHold | `test_store.py::test_a_machine_asked_for_again_during_its_swap_stays_held_until_its_turn` | `store.py` | `if not self.pend[self.pg_sm]:` | `if True:` |
| <a id="m-pgjump"></a>pgJump | `test_register_claims.py::test_page_contents` | `store.py` | `JMP_0 = 0x0000` | `JMP_0 = 0x0001` |
| <a id="m-pgjump0"></a>pgJump0 | `package[page]` | `mimic_store.v` | `c_wdata = 32'd0` | `c_wdata = 32'd1` |
| <a id="m-pglast"></a>pgLast | `test_register_claims.py::test_page_contents` | `store.py` | `self.pg_page * PAGE_WORDS + self.pg_word` | `self.pg_page * PAGE_WORDS + min(30, self.pg_word)` |
| <a id="m-pgorder"></a>pgOrder | `test_register_claims.py::test_port_order` | `store.py` | `if port_free and self.pg_busy` | `if port_free and not self.rx.have and self.pg_busy` |
| <a id="m-pgother"></a>pgOther | `test_store.py::test_the_other_machines_do_not_notice_a_swap` | `store.py` | `core.sm_enable = enable & ~self.hold` | `core.sm_enable = 0 if self.hold else enable` |
| <a id="m-pgpriority"></a>pgPriority | `test_store.py::test_two_machines_ask_at_once_and_are_served_in_turn` | `store.py` | `i = (first + offset) % n` | `i = (first - offset - 1) % n` |
| <a id="m-pgptr"></a>pgPtr | `test_store.py::test_the_host_swaps_a_page_and_keeps_its_own_place_in_the_program_memories` | `store.py` | `core.imem_ptr, core.imem_mask = swap_ptr` | `pass` |
| <a id="m-pgqueue"></a>pgQueue | `test_register_claims.py::test_page_contents` | `store.py` | `self.swaps += 1` | `self.swaps += 1; core.fifo[self.pg_sm].flush()` |
| <a id="m-pgwins"></a>pgWins | `package[page]` | `mimic_store.v` | `if (own && h_we && h_addr == A_PAGE_LOAD)` | `if (own && h_we && h_addr == A_PAGE_LOAD && !n_pend[h_wdata[9:8]])` |
| <a id="m-phase"></a>phase | `test_register_claims.py::test_debug_fields` | `model.py` | `int(sm.phase) << 26` | `0` |
| <a id="m-pin_match"></a>PIN_MATCH | `test_register_claims.py::test_registers` | `model.py` | `if addr == R.PIN_MATCH:` | `if False and addr == R.PIN_MATCH:` |
| <a id="m-pin_match_b"></a>PIN_MATCH_B | `test_register_claims.py::test_registers` | `model.py` | `if addr == R.PIN_MATCH_B:` | `if False and addr == R.PIN_MATCH_B:` |
| <a id="m-pinctrl"></a>PINCTRL | `test_register_claims.py::test_machine_words` | `model.py` | `if off == R.SM_PINCTRL:` | `if False:` |
| <a id="m-quadr"></a>quadR | `package[quad]` | `mimic_spi.v` | `rd_q[2:0]` | `3'd0` |
| <a id="m-quadrelease"></a>quadRelease | `package[quad]` | `mimic_spi.v` | `selected && nib && !rw` | `!csn_s[1] && nib && !rw` |
| <a id="m-quadw"></a>quadW | `package[quad]` | `mimic_spi.v` | `dq_s[5:3], mosi_q` | `3'd0, mosi_q` |
| <a id="m-qualify"></a>qualify | `test_output_controls.py::test_all_selectors_before_mapping` | `model.py` | `not sm.inline_out` | `True` |
| <a id="m-readbyteaddr"></a>readByteAddr | `test_store_lookup.py::test_how_much_time_is_to_spare` | `store.py` | `self.rx.bytes else` | `False else` |
| <a id="m-refill"></a>refill | `test_register_claims.py::test_measured` | `model.py` | `out_past = self.measured and` | `out_past = False and` |
| <a id="m-refillorder"></a>refillOrder | `test_register_claims.py::test_port_order` | `store.py` | `if port_free and self.refill:` | `if port_free and self.refill and not self.pg_busy:` |
| <a id="m-resample"></a>resample | `test_defined_behaviour.py::test_rule1_in_autopush_with_rx_full_runs_again` | `model.py` | `data = src & _mask(n)` | `data = (src if not sm.autopush or not self.fdebug else 0) & _mask(n)` |
| <a id="m-resetptr"></a>resetPtr | `package[reset_store]` | `mimic_store.v` | `refill <= 1'b0;  ahead_q` | `refill <= 1'b1;  ahead_q` |
| <a id="m-restart"></a>restart | `test_register_claims.py::test_debug_fields` | `model.py` | `if (restart >> i) & 1:` | `if False:` |
| <a id="m-retry"></a>retry | `test_usb_retry.py::test_control_repeats_just_the_missing_packet` | `model.py` | `if e.crc_sent:` | `if False:` |
| <a id="m-route"></a>route | `test/dual_crc_pins.py / simultaneous_words` | `mimic_core.v` | `crc_route <= h_wdata[N_SM-1:0]` | `crc_route <= 0` |
| <a id="m-rx6"></a>rx6 | `test_coder.py::test_receive_undoes_it_with_a_clock_that_is_off` | `model.py` | `dropped = self._cod_stuff_due(sm, "rx") or bool(end)` | `dropped = bool(end)` |
| <a id="m-rxbank"></a>rxBank | `test_store_banks.py::test_a_program_looks_up_a_byte_in_the_other_bank` | `store.py` | `self._memory(RX_BANK)[addr >> 1]` | `self.mem[addr >> 1]` |
| <a id="m-rxcap"></a>rxCap | `test_ethernet_store_rx.py::test_frame_over_spi[1518-100-3.5]` | `store.py` | `self.rx.addr = (self.rx.addr + 1) % WORDS` | `self.rx.addr = (self.rx.addr + 1) % 759` |
| <a id="m-rxdrift"></a>rxDrift | `test_ethernet_rx.py::test_the_senders_clock_is_not_ours` | `model.py` | `q in (7, 0, 1, 2)` | `q in (0, 1)` |
| <a id="m-rxend"></a>rxEnd | `test_register_claims.py::test_stream_wrap_and_rate` | `store.py` | `self.rx.addr = (self.rx.addr + 1) % WORDS` | `self.rx.addr = (self.rx.addr + 1) % 1023` |
| <a id="m-rxeop"></a>rxEOP | `test_usb_device.py::test_a_whole_control_transfer` | `model.py` | `and not cod_levels:` | `and False:` |
| <a id="m-rxfcs"></a>rxFcs | `test_ethernet_rx.py::test_a_frame_with_a_wrong_crc_is_given_as_bad` | `model.py` | `self.crc == self.crc_res[self.crc_set]` | `True` |
| <a id="m-rxfull"></a>rxFull | `test_register_claims.py::test_fifo_fields` | `model.py` | `len(s.rx) >= s.rx_depth` | `len(s.rx) > s.rx_depth` |
| <a id="m-rxhalf"></a>rxHalf | `test_ethernet_rx.py::test_any_phase_of_our_clock_against_the_line` | `model.py` | `self.mrx_n1 = (raw_mid >> mrx_pair) & 1` | `self.mrx_n1 = 0` |
| <a id="m-rxlimit"></a>rxLimit | `test_register_claims.py::test_study_capacity` | `store.py` | `self.addr != self.end` | `True` |
| <a id="m-rxlookup"></a>rxLookup | `test_register_claims.py::test_lookup_order` | `store.py` | `if port_free and self.rx.have and self.rx.look` | `if False and self.rx.have and self.rx.look` |
| <a id="m-rxorder"></a>rxOrder | `test_register_claims.py::test_port_order` | `store.py` | `if port_free and self.rx.have and (not` | `if port_free and not self.tx.run and self.rx.have and (not` |
| <a id="m-rxreadback"></a>rxReadback | `test_register_claims.py::test_lookup_order` | `store.py` | `self.rx.have = self.rx.wr = False` | `self.rx.have = self.rx.wr = False; self.rx.addr = 0` |
| <a id="m-rxserial"></a>rxSerial | `test_register_claims.py::test_lookup_order` | `store.py` | `return not rx.have` | `return True` |
| <a id="m-rxstale"></a>rxStale | `test_register_claims.py::test_port_order` | `store.py` | `stale = addr == self.ptr` | `stale = False` |
| <a id="m-rxwrites"></a>rxWrites | `test_register_claims.py::test_lookup_order` | `store.py` | `if self.rx.writes and r >> LOOK_WRITE_LSB & 1:` | `if False:` |
| <a id="m-selfedge"></a>selfEdge | `package[self]` | `mimic_sm.v` | `& ~in0_driven` | delete |
| <a id="m-sendauto"></a>sendAuto | `test_register_claims.py::test_crc_send` | `model.py` | `if sm.autopull and not osr_written` | `if sm.autopull and not e.crc_sent and not osr_written` |
| <a id="m-senddata"></a>sendData | `test_register_claims.py::test_crc_send` | `model.py` | `if e.crc_sent:` | `if e.crc_sent or e.crc_bit >= 0:` |
| <a id="m-sendinv"></a>sendInv | `test_register_claims.py::test_crc_send` | `model.py` | `data = unit.crc_send_bit` | `data = unit.crc >> 31` |
| <a id="m-sendnostall"></a>sendNoStall | `test_register_claims.py::test_crc_send` | `model.py` | `if not crc_send and not stuffed` | `if not stuffed` |
| <a id="m-sendosr"></a>sendOSR | `test_register_claims.py::test_crc_send` | `model.py` | `e.crc_sent = True` | `e.crc_sent = True; osr_cnt = 1` |
| <a id="m-seq"></a>seq | `test_register_claims.py::test_sequencer_window` | `model.py` | `(0, 2, 0)[self.sw_stage]` | `(0, 0, 0)[self.sw_stage]` |
| <a id="m-seqlate"></a>seqLate | `test_register_claims.py::test_sequencer_window` | `model.py` | `if self.sw_stage == 1:` | `if self.sw_stage == 2:` |
| <a id="m-shiftctrl"></a>SHIFTCTRL | `test_register_claims.py::test_machine_words` | `model.py` | `if off == R.SM_SHIFTCTRL:` | `if False:` |
| <a id="m-side"></a>side | `test_isa_claims.py::test_side_set_selects_a_store_page` | `store.py` | `if count and not sm.side_pindir:` | `if False:` |
| <a id="m-sm_addr"></a>SM_ADDR | `test_register_claims.py::test_registers` | `model.py` | `if off == R.SM_ADDR:` | `if False and off == R.SM_ADDR:` |
| <a id="m-sm_dbg_x"></a>SM_DBG_X | `test_register_claims.py::test_registers` | `model.py` | `if off == R.SM_DBG_X:` | `if False and off == R.SM_DBG_X:` |
| <a id="m-sm_dbg_y"></a>SM_DBG_Y | `test_register_claims.py::test_registers` | `model.py` | `if off == R.SM_DBG_Y:` | `if False and off == R.SM_DBG_Y:` |
| <a id="m-sm_instr"></a>SM_INSTR | `test_register_claims.py::test_registers` | `model.py` | `if off == R.SM_INSTR:` | `if False and off == R.SM_INSTR:` |
| <a id="m-sourceflush"></a>sourceFlush | `package[source_flush]` | `mimic_core.v` | `& ~fifo_flush[PREV]` | delete |
| <a id="m-spiaudio"></a>spiAudio | `test_spi_four_lines.py::test_an_audio_stream_of_the_held_out_round_can_be_kept_fed` | `spi.py` | `// 4` | `// 2` |
| <a id="m-spiendian"></a>spiEndian | `test_spi_four_lines.py::test_the_words_arrive_whichever_way_they_travel` | `spi.py` | `int.from_bytes(chunk, "little")` | `int.from_bytes(chunk, "big")` |
| <a id="m-spifast"></a>spiFast | `test_spi_fast_writes.py::test_with_the_spike_filter_on_a_write_takes_six_clocks_to_a_bit` | `spi.py` | `8 * 6)` | `8 * 5)` |
| <a id="m-spifour"></a>spiFour | `test_spi_four_lines.py::test_the_words_arrive_whichever_way_they_travel` | `spi.py` | `if self.nib_r and` | `if False and` |
| <a id="m-spike"></a>spike | `test/filter_frames.py / one_spike_inside_a_level_of_the_clock` | `mimic_spi.v` | `(!filter \|\| sck_s[2] == sck_s[1])` | `1'b1` |
| <a id="m-spimode"></a>spiMode | `test_spi_four_lines.py::test_the_bus_follows_what_is_written_to_syscfg` | `spi.py` | `self.nib_w = bool` | `self.nib_w = False and bool` |
| <a id="m-spipoll"></a>spiPoll | `test_spi_fast_writes.py::test_reads_keep_the_ordinary_clock_and_the_status_byte` | `spi.py` | `return (tx_not_full << 4) \| rx_not_empty` | `return 0` |
| <a id="m-spireg"></a>spiReg | `test_spi_four_lines.py::test_every_other_register_stays_on_one_line` | `model.py` | `return sm.exec_instr if sm.exec_valid` | `return 0 if True` |
| <a id="m-spitop"></a>spiTop | `test_spi_four_lines.py::test_four_lines_and_the_faster_clock_together` | `spi.py` | `// 4` | `// 2` |
| <a id="m-stale"></a>stale | `test_store_write.py::test_the_host_reads_what_a_program_just_wrote` | `store.py` | `stale = addr == self.ptr` | `stale = False` |
| <a id="m-stall"></a>stall | `test_usb_device.py::test_a_stall_ends_at_the_next_setup_without_help` | `model.py` | `sm.statirq and` | `False and` |
| <a id="m-startset"></a>startSet | `test_crc.py::test_start_words_are_independent_and_reloaded_only_on_enable` | `model.py` | `self.crc_en and self.crc_was_en` | `self.crc_en` |
| <a id="m-stat"></a>stat | `test_usb_device.py::test_status_held_by_an_irq_flag` | `model.py` | `sm.statirq and` | `False and` |
| <a id="m-status"></a>status | `test/filter_frames.py / filter_frames` | `mimic_core.v` | `fifo_status = intr[7:0]` | `fifo_status = 0` |
| <a id="m-sticky"></a>sticky | `test_output_controls.py::test_lower_write_survives_hidden_and_restart_releases` | `model.py` | `if sm.sticky and sm.held` | `if False and sm.held` |
| <a id="m-storeram"></a>storeRam | `test_store_write.py::test_the_times_the_example_states` | `store.py` | `self.rx.have and (not self.rx.look or self.rx.wr)` | `self.rx.have and not self.rx.look` |
| <a id="m-streamflush"></a>streamFlush | `package[stream_flush]` | `mimic_fifo.v` | `if (flush) begin` | `if (flush && !tx_push) begin` |
| <a id="m-stuffjump"></a>stuffJump | `test_coder.py::test_transmit_is_nrzi_with_stuff_bits_and_the_loop_count_holds` | `model.py` | `and self._cod_stuff_due(sm):` | `and False:` |
| <a id="m-stufftx"></a>stuffTx | `test_coder.py::test_transmit_is_nrzi_with_stuff_bits_and_the_loop_count_holds` | `model.py` | `stuffed = coded and` | `stuffed = False and` |
| <a id="m-sync"></a>sync | `test_pin_match.py::test_how_late_from_the_pad` | `model.py` | `self.sync1 & ~self.sync_bypass` | `self.sync0 & ~self.sync_bypass` |
| <a id="m-syscfg"></a>SYSCFG | `test_register_claims.py::test_registers` | `model.py` | `if addr == R.SYSCFG:` | `if False and addr == R.SYSCFG:` |
| <a id="m-turns"></a>turns | `test_register_claims.py::test_page_turns` | `store.py` | `if self.fair_pages:` | `if False:` |
| <a id="m-twobanks"></a>twoBanks | `test_store_banks.py::test_all_2048_words_are_distinct` | `store.py` | `return self.upper if` | `return self.mem if` |
| <a id="m-txbank"></a>txBank | `test_store_banks.py::test_a_stalled_pair_keeps_its_bank` | `store.py` | `self._memory(TX_BANK)[addr]` | `self.mem[addr]` |
| <a id="m-txdup"></a>txDup | `test_register_claims.py::test_port_order` | `store.py` | `low \| (self.tx.word << 16)` | `low` |
| <a id="m-txfull"></a>txFull | `test_register_claims.py::test_fifo_fields` | `model.py` | `len(s.tx) >= s.tx_depth` | `len(s.tx) > s.tx_depth` |
| <a id="m-txidle"></a>txIdle | `test_coder.py::test_transmit_is_nrzi_with_stuff_bits_and_the_loop_count_holds` | `model.py` | `cod_idle, 0, 0` | `1-cod_idle, 0, 0` |
| <a id="m-txlinkboth"></a>txlinkBoth | `test_fifo_link.py::test_words_cross_in_order_and_nothing_is_lost_under_back_pressure` | `model.py` | `and not self.fifo[i].tx_full` | delete |
| <a id="m-txrate"></a>txRate | `test_register_claims.py::test_stream_wrap_and_rate` | `store.py` | `if port_free and self.tx.run` | `if self.cycle % 3 and port_free and self.tx.run` |
| <a id="m-txstall"></a>txStall | `test_register_claims.py::test_debug_fields` | `model.py` | `R.FDEBUG_TXSTALL_LSB + i` | `R.FDEBUG_TXSTALL_LSB` |
| <a id="m-txstop"></a>txStop | `test_register_claims.py::test_stream_wrap_and_rate` | `store.py` | `if self.addr == self.end:` | `if False:` |
| <a id="m-uart"></a>uart | `test_fresh_reader.py::test_register_table_is_the_front_page_uart_transaction_log` | `host.py` | `0x11111111 << sm` | `0x11111110 << sm` |
| <a id="m-under"></a>under | `test_register_claims.py::test_fifo_fields` | `model.py` | `R.FDEBUG_RXUNDER_LSB + i` | `R.FDEBUG_RXUNDER_LSB + 0` |
| <a id="m-usb"></a>usb | `test_usb_device.py::test_a_whole_control_transfer` | `model.py` | `if (sm.txlink and` | `if (False and` |
| <a id="m-usbaddress"></a>usbAddress | `test_usb_device.py::test_the_new_address_is_answered_with_the_driver_asleep` | `model.py` | `if (sm.txlink and` | `if (False and` |
| <a id="m-usbcrc"></a>usbCrc | `test_usb_device.py::test_a_damaged_data_packet_gets_no_answer` | `model.py` | `self.crc == self.crc_res[self.crc_set]` | `True` |
| <a id="m-usbend"></a>usbEnd | `test_usb_device.py::test_a_payload_may_end_in_any_bits` | `model.py` | `and self._cod_stuff_due(sm):` | `and self._cod_stuff_due(sm) and hi != isa.JMP_Y_DEC:` |
| <a id="m-usbenum"></a>usbEnum | `test_usb_device.py::test_a_host_enumerates_the_device[0.0-2400]` | `model.py` | `sm.statirq and` | `False and` |
| <a id="m-usbreport"></a>usbReport | `test_usb_reports.py::test_choose_between_two_ready_packets` | `model.py` | `sm.statirq and` | `False and` |
| <a id="m-usbreset"></a>usbReset | `test_usb_device.py::test_three_looks_on_three_ends_of_packet` | `model.py` | `v \|= int(on) << R.VPIN_LINE` | `v \|= 0` |
| <a id="m-v0dirs"></a>v0dirs | `test_register_claims.py::test_measured` | `model.py` | `if not self.v0:` | `if True:` |
| <a id="m-v0wait"></a>v0wait | `test_register_claims.py::test_measured` | `model.py` | `not (self.v0 and src == 3)` | `True` |
| <a id="m-veto"></a>veto | `test_usb_device.py::test_a_setup_holds_back_the_packet_queued_before_it` | `model.py` | `sm.statirq and` | `False and` |
| <a id="m-watch"></a>watch | `package[timeouts]` | `mimic_sm.v` | `wdt_cnt[wdt_log2]` | `(wdt_cnt == 0)` |
| <a id="m-watchclr"></a>watchClr | `package[timeouts]` | `mimic_core.v` | `dbg_wdt     & ~` | `dbg_wdt     \|` |
| <a id="m-watchexact"></a>watchExact | `package[timeouts]` | `mimic_sm.v` | `wdt_cnt[11:0] >=` | `wdt_cnt[11:0] >` |
| <a id="m-watchmax"></a>watchMax | `test_register_claims.py::test_last_tick` | `model.py` | `sm.wdt_cnt + 1, 0xFFFFFF` | `sm.wdt_cnt + 1, 0x7FFFFF` |
| <a id="m-watchready"></a>watchReady | `test_register_claims.py::test_last_tick` | `model.py` | `stall = wait_stall = level != pol` | `stall = wait_stall = True` |
| <a id="m-wdtlimit"></a>wdtLimit | `test_register_claims.py::test_debug_fields` | `model.py` | `data & 0xFFFFFF` | `data & 0x7FFFFF` |
| <a id="m-wdtmanchester"></a>wdtManchester | `test_ethernet_rx.py::test_a_frame_arrives` | `model.py` | `if coded and mrx and not self.mrx_valid:` | `if False:` |
| <a id="m-wdtpin"></a>wdtPin | `test_watchdog_ticks.py::test_watchdog_takes_the_vector_on_the_requested_tick` | `model.py` | `R.FDEBUG_WDT_LSB + i` | `R.FDEBUG_WDT_LSB + 0` |
| <a id="m-wdtpow"></a>wdtPow | `test_isa_claims.py::test_watchdog_decides_on_the_tick_after_four_stalls` | `model.py` | `sm.wdt_cnt >> sm.wdt_log2` | `(sm.wdt_cnt + 1) >> sm.wdt_log2` |
| <a id="m-widebad"></a>wideBad | `test_wide_tx.py::test_no_half_entry_on_bad_count_or_restart` | `store.py` | `if self.wide and (self.end - self.addr) % 2:` | `if False:` |
| <a id="m-wideptr"></a>widePtr | `test_wide_tx.py::test_a_pair_stays_live_until_delivered` | `store.py` | `self.addr = (self.addr + 1) % WORDS` | `self.addr = (self.addr + 2) % WORDS` |
| <a id="m-wideturn"></a>wideTurn | `test_wide_tx.py::test_a_full_turn_from_an_odd_address_and_a_stop` | `store.py` | `self.look or self.wide or` | `self.look or` |
| <a id="m-wrap"></a>wrap | `test_register_claims.py::test_registers` | `model.py` | `(self.imem_ptr + 1) % self.imem_size` | `0` |
| <a id="m-wraphost"></a>wrapHost | `test_store.py::test_the_host_reads_back_what_it_wrote_and_the_address_wraps` | `store.py` | `(self.ptr + 1) % WORDS` | `(self.ptr + 1) % 1023` |
| <a id="m-writeaddr"></a>writeAddr | `test_store_write.py::test_a_program_writes_the_word_it_names` | `store.py` | `("rx_store", self.rx.addr)` | `("rx_store", 0)` |
| <a id="m-writelatency"></a>writeLatency | `test_store_write.py::test_the_word_is_in_the_store_two_clocks_after_the_push` | `store.py` | `not self.rx.look or self.rx.wr` | `not self.rx.look` |
| <a id="m-writes"></a>writes | `test_store_write.py::test_the_bit_needs_the_look_up_and_whole_words` | `store.py` | `self.look and not self.bytes and bool` | `bool` |
| <a id="m-writetop"></a>writeTop | `test_store_write.py::test_the_word_s_layout_does_not_follow_hostrx_top` | `store.py` | `True, r & 0xFFFF, (r >> 16)` | `True, self.rx.word, (r >> 16)` |
