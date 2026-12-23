"""Host-side drivers for protocol programs.

Each driver is the Python counterpart of the C code that accompanies a PIO
program in pico-examples: it configures a state machine and moves data through
the FIFOs. They use only `mimic.host.Host`, so the same driver runs on the
reference model, on the simulated chip through SPI, and on the real chip.
"""
