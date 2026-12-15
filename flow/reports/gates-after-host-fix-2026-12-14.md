# Local gates after the SPI host timing fix · 2026-12-14

**All 38 whole-chip tests printed PASS. One simulation command failed after
the test passed.** The simulator segfaulted after printing the result for
`test.driven_by_a_pico_s_pio`. The other 37 commands finished successfully.
`make latches` passed.

## What changed for CAN

The [earlier report](can-node-on-gates-2026-12-14.md) recorded
`lost == 0` on the local gates. With the in-step SPI host now moving
its pins 5 ns before the clock edge, the gates and Verilog both printed

```text
3488715.00ns INFO     cocotb.regression                  test.can_node passed
```

The two cocotb summary lines, gates first, were

```text
** test.can_node                  PASS     3488715.00        1090.28       3199.84  **
** test.can_node                  PASS     3488715.00         260.06      13414.79  **
```

Both runs reached the same simulated time and passed the assertion
requiring one lost arbitration, four acknowledgements, four own frames
and one bad frame. The test prints no counters on success. The Verilog
command was `make -C test COCOTB_TEST_FILTER=can_node COCOTB_TEST_MODULES=test`.

## Run and tools

- Tested `test/host-pins-off-the-clock-edge` at `66b8aefe704474efd0b0818e33fa5b50a7327b64`.
- OSS CAD Suite 20260601, Yosys 0.65+71 (`e56c6a954`), Icarus Verilog 14.0
  (devel, `s20260301-174-gc7530dbcc-dirty`), cocotb `2.1.0.dev0+41564633`,
  Python 3.11.6 and GNU Make 4.4.1.
- IHP Open PDK `89d42ee6d2fd9b50b86a1aada6fee6673c3e6008`,
  `sg13cmos5l_stdcell_typ_1p20V_25C.lib` and the matching functional cell models.

`flow/gl_netlist.sh` ran once in clone 0 (62.02 s, 111,264 cells).
I restored `flow/reports/chip.stat` and copied `chip_gl.v` to three more
clones of the same commit. All four copies had SHA-256
`debc0175477ddfcb09199df20a42bca694e6752140ceb360f9110ddace462816`.

Each clone took one test at a time from a shared queue and ran
`flow/gl_sim.sh COCOTB_TEST_FILTER=<module.test_name>`. The clone column
shows the split (7, 11, 6 and 14 tests). Each of the 38 names appeared
once as a running test in the first pass. After the last simulation,
`make latches` checked the same netlist in clone 0. All 161 enables for
2,761 latches depend on `u_core.sw_go` and 16 address flip-flops, with
one polarity for `sw_go`. Data comes from 32 flip-flops and reset from
`rst_ni`.

**Elapsed time was 1 h 31 min 11.15 s** from starting synthesis to the end
of the latch check, including the concurrent Verilog CAN run. Including
the two subsequent Pico checks it was **1 h 33 min 23.88 s** (19:03:48.52
to 20:37:12.40 UTC). The wall times below are cocotb's per-test times.
They overlap and exclude compilation and simulator startup.

## First pass on the local gates

| Test | Clone | Result | Simulated (ns) | Wall (s) |
| --- | ---: | --- | ---: | ---: |
| `test.identity_and_reset_values` | 1 | PASS | 127,855.000 | 33.72 |
| `test.reset_held_releases_the_pads` | 1 | PASS | 198,660.000 | 42.40 |
| `test.host_interrupt_pin` | 1 | PASS | 230,520.000 | 51.24 |
| `test.settings_out_of_range` | 3 | PASS | 249,115.000 | 69.70 |
| `test.program_memories` | 0 | PASS | 2,774,575.000 | 638.10 |
| `test.uart_transmit` | 3 | PASS | 167,740.000 | 54.10 |
| `test.uart_loopback_two_machines` | 3 | PASS | 369,255.000 | 89.05 |
| `test.reads_have_no_side_effect_until_clocked` | 0 | PASS | 169,775.000 | 51.79 |
| `test.narrow_fifo_words` | 1 | PASS | 485,295.000 | 123.72 |
| `test.jtag_through_the_pins` | 3 | PASS | 384,815.000 | 87.26 |
| `test.a_program_answers_to_an_address` | 1 | PASS | 159,760.000 | 34.86 |
| `test.spi_clock_at_any_phase` | 2 | PASS | 1,059,272.000 | 239.48 |
| `test.driven_by_a_pico_s_pio` | 2 | PASS¹ | 378,750.000 | 89.60 |
| `test.spi_writes_at_a_sixth_of_the_clock` | 2 | PASS | 3,776,015.000 | 810.38 |
| `test.spi_writes_at_a_quarter_of_the_clock` | 0 | PASS | 3,569,035.000 | 860.25 |
| `test.spikes_on_the_host_port` | 3 | PASS | 6,802,475.000 | 1,591.71 |
| `test.fifo_data_on_four_lines` | 2 | PASS | 4,040,535.000 | 1,160.51 |
| `test.dmx512_frame` | 2 | PASS | 385,080.000 | 85.75 |
| `test.dmx_to_led_strip` | 3 | PASS | 819,980.000 | 241.56 |
| `test.fifo_link_relay` | 3 | PASS | 506,615.000 | 128.12 |
| `test.crc_unit_sends_and_checks` | 0 | PASS | 1,290,655.000 | 293.09 |
| `test.usb_control_read` | 2 | PASS | 1,223,735.000 | 397.30 |
| `test.ethernet_frame` | 0 | PASS | 1,195,840.000 | 296.24 |
| `test.can_node` | 3 | PASS | 3,488,715.000 | 1,090.28 |
| `test.ethernet_both_ways` | 3 | PASS | 2,351,321.486 | 915.08 |
| `test.spi_target_and_controller` | 3 | PASS | 1,006,915.000 | 244.73 |
| `test.i2c_target` | 3 | PASS | 841,635.000 | 180.38 |
| `test_store_chip.store_through_the_pins` | 3 | PASS | 1,299,955.000 | 297.13 |
| `test_store_chip.full_size_ethernet_frame_from_the_store` | 0 | PASS | 5,903,135.000 | 1,843.77 |
| `test_store_chip.a_program_looks_into_the_store` | 1 | PASS | 1,209,115.000 | 425.98 |
| `test_store_chip.host_writes_while_a_machine_swaps_pages` | 1 | PASS | 2,570,627.000 | 2,710.91 |
| `test_store_chip.a_program_writes_the_store` | 1 | PASS | 1,333,995.000 | 383.25 |
| `test_store_chip.the_host_reads_what_the_pins_just_wrote` | 1 | PASS | 231,975.000 | 60.56 |
| `test_store_chip.a_write_of_stream_rx_drops_a_word_in_transit` | 3 | PASS | 751,855.000 | 163.27 |
| `filter_frames.filter_frames` | 3 | PASS | 127,850.000 | 37.47 |
| `filter_frames.select_gap` | 1 | PASS | 305,795.000 | 67.82 |
| `filter_frames.one_spike_inside_a_level_of_the_clock` | 0 | PASS | 1,316,290.000 | 305.48 |
| `filter_frames.miso_during_reset` | 1 | PASS | 13,910.000 | 6.08 |

¹ Cocotb passed the test, then the simulator crashed. The row uses the
console summary because Make deleted the XML. For the other 37 rows the
console and XML agreed to the displayed precision of the console.

## Pico PIO simulation process failure

I ran `flow/gl_sim.sh COCOTB_TEST_FILTER=test.driven_by_a_pico_s_pio`
once more alone in clone 2 on the same netlist, then
`make -C test COCOTB_TEST_FILTER=driven_by_a_pico_s_pio COCOTB_TEST_MODULES=test`
on Verilog. All three invocations reported a pass at 378,750 ns, followed
by a segmentation fault, deletion of `results.xml` and Make exit code 2.
The crash also occurs without the synthesized netlist.

Original gate output

```text
rm -f results.xml
"make" -f Makefile results.xml
make[1]: Entering directory '/tmp/gl2/test'
rm -f results.xml
COCOTB_TEST_MODULES=test,test_store_chip,filter_frames COCOTB_TESTCASE= COCOTB_TEST_FILTER=test.driven_by_a_pico_s_pio COCOTB_TOPLEVEL=tb TOPLEVEL_LANG=verilog \
         /workspace/mimic-tools/oss-cad-suite/bin/vvp -M /workspace/mimic-tools/oss-cad-suite/lib/python3.11/site-packages/cocotb-2.1.0.dev0+41564633-py3.11-linux-x64.egg/cocotb/libs -m libcocotbvpi_icarus   sim_build/ygl/sim.vvp -fst
     -.--ns INFO     gpi                                ../gpi/GpiCommon.cpp:216  in gpi_load_users                  Running entry func 'initialize' from loaded library '/workspace/mimic-tools/oss-cad-suite/lib/python3.11/site-packages/cocotb-2.1.0.dev0+41564633-py3.11-linux-x64.egg/cocotb/libs/libcocotb.so'
     -.--ns INFO     gpi                                ..mbed/gpi_embed.cpp:96   in initialize                      Using Python 3.11.6 interpreter at /workspace/mimic-tools/oss-cad-suite/bin/tabbypy3
     0.00ns INFO     cocotb                             Running on Icarus Verilog version 14.0 (devel)
     0.00ns INFO     cocotb                             Seeding Python random module with 1797277889
     0.00ns INFO     cocotb                             Initialized cocotb v2.1.0.dev0+41564633 from /workspace/mimic-tools/oss-cad-suite/lib/python3.11/site-packages/cocotb-2.1.0.dev0+41564633-py3.11-linux-x64.egg/cocotb
     0.00ns INFO     cocotb                             Running tests
     0.00ns INFO     cocotb.regression                  running test.driven_by_a_pico_s_pio (1/1)
                                                            The host is a Raspberry Pi Pico whose PIO runs the program of
378750.00ns INFO     cocotb.regression                  test.driven_by_a_pico_s_pio passed
378750.00ns INFO     cocotb.regression                  **************************************************************************************
                                                        ** TEST                          STATUS  SIM TIME (ns)  REAL TIME (s)  RATIO (ns/s) **
                                                        **************************************************************************************
                                                        ** test.driven_by_a_pico_s_pio    PASS      378750.00          89.60       4227.18  **
                                                        **************************************************************************************
                                                        ** TESTS=1 PASS=1 FAIL=0 SKIP=0             378750.00          89.64       4225.01  **
                                                        **************************************************************************************
FST info: dumpfile tb.fst opened for output.
make[1]: *** [/workspace/mimic-tools/oss-cad-suite/lib/python3.11/site-packages/cocotb-2.1.0.dev0+41564633-py3.11-linux-x64.egg/cocotb_tools/makefiles/simulators/Makefile.icarus:66: results.xml] Segmentation fault
make[1]: *** Deleting file 'results.xml'
make[1]: Leaving directory '/tmp/gl2/test'
make: *** [/workspace/mimic-tools/oss-cad-suite/lib/python3.11/site-packages/cocotb-2.1.0.dev0+41564633-py3.11-linux-x64.egg/cocotb_tools/makefiles/Makefile.inc:17: sim] Error 2
```

Isolated repeat on gates, then Verilog (summary lines)

```text
** test.driven_by_a_pico_s_pio    PASS      378750.00          92.44       4097.10  **
** test.driven_by_a_pico_s_pio    PASS      378750.00          25.91      14617.39  **
```

## What I did not check

I did not diagnose the segmentation fault, run the 38 tests together
in one simulator process, compare CAN bus traces clock by clock, or
test the routed netlist or hardware.
