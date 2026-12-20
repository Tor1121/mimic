# The shared SDC has derived the single PLL output. Forward it inverted.
create_generated_clock -name VGA_DAC -source [get_pins {*|divclk}] -divide_by 1 -invert [get_ports VGA_CLK]
# Reserve 3 ns setup and 2 ns hold including board skew at the DAC.
# Apply the same window to the separate sync wires to keep them aligned.
set video [get_ports {VGA_R[*] VGA_G[*] VGA_B[*] VGA_BLANK_N VGA_HS VGA_VS}]
set_output_delay -clock VGA_DAC -max 3.0 $video
set_output_delay -clock VGA_DAC -min -2.0 $video
