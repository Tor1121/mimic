# The board's 50 MHz oscillator; the PLL's output clock is derived from it.
create_clock -name CLOCK_50 -period 20.000 [get_ports CLOCK_50]
derive_pll_clocks
derive_clock_uncertainty
# The header pins are slow, asynchronous signals: the chip synchronises its inputs itself.
set_false_path -from [get_ports {GPIO[*] KEY[*] SW[*]}]
set_false_path -to   [get_ports {GPIO[*] LEDR[*]}]
