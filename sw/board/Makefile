# programs.py: the example programs, assembled for a board that has no assembler.
EXAMPLES = uart_tx uart_rx spi_mode0 square ps2_rx jtag dmx_tx dmx_rx usb_device ethernet_tx ethernet_rx ethernet_store_rx ethernet_tx_fcs spi_target i2c_target modbus modbus_rx lin lin_rx dali dali_rx hdlc rc5 wiegand ps2_tx onewire_device

programs.py: $(EXAMPLES:%=../examples/%.pio) ../mimic/asm.py
	cd .. && python3 -m mimic.asm -f py $(EXAMPLES:%=examples/%.pio) > board/programs.py
