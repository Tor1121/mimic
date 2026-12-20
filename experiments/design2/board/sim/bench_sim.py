"""Run the actual bench.md prompts with Unix MicroPython and the DE10 RTL."""
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

import cocotb
from cocotb.triggers import FallingEdge, RisingEdge, Timer
from cocotb.utils import get_sim_time

import test_wrapper as wrapper
from bench_peers import check_printout, computer
from line48 import sample_frame
from mimic.peers_eth import Cable
from test_eth_ping import PC_IP, PC_MAC, arp_request, echo_request, eth_ping, sum16
from test_session import power_up

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
PLAN = (HERE.parents[1] / "bench.md").read_text()


async def pico(dut, board, section, start, stop):
    # Use only the files destined for the board. Unix MicroPython substitutes
    # its SPI peripheral. The real pico_fpga driver still toggles chip select.
    page = PLAN.split("## " + section, 1)[1].split("\n## ", 1)[0]
    lines = re.findall(r"```python\n(.*?)\n```", page, re.S)
    assert lines
    commands = "\n".join(lines)
    source = "import peripheral\ntry:\n    " + commands.replace("\n", "\n    ")
    source += "\nexcept KeyboardInterrupt:\n    print('stopped')\n"
    wrapper.HALF_NS = 500             # 1 MHz SPI, the setting in board48.link()
    output = []
    with TemporaryDirectory() as tmp:
        kit = Path(tmp) / "design2"
        subprocess.run(["bash", str(HERE.parent / "kit.sh"), str(kit)], cwd=ROOT, check=True)
        env = dict(os.environ, MICROPYPATH=str(HERE) + ":.frozen")
        with subprocess.Popen(["micropython", "-X", "heapsize=256k", "-c", source],
                              cwd=tmp, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True) as proc:
            interrupted = False
            try:
                for line in proc.stdout:
                    line = line.strip()
                    if line.startswith("SPI "):
                        if not interrupted and stop():
                            response = "stop"
                            interrupted = True
                        else:
                            response = (await board.xfer(bytes.fromhex(line[4:]))).hex()
                        print(response, file=proc.stdin, flush=True)
                    elif line.startswith("sha256 "):
                        assert "(file not found)" not in line, line
                    else:
                        dut._log.info(line)
                        output.append(line)
                        start(line)
                assert proc.wait(timeout=5) == 0, output
                assert interrupted and output.pop() == "stopped", output
            finally:
                if proc.poll() is None:
                    proc.kill()
    assert output[:4] == ["4D494D43"] * 3 + ["MRX_CLOCK 2"], output
    return output[4:]


async def send_request(board, frame, seed):
    line = Cable(seed=seed)
    line.send(frame, jitter=3, bit_ns=100.0)
    origin = get_sim_time("ps")
    for when, level in line.edges:
        await Timer(origin + round(when * 1000) - get_sim_time("ps"), unit="ps")
        board.out(16, level)


async def burst(dut, board, clk):
    oe = dut.u_dut.uio_oe
    while not int(oe.value):
        await oe.value_change
    wave = []
    while True:
        await FallingEdge(clk)
        if not int(oe.value):
            break
        assert int(oe.value) == 0x30
        wave.append(board.read(14) | (board.read(15) << 1))
    return wave


@cocotb.test(timeout_time=100, timeout_unit="ms")
async def store_ping(dut):
    board, _, clk = await power_up(dut)
    board.out(16, 0)

    async def pc():
        # Wait out one unshortened link-pulse interval before the ARP.
        # The console line follows the watchdog start by several SPI reads.
        start_ns = get_sim_time("ns")
        assert await burst(dut, board, clk) == [1] * 5
        assert 15_000_000 < get_sim_time("ns") - start_ns < 17_000_000
        dut._log.info("Five-clock link pulse")
        for seq in range(6):
            frame = echo_request(seq) if seq else arp_request(eth_ping.IP)
            await send_request(board, frame, seq + 1)
            wave = await burst(dut, board, clk)
            assert wave[:2] == [0, 0]
            answer = sample_frame(wave[1:])
            assert answer[:12] == PC_MAC + eth_ping.MAC
            if seq == 0:
                assert answer[12:22] == bytes.fromhex("08060001080006040002")
                assert answer[22:] == eth_ping.MAC + eth_ping.IP + PC_MAC + PC_IP + bytes(18)
            else:
                assert answer[12:14] == b"\x08\x00" and answer[26:34] == eth_ping.IP + PC_IP
                assert sum16(answer[14:34]) == sum16(answer[34:]) == 0
                assert answer[34:36] == bytes(2) and answer[38:] == frame[38:]
            dut._log.info("Decoded ARP" if not seq else "Decoded echo %d" % seq)

    task = None

    def start(line):
        nonlocal task
        if line == "store listening, MRX_CLOCK 2":
            task = cocotb.start_soon(pc())

    result = await pico(dut, board, "Ping at 48 MHz", start, lambda: task is not None and task.done())
    await task
    assert result == ["idle 0", "store listening, MRX_CLOCK 2", "answered ARP from 169.254.77.1"] + [
        "answered ping from 169.254.77.1"] * 5
    assert int(dut.u_dut.uio_oe.value) == 0


@cocotb.test(timeout_time=100, timeout_unit="ms")
async def keyboard(dut):
    import keyboard_demo
    board, _, clk = await power_up(dut)

    def switches(mask):
        dut.SW.value = (1 << 9) | mask

    switches(0)
    host = computer(switches)
    board.resistor(12, 0)
    board.resistor(13, 1)

    async def cable():
        # The existing short simulation reset is only 167 microseconds.
        # Hold the first SE0 and the following idle for the real reset and
        # recovery times so the 1 MHz SPI poll can observe them.
        reset = recovery = False
        while not host.done:
            await RisingEdge(clk)
            oe = int(dut.u_dut.uio_oe.value)
            assert oe in (0, 12)
            dm, dp = host.clock((board.read(12), board.read(13)) if oe else None)
            if oe:
                assert (dm, dp) == (0, 1)
            board.resistor(12, dm)
            board.resistor(13, dp)
            if not reset and (dm, dp) == (0, 0):
                reset = True
                await Timer(10, unit="ms")
            elif reset and not recovery and (dm, dp) == (0, 1):
                recovery = True
                await Timer(10, unit="ms")
        assert reset and recovery

    task = None

    def start(line):
        nonlocal task
        if line == "waiting for the computer":
            task = cocotb.start_soon(cable())

    lines = await pico(dut, board, "Optional keyboard", start, lambda: task is not None and task.done())
    await task
    assert not host.babble and 2 <= min(host.turnaround) <= max(host.turnaround) <= 7.5
    check_printout(keyboard_demo, lines)
    assert int(dut.u_dut.uio_oe.value) == 0
