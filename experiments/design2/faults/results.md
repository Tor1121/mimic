# Planted faults in the two-feature chip

**Of 161 planted hardware faults, 1 does not build, the
checks now catch 156 and 4 cannot change behaviour.**
Standing checks caught 154. New tests caught 2 more.
Machine-checked proofs support all 4 remaining
verdicts. None rest on reading the code. The earlier 72
equivalence verdicts all still hold. They form a separate list.

Each edit counts once. A build failure comes first. Next comes a
failed check. Where the checks find nothing, equality has to be
proved. A check of internal state can detect a change that software
cannot see. The receiver output comparison also passed for
row 57. We count that row once as detected.

| Scope | Planted | Do not build | Caught before new tests | Additional catches | Equivalent | Unresolved |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `mimic_core.v` | 56 | 1 | 54 | 1 | 0 | 0 |
| `mimic_mrx.v` | 103 | 0 | 98 | 1 | 4 | 0 |
| `mimic_regs.vh` | 2 | 0 | 2 | 0 | 0 | 0 |
| Two-feature diff | 161 | 1 | 154 | 2 | 4 | 0 |

[How to rerun](README.md) · [Recorded checks and changed file hashes](evidence.json)

The base is `c4a2562` on main. The candidate source is
`9ee3be291a15e3c1265f8ba729b41dde86263eca`. Each test passed on a clean copy before we
tried it on an edit. We stopped each series at its first witness.
This gives one way to catch an edit. It does not list every possible
way. The standing checks include the ones shipped with the two changes.

**What the two new catches mean**

* Row 2 makes virtual pin 30 read one at reset with an empty mask.
  The [core read](reset.sv) sees the error. The [release proof](release.py)
  shows that it clears on the next rising edge without changing any
  external output or enable.
* Row 91 lets a damaged preamble start a frame. A [one-instruction
  program](preamble.sv) reports it on output 4 at clock 40. This
  difference reaches a package pin.

A counterexample must start at reset. A failure to complete induction
and a time limit earn no credit. The short induction attempt was
inconclusive on 21 edits. The table reports only a definite
witness or a proof.

## Changed lines

Each place gives the file, line and column in the candidate. A test
name ends in the storage type. A property name without a storage
type checks the receiver directly. Both new host tests and the two pin
tests run with both storage types. Cycle counts start at the beginning
of that test. Wave clocks start at zero after SPI setup.

| Row | Place | Single edit | Check or verdict | Witness |
| ---: | --- | --- | --- | --- |
| 1 | mimic_core.v:140:13 | `! removed` | `two_matches.two_matches.flop` | `assert 0 == 1` |
| 2 | mimic_core.v:140:34 | `1'b0 -> 1'b1` | New bus test | `reset.sv:24 PINS[30] at release: 1, expected 0` |
| 3 | mimic_core.v:141:47 | `!= -> ==` | `two_matches.two_matches.flop` | `assert 1 == 0` |
| 4 | mimic_core.v:141:50 | `16'd0 -> 16'd1` | `two_matches.two_matches.flop` | `assert 1 == 0` |
| 5 | mimic_core.v:142:27 | `&& -> \|\|` | `two_matches.two_matches.flop` | `assert 1 == 0` |
| 6 | mimic_core.v:142:37 | `^ -> &` | `two_matches.two_matches.flop` | `assert 1 == 0` |
| 7 | mimic_core.v:142:58 | `& -> \|` | `two_matches.two_matches.flop` | `assert 0 == 1` |
| 8 | mimic_core.v:142:80 | `== -> !=` | `two_matches.two_matches.flop` | `assert 1 == 0` |
| 9 | mimic_core.v:142:83 | `16'd0 -> 16'd1` | `two_matches.two_matches.flop` | `assert 0 == 1` |
| 10 | mimic_core.v:144:25 | `1'b0 -> 1'b1` | `two_matches.two_matches.flop` | `cycle 5: bus_rdata[0x0d]: rtl=0x8000306d model=0x306d` |
| 11 | mimic_core.v:144:42 | `2'd0 -> 2'd1` | `two_matches.two_matches.flop` | `cycle 5: bus_rdata[0x0d]: rtl=0x1000306d model=0x306d` |
| 12 | mimic_core.v:383:41 | `== -> !=` | `test_collisions.pins.flop` | `cycle 2: state mismatch` |
| 13 | mimic_core.v:383:56 | `\|\| -> &&` | `two_matches.two_matches.flop` | `assert 0 == 33594224` |
| 14 | mimic_core.v:383:68 | `== -> !=` | `test_collisions.pins.flop` | `cycle 2: state mismatch` |
| 15 | mimic_core.v:387:21 | `&& -> \|\|` | `test_collisions.pins.flop` | `cycle 2: state mismatch` |
| 16 | mimic_core.v:405:30 | `& -> \|` | `two_matches.two_matches.flop` | `cycle 5: bus_rdata[0x0d]: rtl=0x7a65 model=0x306d` |
| 17 | mimic_core.v:405:41 | `== -> !=` | `two_matches.two_matches.flop` | `cycle 5: bus_rdata[0x0d]: rtl=0x7a65 model=0x306d` |
| 18 | mimic_core.v:405:82 | `& -> \|` | `two_matches.two_matches.latch` | `cycle 5: bus_rdata[0x0d]: rtl=0x7a65 model=0x306d` |
| 19 | mimic_core.v:405:93 | `== -> !=` | `two_matches.two_matches.latch` | `cycle 5: bus_rdata[0x0d]: rtl=0x7a65 model=0x306d` |
| 20 | mimic_core.v:414:30 | `& -> \|` | `test_collisions.pins.flop` | `cycle 3: state mismatch` |
| 21 | mimic_core.v:414:41 | `== -> !=` | `test_collisions.pins.flop` | `cycle 3: state mismatch` |
| 22 | mimic_core.v:414:76 | `& -> \|` | `test_collisions.pins.latch` | `cycle 3: state mismatch` |
| 23 | mimic_core.v:414:87 | `== -> !=` | `test_collisions.pins.latch` | `cycle 3: state mismatch` |
| 24 | mimic_core.v:417:30 | `& -> \|` | `test_collisions.pins.flop` | `cycle 3: state mismatch` |
| 25 | mimic_core.v:417:41 | `== -> !=` | `test_collisions.pins.flop` | `cycle 3: state mismatch` |
| 26 | mimic_core.v:417:75 | `& -> \|` | `test_collisions.pins.latch` | `cycle 3: state mismatch` |
| 27 | mimic_core.v:417:86 | `== -> !=` | `test_collisions.pins.latch` | `cycle 3: state mismatch` |
| 28 | mimic_core.v:420:30 | `& -> \|` | `test_collisions.pins.flop` | `cycle 4: state mismatch` |
| 29 | mimic_core.v:420:41 | `== -> !=` | `test_collisions.pins.flop` | `cycle 4: state mismatch` |
| 30 | mimic_core.v:420:75 | `& -> \|` | `test_collisions.pins.latch` | `cycle 4: state mismatch` |
| 31 | mimic_core.v:420:86 | `== -> !=` | `test_collisions.pins.latch` | `cycle 4: state mismatch` |
| 32 | mimic_core.v:423:30 | `& -> \|` | `test_collisions.pins.flop` | `cycle 3: state mismatch` |
| 33 | mimic_core.v:423:41 | `== -> !=` | `test_collisions.pins.flop` | `cycle 3: state mismatch` |
| 34 | mimic_core.v:423:74 | `& -> \|` | `test_collisions.pins.latch` | `cycle 3: state mismatch` |
| 35 | mimic_core.v:423:85 | `== -> !=` | `test_collisions.pins.latch` | `cycle 3: state mismatch` |
| 36 | mimic_core.v:426:30 | `& -> \|` | `two_matches.two_matches.flop` | `assert 4255528 == 0` |
| 37 | mimic_core.v:426:41 | `== -> !=` | `two_matches.two_matches.flop` | `assert 4255528 == 0` |
| 38 | mimic_core.v:426:76 | `& -> \|` | `two_matches.two_matches.latch` | `assert 4255528 == 0` |
| 39 | mimic_core.v:426:87 | `== -> !=` | `two_matches.two_matches.latch` | `assert 4255528 == 0` |
| 40 | mimic_core.v:433:29 | `& -> \|` | `test_lockstep.random_lockstep.flop` | `seed 1 (crc): cycle 481: state mismatch` |
| 41 | mimic_core.v:436:13 | `! removed` | Does not build | `Async reset \rst_n yields non-constant value 2'mm for signal \mrx_clock.` |
| 42 | mimic_core.v:436:34 | `2'd0 -> 2'd1` | `mrx_track.clock_tracking.flop` | `cycle 0: bus_rdata[0x69]: rtl=0x1 model=0x0` |
| 43 | mimic_core.v:437:14 | `if (wr_glob && bus_addr == A_MRX_CLOCK && !m) -> if (1'b0)` | `mrx_track.clock_tracking.flop` | `cycle 4: bus_rdata[0x69]: rtl=0x0 model=0x2` |
| 44 | mimic_core.v:437:14 | `if (wr_glob && bus_addr == A_MRX_CLOCK && !m) -> if (1'b1)` | `mrx_track.clock_tracking.flop` | `cycle 4: bus_rdata[0x69]: rtl=0x0 model=0x2` |
| 45 | mimic_core.v:437:26 | `&& -> \|\|` | `mrx_track.clock_tracking.flop` | `cycle 4: bus_rdata[0x69]: rtl=0x0 model=0x2` |
| 46 | mimic_core.v:437:38 | `== -> !=` | `mrx_track.clock_tracking.flop` | `cycle 4: bus_rdata[0x69]: rtl=0x0 model=0x2` |
| 47 | mimic_core.v:437:53 | `&& -> \|\|` | `mrx_track.clock_tracking.flop` | `cycle 4: bus_rdata[0x69]: rtl=0x0 model=0x2` |
| 48 | mimic_core.v:437:56 | `! removed` | `mrx_track.clock_tracking.flop` | `cycle 4: bus_rdata[0x69]: rtl=0x0 model=0x2` |
| 49 | mimic_core.v:439:37 | `== -> !=` | `mrx_track.clock_tracking.flop` | `cycle 4: bus_rdata[0x69]: rtl=0x0 model=0x2` |
| 50 | mimic_core.v:439:40 | `32'd2 -> 32'd3` | `mrx_track.clock_tracking.flop` | `cycle 4: bus_rdata[0x69]: rtl=0x0 model=0x2` |
| 51 | mimic_core.v:473:25 | `& -> \|` | `test_collisions.flags.flop` | `cycle 1: state mismatch` |
| 52 | mimic_core.v:473:27 | `~ removed` | `test_collisions.flags.flop` | `cycle 3: state mismatch` |
| 53 | mimic_core.v:473:41 | `\| -> &` | `test_isa_encodings.irq_index_aliases.flop` | `cycle 12: state mismatch` |
| 54 | mimic_core.v:473:58 | `\| -> &` | `test_collisions.flags.flop` | `cycle 2: state mismatch` |
| 55 | mimic_core.v:473:72 | `\| -> &` | `test_collisions.flags.flop` | `cycle 2: state mismatch` |
| 56 | mimic_core.v:547:51 | `30'd0 -> 30'd1` | `mrx_track.clock_tracking.flop` | `cycle 0: bus_rdata[0x69]: rtl=0x4 model=0x0` |
| 57 | mimic_mrx.v:52:41 | `3'd0 -> 3'd1` | `mrx_track.clock_tracking.flop` | `assert 1 == 0` |
| 58 | mimic_mrx.v:55:21 | `1'b0 -> 1'b1` | `mrx_track` | `mrx_track_props.v:28.9` |
| 59 | mimic_mrx.v:55:34 | `1'b0 -> 1'b1` | `mrx_track` | `mrx_track_props.v:27.9` |
| 60 | mimic_mrx.v:59:43 | `~ removed` | `mrx_track` | `mrx_track_props.v:31.29` |
| 61 | mimic_mrx.v:59:59 | `3'd0 -> 3'd1` | `mrx_track` | `mrx_track_props.v:31.29` |
| 62 | mimic_mrx.v:60:35 | `3'd5 -> 3'd4` | `mrx_track` | `mrx_track_props.v:31.29` |
| 63 | mimic_mrx.v:60:42 | `3'd1 -> 3'd0` | `mrx48` | `mrx48_props.v:23.27` |
| 64 | mimic_mrx.v:60:61 | `3'd0 -> 3'd1` | `mrx_track` | `mrx_track_props.v:31.29` |
| 65 | mimic_mrx.v:64:17 | `if (track) -> if (1'b0)` | `mrx_track` | `mrx_track_props.v:33.13` |
| 66 | mimic_mrx.v:64:17 | `if (track) -> if (1'b1)` | `mrx48` | `mrx48_props.v:25.13` |
| 67 | mimic_mrx.v:65:36 | `== -> !=` | `mrx_track` | `mrx_track_props.v:34.13` |
| 68 | mimic_mrx.v:65:43 | `&& -> \|\|` | `mrx_track.clock_tracking.flop` | `cycle 89: state mismatch` |
| 69 | mimic_mrx.v:65:52 | `< -> >=` | `mrx_track` | `mrx_track_props.v:34.13` |
| 70 | mimic_mrx.v:65:54 | `3'd6 -> 3'd7` | `mrx_track.clock_tracking.flop` | `cycle 89: state mismatch` |
| 71 | mimic_mrx.v:66:48 | `> -> <=` | `mrx_track` | `mrx_track_props.v:34.13` |
| 72 | mimic_mrx.v:66:50 | `6'd18 -> 6'd19` | `mrx_track.clock_tracking.flop` | `cycle 80: state mismatch` |
| 73 | mimic_mrx.v:66:56 | `&& -> \|\|` | `mrx_track` | `mrx_track_props.v:34.13` |
| 74 | mimic_mrx.v:66:65 | `< -> >=` | `mrx_track` | `mrx_track_props.v:34.13` |
| 75 | mimic_mrx.v:66:67 | `6'd30 -> 6'd31` | `mrx_track` | `mrx_track_props.v:33.13` |
| 76 | mimic_mrx.v:67:48 | `> -> <=` | `mrx_track.clock_tracking.flop` | `cycle 93: state mismatch` |
| 77 | mimic_mrx.v:67:50 | `6'd12 -> 6'd13` | `mrx_track.clock_tracking.flop` | `cycle 89: state mismatch` |
| 78 | mimic_mrx.v:67:56 | `&& -> \|\|` | `mrx_track.clock_tracking.flop` | `cycle 89: state mismatch` |
| 79 | mimic_mrx.v:67:65 | `< -> >=` | `mrx_track.clock_tracking.flop` | `cycle 89: state mismatch` |
| 80 | mimic_mrx.v:67:67 | `6'd36 -> 6'd37` | `mrx_track.clock_tracking.flop` | `cycle 4199: state mismatch` |
| 81 | mimic_mrx.v:68:31 | `&& -> \|\|` | `mrx_track` | `mrx_track_props.v:33.13` |
| 82 | mimic_mrx.v:68:34 | `! removed` | `mrx_track` | `mrx_track_props.v:33.13` |
| 83 | mimic_mrx.v:68:42 | `&& -> \|\|` | `mrx_track` | `mrx_track_props.v:33.13` |
| 84 | mimic_mrx.v:68:45 | `! removed` | `mrx_track` | `mrx_track_props.v:33.13` |
| 85 | mimic_mrx.v:69:21 | `if (outside) -> if (1'b0)` | `mrx_track` | `mrx_track_props.v:34.13` |
| 86 | mimic_mrx.v:69:21 | `if (outside) -> if (1'b1)` | `mrx_track` | `mrx_track_props.v:34.13` |
| 87 | mimic_mrx.v:70:25 | `if (!s_seen && (acquire ? phase <= 6'd23 : p) -> if (1'b0)` | `mrx_track.clock_tracking.flop` | `cycle 1443: state mismatch` |
| 88 | mimic_mrx.v:70:25 | `if (!s_seen && (acquire ? phase <= 6'd23 : p) -> if (1'b1)` | `mrx_track` | `mrx_track_props.v:39.18` |
| 89 | mimic_mrx.v:70:29 | `! removed` | `mrx_track` | `mrx_track_props.v:39.18` |
| 90 | mimic_mrx.v:70:37 | `&& -> \|\|` | `mrx_track` | `mrx_track_props.v:39.18` |
| 91 | mimic_mrx.v:70:60 | `6'd23 -> 6'd22` | New pin test | `preamble.sv:54 wave 0 clock 40 output 4 gave 1 expected 0` |
| 92 | mimic_mrx.v:70:77 | `6'd17 -> 6'd16` | `mrx_track.clock_tracking.flop` | `cycle 3243: state mismatch` |
| 93 | mimic_mrx.v:72:34 | `1'b0 -> 1'b1` | `mrx_track` | `mrx_track_props.v:34.13` |
| 94 | mimic_mrx.v:73:30 | `if (mid) -> if (1'b0)` | `mrx_track` | `mrx_track_props.v:34.13` |
| 95 | mimic_mrx.v:73:30 | `if (mid) -> if (1'b1)` | `mrx_track` | `mrx_track_props.v:34.13` |
| 96 | mimic_mrx.v:74:34 | `1'b1 -> 1'b0` | `mrx_track` | `mrx_track_props.v:34.13` |
| 97 | mimic_mrx.v:76:33 | `&& -> \|\|` | `mrx_track` | `mrx_track_props.v:33.13` |
| 98 | mimic_mrx.v:76:42 | `>= -> <` | `mrx_track` | `mrx_track_props.v:33.13` |
| 99 | mimic_mrx.v:76:45 | `6'd24 -> 6'd25` | Equivalent | Induction on the paired receivers |
| 100 | mimic_mrx.v:76:51 | `&& -> \|\|` | `mrx_track` | `mrx_track_props.v:33.13` |
| 101 | mimic_mrx.v:76:60 | `< -> >=` | `mrx_track` | `mrx_track_props.v:33.13` |
| 102 | mimic_mrx.v:76:62 | `6'd44 -> 6'd45` | `mrx_track.clock_tracking.flop` | `cycle 73: state mismatch` |
| 103 | mimic_mrx.v:77:33 | `&& -> \|\|` | `mrx_track` | `mrx_track_props.v:33.13` |
| 104 | mimic_mrx.v:77:42 | `> -> <=` | `mrx_track.clock_tracking.flop` | `cycle 64: state mismatch` |
| 105 | mimic_mrx.v:77:44 | `6'd4 -> 6'd5` | `mrx_track.clock_tracking.flop` | `cycle 208: state mismatch` |
| 106 | mimic_mrx.v:77:49 | `&& -> \|\|` | `mrx_track` | `mrx_track_props.v:33.13` |
| 107 | mimic_mrx.v:77:58 | `< -> >=` | `mrx_track` | `mrx_track_props.v:33.13` |
| 108 | mimic_mrx.v:77:60 | `6'd24 -> 6'd25` | Equivalent | Induction on the paired receivers |
| 109 | mimic_mrx.v:78:37 | `+ -> -` | `mrx_track` | `mrx_track_props.v:33.13` |
| 110 | mimic_mrx.v:78:48 | `6'd6 -> 6'd7` | `mrx_track` | `mrx_track_props.v:33.13` |
| 111 | mimic_mrx.v:78:62 | `6'd4 -> 6'd5` | `mrx_track.clock_tracking.flop` | `cycle 117: state mismatch` |
| 112 | mimic_mrx.v:78:69 | `6'd5 -> 6'd4` | `mrx_track` | `mrx_track_props.v:33.13` |
| 113 | mimic_mrx.v:81:54 | `== -> !=` | `mrx_track` | `mrx_track_props.v:33.13` |
| 114 | mimic_mrx.v:81:57 | `2'b11 -> 2'b10` | `mrx_track` | `mrx_track_props.v:33.13` |
| 115 | mimic_mrx.v:81:65 | `2'b00 -> 2'b1` | `mrx_track` | `mrx_track_props.v:33.13` |
| 116 | mimic_mrx.v:83:26 | `if (fast) -> if (1'b0)` | `mrx48` | `mrx48_props.v:25.13` |
| 117 | mimic_mrx.v:83:26 | `if (fast) -> if (1'b1)` | `mrx` | `mrx_props.v:28.13` |
| 118 | mimic_mrx.v:84:31 | `&& -> \|\|` | `mrx48` | `mrx48_props.v:25.13` |
| 119 | mimic_mrx.v:84:38 | `>= -> <` | `mrx48` | `mrx48_props.v:25.13` |
| 120 | mimic_mrx.v:84:41 | `4'd7 -> 4'd6` | `mrx48` | `mrx48_props.v:25.13` |
| 121 | mimic_mrx.v:84:46 | `&& -> \|\|` | `mrx48` | `mrx48_props.v:25.13` |
| 122 | mimic_mrx.v:84:56 | `4'd12 -> 4'd13` | Equivalent | Induction on the paired receivers |
| 123 | mimic_mrx.v:85:21 | `if (!mid && age >= 4'd12) -> if (1'b0)` | `mrx48.both_clocks.flop` | `cycle 1113: state mismatch` |
| 124 | mimic_mrx.v:85:21 | `if (!mid && age >= 4'd12) -> if (1'b1)` | `mrx48` | `mrx48_props.v:26.13` |
| 125 | mimic_mrx.v:85:25 | `! removed` | `mrx48.both_clocks.flop` | `cycle 1113: state mismatch` |
| 126 | mimic_mrx.v:85:30 | `&& -> \|\|` | `mrx48` | `mrx48_props.v:26.13` |
| 127 | mimic_mrx.v:85:37 | `>= -> <` | `mrx48` | `mrx48_props.v:26.13` |
| 128 | mimic_mrx.v:85:40 | `4'd12 -> 4'd13` | `mrx48.both_clocks.flop` | `cycle 1113: state mismatch` |
| 129 | mimic_mrx.v:87:43 | `4'd1 -> 4'd0` | `mrx48` | `mrx48_props.v:29.13` |
| 130 | mimic_mrx.v:87:54 | `+ -> -` | `mrx48` | `mrx48_props.v:27.13` |
| 131 | mimic_mrx.v:87:56 | `4'd1 -> 4'd0` | `mrx48` | `mrx48_props.v:27.13` |
| 132 | mimic_mrx.v:89:21 | `if (s_q == 3'd3) -> if (1'b0)` | `mrx` | `mrx_props.v:30.13` |
| 133 | mimic_mrx.v:89:21 | `if (s_q == 3'd3) -> if (1'b1)` | `mrx` | `mrx_props.v:30.13` |
| 134 | mimic_mrx.v:89:29 | `== -> !=` | `mrx` | `mrx_props.v:30.13` |
| 135 | mimic_mrx.v:89:32 | `3'd3 -> 3'd2` | `mrx` | `mrx_props.v:30.13` |
| 136 | mimic_mrx.v:90:25 | `if (!s_seen) -> if (1'b0)` | `mrx48.both_clocks.flop` | `cycle 2440: state mismatch` |
| 137 | mimic_mrx.v:90:25 | `if (!s_seen) -> if (1'b1)` | `mrx` | `mrx_props.v:25.13` |
| 138 | mimic_mrx.v:90:29 | `! removed` | `mrx` | `mrx_props.v:25.13` |
| 139 | mimic_mrx.v:92:34 | `1'b0 -> 1'b1` | `mrx` | `mrx_props.v:30.13` |
| 140 | mimic_mrx.v:94:21 | `if (mid) -> if (1'b0)` | `mrx` | `mrx_props.v:30.13` |
| 141 | mimic_mrx.v:94:21 | `if (mid) -> if (1'b1)` | `mrx` | `mrx_props.v:30.13` |
| 142 | mimic_mrx.v:95:34 | `1'b1 -> 1'b0` | `mrx` | `mrx_props.v:30.13` |
| 143 | mimic_mrx.v:96:31 | `+ -> -` | `mrx` | `mrx_props.v:28.13` |
| 144 | mimic_mrx.v:96:39 | `&& -> \|\|` | `mrx` | `mrx_props.v:28.13` |
| 145 | mimic_mrx.v:96:46 | `== -> !=` | `mrx` | `mrx_props.v:28.13` |
| 146 | mimic_mrx.v:96:49 | `3'd2 -> 3'd3` | `test_ethernet_store_chip.full_size_ethernet_frame_into_the_store.flop` | `poll_raw() returned 30 bytes and a bad FCS` |
| 147 | mimic_mrx.v:96:57 | `3'd0 -> 3'd1` | `test_ethernet_store_chip.full_size_ethernet_frame_into_the_store.flop` | `poll_raw() returned 30 bytes and a bad FCS` |
| 148 | mimic_mrx.v:96:69 | `&& -> \|\|` | `mrx` | `mrx_props.v:28.13` |
| 149 | mimic_mrx.v:96:76 | `== -> !=` | `mrx` | `mrx_props.v:28.13` |
| 150 | mimic_mrx.v:96:79 | `3'd7 -> 3'd6` | `mrx` | `mrx_props.v:28.13` |
| 151 | mimic_mrx.v:96:87 | `3'd2 -> 3'd3` | `mrx` | `mrx_props.v:28.13` |
| 152 | mimic_mrx.v:96:94 | `3'd1 -> 3'd0` | `mrx` | `mrx_props.v:28.13` |
| 153 | mimic_mrx.v:141:43 | `!= -> ==` | `mrx48` | `mrx48_props.v:23.27` |
| 154 | mimic_mrx.v:141:49 | `&& -> \|\|` | `mrx` | `mrx_props.v:23.29` |
| 155 | mimic_mrx.v:142:40 | `!= -> ==` | `mrx_track` | `mrx_track_props.v:31.29` |
| 156 | mimic_mrx.v:142:46 | `&& -> \|\|` | `mrx48` | `mrx48_props.v:23.27` |
| 157 | mimic_mrx.v:145:5 | `assign { = ~(...)` | `mrx_track` | `mrx_track_props.v:26.9` |
| 158 | mimic_mrx.v:147:5 | `assign { = ~(...)` | `mrx_track` | `mrx_track_props.v:26.9` |
| 159 | mimic_mrx.v:161:25 | `3'd0 -> 3'd1` | Equivalent | Induction on the paired receivers |
| 160 | mimic_regs.vh:45:35 | `7'h67 -> 7'h66` | `two_matches.two_matches.flop` | `assert 0 == 33594224` |
| 161 | mimic_regs.vh:46:33 | `7'h69 -> 7'h68` | `mrx_track.clock_tracking.flop` | `cycle 4: bus_rdata[0x69]: rtl=0x0 model=0x2` |

## What did a longer search find?

We also followed the original receiver assertions for up to
128 half steps from reset on the 21 edits where the
short receiver proof did not close. This found 21 failures
with traces. This search changes the engine and depth. None of its
results adds a catch to the totals. A blank result would tell us
only that no counterexample appeared within the bound.

| Row | Assertion | Half step |
| ---: | --- | ---: |
| 68 | `mrx_track_props.v:34.13` | 61 |
| 70 | `mrx_track_props.v:34.13` | 61 |
| 72 | `mrx_track_props.v:36.25` | 25 |
| 76 | `mrx_track_props.v:34.13` | 59 |
| 77 | `mrx_track_props.v:34.13` | 61 |
| 78 | `mrx_track_props.v:34.13` | 57 |
| 79 | `mrx_track_props.v:34.13` | 57 |
| 80 | `mrx_track_props.v:34.13` | 57 |
| 87 | `mrx_track_props.v:36.25` | 17 |
| 91 | `mrx_track_props.v:36.25` | 27 |
| 92 | `mrx_track_props.v:36.25` | 73 |
| 102 | `mrx_track_props.v:33.13` | 31 |
| 104 | `mrx_track_props.v:33.13` | 13 |
| 105 | `mrx_track_props.v:33.13` | 23 |
| 111 | `mrx_track_props.v:33.13` | 13 |
| 123 | `mrx48_props.v:26.13` | 15 |
| 125 | `mrx48_props.v:33.17` | 15 |
| 128 | `mrx48_props.v:26.13` | 15 |
| 136 | `mrx_props.v:25.13` | 13 |
| 146 | `mrx_props.v:28.13` | 13 |
| 147 | `mrx_props.v:28.13` | 13 |

## Can the receiver outputs tell us which copy is faulty?

**98 of the 103 receiver edits changed a frame
flag, a valid flag or a valid bit.** The first 38,136
clocks exposed 95. Another
432 clocks covered the missing boundary
cases. The 5 quiet copies passed induction. None of these
extra runs changes the totals at the top.

The [input generator](outputs.py) names each waveform. Phase 1 shifts
it by half a clock. Count from clock 0 of that waveform. The three
bits, left to right, are frame, valid and data. Ignore the last bit
when valid is zero. These signals are at the receiver boundary, inside
the chip. Each row gives the first difference in input order.

<details>
<summary>All 98 receiver witnesses</summary>

| Row | Mode | Wave | Phase | Clock | Clean | Planted |
| ---: | ---: | --- | ---: | ---: | --- | --- |
| 58 | 0 | reader waiting | 0 | 34 | `110` | `100` |
| 59 | 0 | marker | 0 | 0 | `000` | `010` |
| 60 | 0 | marker | 0 | 29 | `100` | `000` |
| 61 | 0 | all but first by 4 | 0 | 31 | `000` | `100` |
| 62 | 2 | edge 1 by 2 | 0 | 60 | `001` | `101` |
| 63 | 0 | edge 1 by -1 | 0 | 29 | `100` | `000` |
| 64 | 2 | all but first by -1 | 1 | 60 | `101` | `001` |
| 65 | 2 | marker | 0 | 35 | `100` | `000` |
| 66 | 0 | marker | 0 | 29 | `100` | `000` |
| 67 | 2 | edge 1 by 3 | 0 | 35 | `100` | `000` |
| 68 | 2 | edge 8 by 3 | 0 | 36 | `000` | `100` |
| 69 | 2 | edge 1 by 3 | 0 | 35 | `100` | `000` |
| 70 | 2 | edge 8 by 3 | 0 | 36 | `000` | `100` |
| 71 | 2 | marker | 0 | 35 | `100` | `000` |
| 72 | 2 | phase 19 | 0 | 33 | `000` | `100` |
| 73 | 2 | marker | 0 | 35 | `100` | `000` |
| 74 | 2 | marker | 0 | 35 | `100` | `000` |
| 75 | 2 | edge 1 by -4 | 0 | 35 | `100` | `000` |
| 76 | 2 | marker | 0 | 35 | `100` | `000` |
| 77 | 2 | edge 1 by 2 | 0 | 60 | `001` | `101` |
| 78 | 2 | marker | 0 | 35 | `100` | `000` |
| 79 | 2 | marker | 0 | 35 | `100` | `000` |
| 80 | 2 | edge 10 by -2 | 0 | 43 | `111` | `100` |
| 81 | 2 | marker | 0 | 35 | `100` | `000` |
| 82 | 2 | marker | 0 | 35 | `100` | `000` |
| 83 | 2 | marker | 0 | 35 | `100` | `000` |
| 84 | 2 | marker | 0 | 35 | `100` | `000` |
| 85 | 2 | marker | 0 | 35 | `100` | `000` |
| 86 | 2 | marker | 0 | 35 | `100` | `000` |
| 87 | 2 | marker | 0 | 60 | `001` | `101` |
| 88 | 2 | marker | 0 | 35 | `100` | `000` |
| 89 | 2 | marker | 0 | 35 | `100` | `000` |
| 90 | 2 | marker | 0 | 35 | `100` | `000` |
| 91 | 2 | gap | 0 | 39 | `000` | `100` |
| 92 | 2 | all but first by -1 | 0 | 60 | `001` | `101` |
| 93 | 2 | marker | 0 | 35 | `100` | `000` |
| 94 | 2 | marker | 0 | 35 | `100` | `000` |
| 95 | 2 | marker | 0 | 35 | `100` | `000` |
| 96 | 2 | marker | 0 | 35 | `100` | `000` |
| 97 | 2 | marker | 0 | 35 | `100` | `000` |
| 98 | 2 | marker | 0 | 59 | `101` | `001` |
| 100 | 2 | marker | 0 | 35 | `100` | `000` |
| 101 | 2 | packet | 1 | 2818 | `101` | `001` |
| 102 | 2 | all but first by -1 | 1 | 60 | `101` | `001` |
| 103 | 2 | marker | 0 | 35 | `100` | `000` |
| 104 | 2 | marker | 0 | 60 | `001` | `101` |
| 105 | 2 | phase 5 | 0 | 33 | `000` | `100` |
| 106 | 2 | marker | 0 | 35 | `100` | `000` |
| 107 | 2 | marker | 0 | 60 | `001` | `101` |
| 109 | 2 | marker | 0 | 35 | `100` | `000` |
| 110 | 2 | all but first by -1 | 1 | 60 | `101` | `001` |
| 111 | 2 | all but first by 2 | 0 | 60 | `101` | `001` |
| 112 | 2 | marker | 0 | 35 | `100` | `000` |
| 113 | 2 | marker | 0 | 35 | `100` | `000` |
| 114 | 2 | marker | 0 | 35 | `100` | `000` |
| 115 | 2 | marker | 0 | 35 | `100` | `000` |
| 116 | 1 | marker | 0 | 35 | `100` | `000` |
| 117 | 0 | marker | 0 | 29 | `100` | `000` |
| 118 | 1 | marker | 0 | 35 | `100` | `000` |
| 119 | 1 | marker | 0 | 35 | `100` | `000` |
| 120 | 1 | packet | 0 | 354 | `100` | `000` |
| 121 | 1 | marker | 0 | 35 | `100` | `000` |
| 123 | 1 | marker | 0 | 60 | `001` | `101` |
| 124 | 1 | marker | 0 | 35 | `100` | `000` |
| 125 | 1 | marker | 0 | 60 | `001` | `101` |
| 126 | 1 | marker | 0 | 35 | `100` | `000` |
| 127 | 1 | marker | 0 | 35 | `100` | `000` |
| 128 | 1 | marker | 0 | 60 | `001` | `101` |
| 129 | 1 | marker | 0 | 60 | `001` | `101` |
| 130 | 1 | marker | 0 | 35 | `100` | `000` |
| 131 | 1 | marker | 0 | 35 | `100` | `000` |
| 132 | 0 | marker | 0 | 29 | `100` | `000` |
| 133 | 0 | marker | 0 | 29 | `100` | `000` |
| 134 | 0 | marker | 0 | 29 | `100` | `000` |
| 135 | 0 | marker | 0 | 50 | `101` | `001` |
| 136 | 0 | marker | 0 | 51 | `001` | `101` |
| 137 | 0 | marker | 0 | 29 | `100` | `000` |
| 138 | 0 | marker | 0 | 29 | `100` | `000` |
| 139 | 0 | marker | 0 | 29 | `100` | `000` |
| 140 | 0 | marker | 0 | 29 | `100` | `000` |
| 141 | 0 | marker | 0 | 29 | `100` | `000` |
| 142 | 0 | marker | 0 | 29 | `100` | `000` |
| 143 | 0 | marker | 0 | 29 | `100` | `000` |
| 144 | 0 | marker | 0 | 29 | `100` | `000` |
| 145 | 0 | marker | 0 | 29 | `100` | `000` |
| 146 | 0 | all but first by 2 | 1 | 51 | `101` | `001` |
| 147 | 0 | all but first by 2 | 1 | 51 | `101` | `001` |
| 148 | 0 | marker | 0 | 29 | `100` | `000` |
| 149 | 0 | marker | 0 | 50 | `101` | `001` |
| 150 | 0 | packet | 1 | 2349 | `001` | `101` |
| 151 | 0 | all but first by -1 | 1 | 50 | `101` | `001` |
| 152 | 0 | marker | 0 | 29 | `100` | `000` |
| 153 | 1 | marker | 0 | 35 | `100` | `000` |
| 154 | 0 | marker | 1 | 51 | `001` | `101` |
| 155 | 2 | marker | 0 | 35 | `100` | `000` |
| 156 | 0 | marker | 0 | 29 | `100` | `000` |
| 157 | 0 | marker | 0 | 0 | `000` | `010` |
| 158 | 0 | marker | 0 | 0 | `000` | `010` |

</details>

## Are the earlier proofs still true?

The proof keys are those in the earlier report on main at
`verif/mutation/unnoticed/results.md`. The same four scripts ran
on the candidate source. The logs name 60 sites directly. Common
properties cover 12 more. [The log check](historical.py) matches
each site to its proof and checks the negative controls. **E**
compares every next state and output from a shared state. **W** uses
induction on the held page word. **C** covers the sequencer, loads
and both storage types. **P** checks serial host effects and startup.
**S** checks machine masks and refill. **T** covers the store's
stream, tag and startup rules. **L** compares all store outputs
including memory requests. **B** uses the functional SRAM model
with self-test disabled.

Only the global setup assignment moved. Its full line, edit and
column match. We also [compared all 16 global registers](repeated.py)
and reran the earlier receiver comparison with 48 MHz support enabled.

| Original place | Candidate place | Single edit | Proof | Still holds |
| --- | --- | --- | --- | --- |
| mimic_cfg.v:52:22 | mimic_cfg.v:52:22 | `if (LATCH) -> if (1'b0)` | C | Yes |
| mimic_cfg.v:52:22 | mimic_cfg.v:52:22 | `if (LATCH) -> if (1'b1)` | C | Yes |
| mimic_core.v:351:53 | mimic_core.v:351:53 | `- -> +` | E | Yes |
| mimic_core.v:358:31 | mimic_core.v:358:31 | `4'd0 -> 4'd1` | E | Yes |
| mimic_core.v:359:31 | mimic_core.v:359:31 | `4'd0 -> 4'd1` | E | Yes |
| mimic_core.v:360:31 | mimic_core.v:360:31 | `4'd0 -> 4'd1` | E | Yes |
| mimic_core.v:401:35 | mimic_core.v:400:35 | `& -> \|` | C | Yes |
| mimic_core.v:501:17 | mimic_core.v:501:17 | `32'd0 -> 32'd1` | E | Yes |
| mimic_core.v:502:18 | mimic_core.v:502:18 | `32'd0 -> 32'd1` | E | Yes |
| mimic_core.v:518:21 | mimic_core.v:518:21 | `32'd0 -> 32'd1` | E | Yes |
| mimic_crc.v:170:44 | mimic_crc.v:170:44 | `- -> +` | E | Yes |
| mimic_fifo.v:56:42 | mimic_fifo.v:56:42 | `+ -> -` | E | Yes |
| mimic_fifo.v:57:42 | mimic_fifo.v:57:42 | `+ -> -` | E | Yes |
| mimic_fifo.v:98:31 | mimic_fifo.v:98:31 | `4'd0 -> 4'd1` | E | Yes |
| mimic_fifo.v:99:31 | mimic_fifo.v:99:31 | `4'd0 -> 4'd1` | E | Yes |
| mimic_mrx.v:54:21 | mimic_mrx.v:54:21 | `1'b0 -> 1'b1` | E | Yes |
| mimic_seq.v:52:25 | mimic_seq.v:52:25 | `1'b0 -> 1'b1` | C/P/T | Yes |
| mimic_seq.v:53:25 | mimic_seq.v:53:25 | `7'd0 -> 7'd1` | C | Yes |
| mimic_seq.v:54:25 | mimic_seq.v:54:25 | `32'd0 -> 32'd1` | C | Yes |
| mimic_seq.v:55:25 | mimic_seq.v:55:25 | `5'd0 -> 5'd1` | C | Yes |
| mimic_seq.v:56:31 | mimic_seq.v:56:31 | `1'b0 -> 1'b1` | C | Yes |
| mimic_seq.v:63:17 | mimic_seq.v:63:17 | `if (req_imem) -> if (1'b1)` | C | Yes |
| mimic_sm.v:15:29 | mimic_sm.v:15:29 | `2'd0 -> 2'd1` | E | Yes |
| mimic_sm.v:136:53 | mimic_sm.v:136:53 | `3'd5 -> 3'd4` | E | Yes |
| mimic_sm.v:137:53 | mimic_sm.v:137:53 | `3'd5 -> 3'd4` | E | Yes |
| mimic_sm.v:141:53 | mimic_sm.v:141:53 | `5'd23 -> 5'd22` | E | Yes |
| mimic_sm.v:201:33 | mimic_sm.v:201:33 | `1'b0 -> 1'b1` | E | Yes |
| mimic_sm.v:202:34 | mimic_sm.v:202:34 | `6'd32 -> 6'd33` | E | Yes |
| mimic_sm.v:409:35 | mimic_sm.v:409:35 | `5'd0 -> 5'd1` | E | Yes |
| mimic_sm.v:409:49 | mimic_sm.v:409:49 | `1'b0 -> 1'b1` | E | Yes |
| mimic_sm.v:409:62 | mimic_sm.v:409:62 | `1'b0 -> 1'b1` | E | Yes |
| mimic_sm.v:499:25 | mimic_sm.v:499:25 | `3'd3 -> 3'd2` | E | Yes |
| mimic_sm.v:520:74 | mimic_sm.v:520:74 | `1'b1 -> 1'b0` | S | Yes |
| mimic_sm.v:523:76 | mimic_sm.v:523:76 | `1'b1 -> 1'b0` | S | Yes |
| mimic_sm.v:552:78 | mimic_sm.v:552:78 | `1'b1 -> 1'b0` | S | Yes |
| mimic_sm.v:602:35 | mimic_sm.v:602:35 | `30'd0 -> 30'd1` | S | Yes |
| mimic_sm.v:615:37 | mimic_sm.v:615:37 | `27'd0 -> 27'd1` | S | Yes |
| mimic_sm.v:634:27 | mimic_sm.v:634:27 | `3'd0 -> 3'd1` | E | Yes |
| mimic_sm.v:635:27 | mimic_sm.v:635:27 | `3'd0 -> 3'd1` | E | Yes |
| mimic_sm.v:638:27 | mimic_sm.v:638:27 | `3'd0 -> 3'd1` | E | Yes |
| mimic_sm.v:639:27 | mimic_sm.v:639:27 | `3'd0 -> 3'd1` | E | Yes |
| mimic_sm.v:814:13 | mimic_sm.v:814:13 | `if (active) -> if (1'b1)` | S | Yes |
| mimic_spi.v:142:59 | mimic_spi.v:142:59 | `2'b00 -> 2'b1` | P | Yes |
| mimic_spi.v:142:75 | mimic_spi.v:142:75 | `6'd0 -> 6'd1` | P | Yes |
| mimic_spi.v:143:22 | mimic_spi.v:143:22 | `1'b0 -> 1'b1` | P | Yes |
| mimic_spi.v:143:38 | mimic_spi.v:143:38 | `1'b1 -> 1'b0` | P | Yes |
| mimic_spi.v:143:53 | mimic_spi.v:143:53 | `4'd0 -> 4'd1` | P | Yes |
| mimic_spi.v:144:23 | mimic_spi.v:144:23 | `3'd0 -> 3'd1` | P | Yes |
| mimic_spi.v:144:59 | mimic_spi.v:144:59 | `1'b1 -> 1'b0` | P | Yes |
| mimic_spi.v:144:72 | mimic_spi.v:144:72 | `1'b0 -> 1'b1` | P | Yes |
| mimic_spi.v:145:39 | mimic_spi.v:145:39 | `2'd0 -> 2'd1` | P | Yes |
| mimic_spi.v:145:76 | mimic_spi.v:145:76 | `1'b0 -> 1'b1` | P | Yes |
| mimic_spi.v:146:25 | mimic_spi.v:146:25 | `8'd0 -> 8'd1` | P | Yes |
| mimic_spi.v:146:42 | mimic_spi.v:146:42 | `1'b0 -> 1'b1` | P/T | Yes |
| mimic_spi.v:146:59 | mimic_spi.v:146:59 | `1'b0 -> 1'b1` | P/T | Yes |
| mimic_spi.v:146:79 | mimic_spi.v:146:79 | `32'd0 -> 32'd1` | P | Yes |
| mimic_store.v:85:90 | mimic_store.v:85:90 | `3'd4 -> 3'd5` | L | Yes |
| mimic_store.v:148:91 | mimic_store.v:148:91 | `10'd1 -> 10'd0` | T | Yes |
| mimic_store.v:169:75 | mimic_store.v:169:75 | `16'd0 -> 16'd1` | W | Yes |
| mimic_store.v:180:30 | mimic_store.v:180:30 | `- -> +` | E | Yes |
| mimic_store.v:190:46 | mimic_store.v:190:46 | `- -> +` | L | Yes |
| mimic_store.v:208:21 | mimic_store.v:208:21 | `1'b0 -> 1'b1` | B | Yes |
| mimic_store.v:208:58 | mimic_store.v:208:58 | `1'b0 -> 1'b1` | B | Yes |
| mimic_store.v:208:77 | mimic_store.v:208:77 | `1'b0 -> 1'b1` | B | Yes |
| mimic_store.v:208:96 | mimic_store.v:208:96 | `1'b0 -> 1'b1` | B | Yes |
| mimic_store.v:209:22 | mimic_store.v:209:22 | `10'd0 -> 10'd1` | B | Yes |
| mimic_store.v:209:42 | mimic_store.v:209:42 | `16'd0 -> 16'd1` | B | Yes |
| mimic_store.v:209:61 | mimic_store.v:209:61 | `16'd0 -> 16'd1` | B | Yes |
| mimic_store.v:217:14 | mimic_store.v:217:14 | `if (m_ren) -> if (1'b1)` | T | Yes |
| mimic_store.v:245:14 | mimic_store.v:245:14 | `5'd0 -> 5'd1` | E | Yes |
| mimic_store.v:339:22 | mimic_store.v:339:22 | `16'd0 -> 16'd1` | L/T | Yes |
| mimic_store.v:339:97 | mimic_store.v:339:97 | `1'b0 -> 1'b1` | T | Yes |

**What I did not check.** These are single edits on the four-machine
chip. I did not rerun the earlier full-chip fault list, combine edits,
model physical defects, check the timing of faulty chips or test silicon.
The register checks include a read at reset release that the slower
external SPI interface cannot make in a single clock.
