# Glossary

Words used in this repository, in plain language. If you are new, read
[start-here.md](start-here.md) first; it introduces most of these in order.

## The chip and its parts

| Term | Meaning |
| --- | --- |
| **Protocol** | The agreement between two chips about what the ups and downs on a wire mean: how long a bit is, which comes first, where a message starts. UART, SPI, I2C and USB are protocols. |
| **Protocol emulator** | A chip that can be taught a protocol after it is manufactured, by loading a program. |
| **PIO** | "Programmable I/O", the block in the Raspberry Pi Pico's RP2040 chip that this design is compatible with. |
| **State machine (SM)** | Here: one of the four tiny processors in the chip. Each runs its own program. Often called "machine 0" to "machine 3". |
| **Instruction** | One step of a program. There are nine kinds (`jmp`, `wait`, `in`, `out`, `push`, `pull`, `mov`, `irq`, `set`). Each is stored as a 16-bit number. |
| **Tick** | One step of a machine’s divided clock. Allow a tick for an ordinary instruction plus delays and retries. An instruction supplied via EXEC takes its own tick and delay. |
| **Clock divider** | The setting that says how many chip clocks make one tick. A divider of 40 with the chip's 40 MHz clock gives 1 tick per microsecond. It can be fractional. |
| **Bit time** | How long one bit stays on the wire. At 115,200 bits per second it is 8.68 microseconds. |
| **Baud rate** | Bits (strictly: signal changes) per second on a serial line. 115,200 baud is 115,200 bit times a second. |
| **Idle** | The level a line rests at when nothing is being sent. A UART line idles high. |
| **Start bit** | UART: the line goes low for one bit time before the data bits, so the receiver knows a byte begins. |
| **Stop bit** | UART: the line goes high for one bit time after the data bits, so the next start bit can be seen. |
| **Program memory** | The 32 slots that hold a machine's instructions. Each machine has its own. |
| **Program counter (PC)** | The number of the instruction that runs next. |
| **Wrap** | When the program reaches its last instruction it continues at its first, without needing a jump instruction. |
| **X, Y** | Two 32-bit registers in each machine, used for counting and comparing ("scratch registers"). |
| **Shift register** | A register whose bits can all move one place over, so that bits enter or leave at one end one at a time. This is how a parallel word becomes a serial stream and back. |
| **OSR** | Output shift register. The program fills it with a word and `out` sends its bits to pins. |
| **ISR** | Input shift register. `in` collects bits from pins into it. |
| **FIFO** | "First in, first out": a short queue. Words come out in the order they went in. |
| **TX FIFO / RX FIFO** | The queue of words from the host to a program (TX) and from a program to the host (RX). Four words each. |
| **Pull / push** | `pull` moves a word from the TX FIFO into the OSR. `push` moves the ISR into the RX FIFO. |
| **Autopull / autopush** | A setting that makes pull or push happen automatically when the shift register has been used up or filled. Saves an instruction. |
| **Stall** | A machine waits for data in an empty FIFO, for room in a full one, or for a pin to change. The machine retries while its clock keeps ticking. |
| **Side-set** | A field of every instruction that sets pins at the same moment the instruction runs. Lets a program change a pin "for free". |
| **Delay** | The `[N]` after an instruction: wait N more ticks before the next one. |
| **IRQ flag** | One of eight single bits shared by the machines. One machine raises a flag, another waits for it. Used to coordinate machines. Also readable by the host. |
| **Pin** | From a program's point of view, a numbered signal it can read or write. Pins 0 to 15 are the chip's real pads. Pins 16 and up are internal signals that Mimic makes available *as if* they were pins (IRQ flags, CRC results). |
| **Pad** | A real metal contact of the chip that connects to the outside world. |
| **Virtual pin** | A pin number that does not lead to a pad but to something inside the chip. This is how Mimic adds features without adding instructions. |
| **`jmp pin`** | The instruction "jump if a chosen pin is high". Each machine has one such chosen pin (`JMP_PIN`). |
| **Host** | The controller that loads programs and uses Mimic’s registers over SPI, or its counterpart in simulation. It composes ping replies. A **USB host** is the computer on the USB wires, which initiates transfers. |
| **SPI** | A simple serial link with four wires (clock, data in, data out, chip select). The host uses it to reach Mimic's registers. |
| **Register** | In the host's view: a numbered location in the chip that can be written or read over SPI. Settings, programs and FIFO ends are all registers. |
| **Register map** | The list of all registers and what their bits mean ([registers.md](registers.md)). |
| **Exec** | The host making a machine run one instruction of the host's choosing, immediately. Used to set a machine's registers up before it starts. |

## Mimic's additions to PIO

| Term | Meaning |
| --- | --- |
| **Store** | Shared memory of 4 KB: 2,048 words of 16 bits in two halves. Machines can use it for instructions or data streams. |
| **Page** | A block of 32 instructions. Each machine holds one page at a time. Loading another takes 100 clocks with no competing request. |
| **Virtual pin** | A numbered internal signal. Inputs 24 and 25 show the first CRC unit’s status, 28 and 29 the [second unit’s](registers.md#two-crc-units), 26 and 30 report the two pad matches, 27 reads zero unless `PAIR_EN` enables frame arrival (`MANCH`) or pair activity. Outputs 24–26 control the CRC and 27–31 can request a page. |
| **DLC** | Data length code. The four bits in a classical CAN frame that tell the receiver how many data bytes to expect, up to eight. |
| **FCS** | Frame check sequence. The four checksum bytes at the end of an Ethernet frame. |
| **ARP** | Address Resolution Protocol. A computer asks which local device has an IPv4 address. The reply gives the hardware address to use for Ethernet frames. |
| **JTAG** | A serial test interface used here to find and program the FPGA on the board. Its test access port shifts commands and data one bit at a time. |
| **PLL** | Phase-locked loop. A circuit that keeps an output clock in step with a reference. The display design derives 48 MHz from the board’s 50 MHz clock. |
| **DAC** | Digital-to-analogue converter. The display DAC samples digital colour values at a clock edge and produces voltages for the monitor. |
| **Decoder** | A program that reads sampled wire levels and reports fields such as addresses and data. Check which fields it actually reports. |
| **Network TAP** | A virtual network interface. The operating system sends Ethernet frames through it to the simulation. A JTAG TAP is a test access port for shifting commands and data through pins. |
| **Watchdog** | A timer that rescues a program stuck waiting on a pin: after a set time it jumps to a recovery instruction. |
| **Loopback** | A switch that makes every pad read what the chip itself is driving. A transmitter can then be tested against a receiver with no wires. |
| **FIFO link** | A connection inside the chip from one machine's RX FIFO to the next machine's TX FIFO. Lets machines form a pipeline without the host. |
| **Pad invert** | A setting that flips a pad's level or direction. Needed by some standard programs (I2C, SPI clock polarity). |
| **CRC** | Cyclic redundancy check. A checksum computed bit by bit with shifts and XORs; the sender appends it and the receiver recomputes it to detect corruption. |
| **CRC unit** | Mimic's hardware that computes a CRC on the bits a program shifts. The chip has two, so two machines can each check their own message. |
| **Polynomial, residue** | The two numbers that define a particular CRC: which bits get XORed (polynomial) and what should be left over after a correct message (residue). |
| **NRZI** | A way of putting bits on a wire used by USB: a 0 is a change of level, a 1 is no change. |
| **Bit stuffing** | Inserting an extra bit so that the line never stays still for long: USB puts a 0 after six 1s, CAN the opposite level after five equal bits. The receiver removes it again. |
| **Line coder** | Mimic's hardware that does NRZI, bit stuffing and Manchester coding as bits pass through a machine's shift instructions. |
| **Arbitration** | CAN: how nodes that start at the same moment decide who goes on. Each one reads the wire while it sends, and the one that sends a 1 but reads a 0 stops. |
| **Manchester code** | A way of putting bits on a wire in which every bit has a change of level in its middle: low then high for a 1, high then low for a 0 (Ethernet's convention). The receiver finds its timing from those changes. |
| **Manchester receiver** | Mimic's small fixed block that finds the bits of an arriving 10 Mbit Ethernet frame, which is too fast for a program, and hands them to one. |
| **EDGESYNC** | An external edge on the first IN pin realigns the clock divider to track a sender. Self-driven edges are ignored. A simultaneous host divider restart wins. |
| **Low-speed USB** | The slowest USB variant (1.5 million bits per second), used by keyboards and mice. The FPGA board has demonstrated low speed and [full speed](../flow/fpga/de10_standard/README.md#december-21-2026). |
| **Token, SETUP, IN, OUT, ACK, NAK, STALL** | Kinds of USB packets. A token says who should speak next; SETUP starts a request; IN asks the device for data; ACK means "received"; NAK means "not ready, ask again"; STALL means "I do not support that". |
| **Enumeration** | What a computer does when a USB device is plugged in: reset it, ask what it is, give it an address. |
| **Descriptor** | A small table a USB device hands to the computer when asked: who made it, what it is, what it can do. The computer reads these during enumeration. |
| **Endpoint** | A numbered channel on a USB device. Every device has endpoint 0, for requests. A keyboard needs a second one, which the computer asks for keys every few milliseconds. The control demo uses endpoint 0. The keyboard variant also sends reports. |
| **Control request** | A short question and answer on endpoint 0: eight bytes from the computer that say what it wants, then data one way or none. Enumeration is a series of them. A device may define its own (*vendor requests*); Mimic's has two, to read switches and set lights. |
| **WinUSB** | A general driver that Windows already has. A device of no standard kind can ask for it, and a program on the computer can then send it requests through a USB library. |

## Checking the design

| Term | Meaning |
| --- | --- |
| **RTL** | "Register transfer level": the Verilog as written by the designer. |
| **Reference model** | A Python program that imitates the chip tick by tick. The definition of correct behaviour that everything else is compared with. |
| **Cycle-accurate** | Matching the real circuit at every single clock, not just in the final result. |
| **`pioasm`** | The official assembler for PIO programs. |
| **`rp2040js`** | An existing software emulator of the real RP2040. We compare our model with it. |
| **sigrok** | Open-source logic analyser software. Its protocol decoders, written by other people for recordings of real hardware, read the waveforms our tests produce. |
| **Replay** | Feed the simulated circuit the same pad inputs and register accesses as a model test. Compare driven levels, output enables and read answers each clock. Lockstep also compares internal state. |
| **Lockstep** | Run the RTL core and model side by side. Compare the architectural registers after each tested clock at the register bus. |
| **Seed** | The starting number for a random generator. One seed gives one repeatable random test. |
| **Coverage** | A count of which situations the random tests actually reached. A situation never reached has not been tested. |
| **Testbench** | The code that drives a simulated circuit and checks its outputs. |
| **cocotb** | A tool for writing testbenches in Python. |
| **Whole-chip test** | A test that uses only the chip's pins, as a real user would. |
| **Formal proof** | A mathematical proof, done by a tool, that a property of the circuit holds for every possible input. |
| **Induction** | The proof method used: show the property holds at reset, and that if it holds at one clock it holds at the next. |
| **Planted fault** | A deliberate bug, inserted to check that the tests notice it. |
| **Mutant, survivor** | A mutant is the design with one fault planted. A survivor is a mutant that no check noticed: either a hole in the checks or a change that makes no difference. |
| **Reset synchroniser** | Two flip-flops that pass the reset pin's release on to the rest of the chip in step with the clock, so that a release at an unlucky moment cannot leave half the chip in reset and half out. |
| **Netlist** | The design after synthesis: a list of real gates and the wires between them. |
| **Gate-level simulation** | Running the tests on the netlist instead of on the Verilog. |

## Building the chip

| Term | Meaning |
| --- | --- |
| **ASIC** | A chip made for one purpose (as opposed to an FPGA, which is reconfigurable). |
| **Tiny Tapeout** | The service whose design flow and shuttle the competition uses. |
| **Tile** | Tiny Tapeout's unit of area. Mimic uses a block of 8 by 4 tiles, about 1.7 by 0.7 mm. |
| **Process, PDK** | The manufacturing technology (here IHP's 130 nm process) and the kit of files that describes it to the design tools. |
| **Standard cell** | A ready-made gate (an AND, a flip-flop, ...) from the factory's catalogue. The chip is built from about 28,000 of them. |
| **Flip-flop** | A storage element that takes a new value at each clock edge. |
| **Latch** | A simpler, smaller storage element that is "open" while an enable signal is high. Mimic keeps settings and programs in latches to save area and wiring. |
| **Synthesis** | Translating Verilog into standard cells. |
| **Place and route** | Deciding where each cell goes and drawing the wires. |
| **Flow** | The whole chain of tools from Verilog to a manufacturable layout. Ours is LibreLane, run by Tiny Tapeout's build action on GitHub. |
| **GDS** | The file format of the final layout that goes to the factory. The `gds` build is the full flow. |
| **Die** | The full rectangle of silicon, including the border outside the core. |
| **Core area** | The area inside that border. In a layout report this is the denominator for cell utilization. |
| **Density** | The placement target for how much space cells should use in available rows. Final cell area divided by core area measures the built layout. |
| **Metal layer** | One level of wiring. This process gives us three for signals, and only one of them runs horizontally. |
| **Congestion, overflow** | More wires wanting to pass through a region than there is room for. "Overflow" is the tool's count of how much. |
| **DRC** | Design rule check: can the factory make these shapes? |
| **LVS** | Layout versus schematic: is the layout the same circuit as the netlist? |
| **Antenna check** | A check that long wires will not collect enough charge during manufacturing to damage a transistor. |
| **Timing, STA** | Static timing analysis: checking that every signal arrives in time, by adding up gate and wire delays. |
| **Setup** | The requirement that a signal arrives *before* the next clock edge. Limits how fast the clock can be. |
| **Hold** | The requirement that a signal does not change *too soon after* a clock edge. A failure cannot be fixed by slowing the clock. |
| **Slack** | The margin by which a timing requirement is met. Negative means failing. |
| **Critical path** | The slowest path between two flip-flops. It sets the maximum clock speed. |
| **Corner** | One combination of temperature, voltage and manufacturing variation. Timing is checked in a slow, a typical and a fast corner. |
| **Slew** | How long a signal takes to go from low to high. Too slow is a warning. |
| **Buffer** | A cell that repeats a signal to make it stronger. The flow adds thousands, which is why the placed design is bigger than the synthesized one. |
| **Sign-off** | All checks passing for one exact version of the design. |
| **Precheck** | Tiny Tapeout's own checks on a submission. |
| **Experiment build** | A build we run on the side with different settings to compare, without changing the main design. |
