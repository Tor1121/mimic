# programs.py: the example programs, assembled for a board that has no assembler.
EXAMPLES = uart_tx uart_rx spi_mode0 square ps2_rx jtag dmx_tx dmx_rx usb_device ethernet_tx ethernet_rx ethernet_store_rx spi_target i2c_target modbus modbus_rx lin lin_rx dali dali_rx hdlc rc5 wiegand ps2_tx onewire_device

programs.py: $(EXAMPLES:%=../examples/%.pio) ../mimic/asm.py
	cd .. && python3 -m mimic.asm -f py $(EXAMPLES:%=examples/%.pio) > board/programs.py

# Our own programs that only the parts tests use (parts_tests.py). Raspberry
# Pi's are not in the repository: sw/pc/parts_setup.py assembles them.
PARTS = parts_bench dht11 hx711 can mdio hd44780

parts_programs.py: $(PARTS:%=../examples/%.pio) ../mimic/asm.py
	cd .. && python3 -m mimic.asm -f py $(PARTS:%=examples/%.pio) > board/parts_programs.py
