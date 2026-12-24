"""A host-free series of USB interrupt IN transactions and UDP emissions."""
from binascii import crc32
from copy import copy
from pathlib import Path

from mimic import isa, regs
from mimic.asm import assemble
from mimic.host import SMConfig

from relay import _prefix, _levels, PREAMBLE, DM, DP, TD

PROGRAMS = assemble(Path(__file__).with_name("repeat.pio").read_text())
PAGES = {1: "arm_poll", 2: "serve", 3: "tail_crc", 4: "cleanup", 8: "arm_rx", 9: "check_rx"}
PREFIX = _prefix(b"MIMIC" + bytes((1, 11, 1)))


def _header():
    halves = [(word >> offset) & 3
              for word in _levels(PREAMBLE + PREFIX) for offset in range(0, 16, 2)]
    assert len(halves) == 5 * 192
    return [sum(halves[i + j] << (2 * j) for j in range(5)) for i in range(0, len(halves), 5)]


def _patch(programs, name, label, word):
    program = copy(programs[name])
    program.instructions = list(program.instructions)
    program.instructions[program.public[label]] = word
    programs[name] = program


def image(cadence, ack_retry=False, early_grant=False):
    """All substitutions refer to assembled instructions and exported labels."""
    if cadence not in ("request", "timeout", "periodic", "sof"):
        raise ValueError("expected request, timeout, periodic or sof cadence")
    if ack_retry and cadence != "sof":
        raise ValueError("retry requires SOF scheduling")
    if early_grant and not ack_retry:
        raise ValueError("early grant requires retry handling")
    programs, pages = dict(PROGRAMS), dict(PAGES)
    if cadence in ("periodic", "sof"):
        timed = assemble(Path(__file__).with_name("periodic.pio").read_text())
        grant, request = timed["periodic_waits"].instructions
        _patch(programs, "prefix_tx", "grant", grant)
        _patch(programs, "serve", "request", request)
        programs["tail_tx"] = timed["periodic_tx"]
    if cadence == "sof":
        programs.update(assemble(Path(__file__).with_name("sof.pio").read_text()))
        programs["arm_rx"] = programs["frame_start"]
        exchange, request, response, prepare, checked = programs["frame_patches"].instructions
        _patch(programs, "arm_poll", "exchange", exchange)
        _patch(programs, "serve", "request", request)
        _patch(programs, "serve", "response", response)
        _patch(programs, "check_rx", "prepare", prepare)
        _patch(programs, "check_rx", "checked", checked)
        guard = programs["frame_guard"].instructions
        header = programs["prefix_tx"]  # already copied by the grant patch
        assert len(guard) == header.public["grant"]
        header.instructions[:len(guard)] = guard
        pages.update({5: "send_frame", 10: "frame_crc", 11: "frame_pack", 12: "arm_data"})
    if ack_retry:
        programs.update(assemble(Path(__file__).with_name("retransmit.pio").read_text()))
        keep, push, zero, classify, pending = programs["retry_patches"].instructions
        # Silence leaves no run-complete IRQ 2. When the classifier
        # clears IRQ 5 on a missing header, only its fault IRQ 6 keeps
        # the next SOF out of the queue until cleanup finishes.
        _patch(programs, "arm_rx", "pending_flags", pending)
        _patch(programs, "frame_pack", "keep", keep)
        _patch(programs, "check_rx", "header", push)
        _patch(programs, "serve", "eop_status", zero)
        _patch(programs, "serve", "verdict", classify)
        pages.update({6: "classify_pid", 7: "retry_ack", 12: "retry_arm"})
        if early_grant:
            begin = programs["frame_guard"].public["decided"]
            stop = header.public["grant"]
            replacement = programs["retry_guard"].instructions
            assert len(replacement) == stop - begin
            header.instructions[begin:stop] = replacement
            _patch(programs, "tail_crc", "publish", keep)  # no second IRQ 7
        else:
            # Skip directly to launch and only set IRQ 0. The tail
            # calculation will raise IRQ 7 later, after the ACK has left.
            ack = programs["retry_ack"]
            _patch(programs, "retry_ack", "choose", ack.instructions[ack.public["serial"]])
            _patch(programs, "retry_ack", "launch", ack.instructions[ack.public["commit"]])
    return programs, pages


def receiver(host, programs, first_frame=None):
    """Load SM1. The token traversal exercises these same instructions."""
    rx = programs["check_rx"]
    cfg = SMConfig.for_program(rx)
    cfg.set_in_pins(DM).set_in_shift(True, True, 32).set_out_shift(True, False, 32)
    cfg.set_coder().set_crc().set_set_pins(27, 5).set_sideset_pins(24)
    cfg.set_jmp_pin(30).set_mov_status(False, 0).set_status_irq(6)
    cfg.set_watchdog_ticks(rx.public["reject"], 61 if first_frame is not None else 29)
    cfg.extctrl |= 1 << regs.EXTCTRL_PAGES_LSB
    host.load_program(programs["arm_rx"], 1)
    host.sm_init(1, cfg)
    host.sm_exec(1, isa.encode_set(isa.SET_Y, 0))
    if first_frame is not None:
        # Store the previous number inverted. The first page increments it.
        host.put(1, (~(first_frame - 1)) & 0x7FF)
        host.sm_exec(1, isa.encode_pull())


def arm(host, *, cadence="request", first_frame=0, ack_retry=False, early_grant=False):
    """From reset. Request input low and USB line idle during setup.
    Keep request low for the internal triggers. Timeout waits one
    millisecond after cleanup. Periodic starts each IN on a 1 ms tick.
    SOF uses the tick for a frame token, then issues IN.
    With ack_retry, ACK valid repeats of a previous DATA toggle
    without forwarding them or advancing the receive toggle.
    early_grant starts the fresh packet's Ethernet output during ACK.
    """
    if not 0 <= first_frame < 2048 or (first_frame and cadence != "sof"):
        raise ValueError("first_frame selects the initial 11-bit SOF number")
    programs, pages = image(cadence, ack_retry, early_grant)
    host.coder_config(nrzi=True, stuff=6, pair=DM)
    host.crc_config(0, 16, 0x8005, residue=0x800D, init_ones=True)
    seed = int(f"{crc32(PREFIX) ^ 0xFFFFFFFF:032b}"[::-1], 2)
    host.crc_config(1, 32, 0x04C11DB7, init=seed, send_inverted=True)
    host.pin_match({DM: 1, DP: 1})
    host.pin_match({DM: 0, DP: 0}, second=True)

    header = programs["prefix_tx"]
    cfg = SMConfig.for_program(header)
    cfg.set_in_pins(DM).set_jmp_pin(DP if cadence == "sof" else 27).set_watchdog_ticks(header.public["fault"], 29)
    cfg.set_out_pins(TD, 2).set_set_pins(TD, 2).set_out_shift(True, True, 10)
    cfg.set_mov_status(False, 0).set_status_irq(5 if cadence == "sof" else 7)
    host.load_program(header, 0)
    host.sm_init(0, cfg)
    host.put(0, 191)
    host.sm_exec(0, isa.encode_pull())
    host.sm_exec(0, isa.encode_out(isa.OUT_Y, 10))

    receiver(host, programs, first_frame if cadence == "sof" else None)

    cfg = SMConfig.for_program(programs["serve"])
    cfg.set_in_pins(DM).set_in_shift(True, True, 32).set_out_shift(True, False, 32)
    cfg.set_out_pins(DM, 2).set_coder().set_crc().set_tx_link()
    cfg.set_set_pins(24, 3).set_sideset_pins(27)
    cfg.set_jmp_pin(21).set_mov_status(False, 0).set_status_irq(4)
    if cadence == "timeout":
        cfg.set_watchdog_ticks(programs["serve"].public["poll"], 48_000)
    cfg.extctrl |= 1 << regs.EXTCTRL_PAGES_LSB
    host.load_program(programs["arm_poll"], 2)
    host.sm_init(2, cfg)
    host.sm_set_pins(2, 1 << DP, 3 << DM)

    tail = programs["tail_tx"]
    cfg = SMConfig.for_program(tail)
    cfg.set_jmp_pin(26).set_mov_status(False, 0).set_status_irq(7)
    cfg.set_out_pins(TD, 2).set_set_pins(TD, 2).set_tx_link()
    cfg.set_fifo_join("tx").set_out_shift(True, True, 32)
    if cadence in ("periodic", "sof"):
        cfg.set_sideset_pins(TD)
    host.load_program(tail, 3)
    host.sm_init(3, cfg)
    if cadence in ("periodic", "sof"):
        # Reload plus interrupt takes four clocks, then 11,999 ticks of
        # four clocks each. Compensate the 3,100-clock pause at twice
        # normal speed. Both constants count a final trip through zero.
        host.put(3, (1549 << 14) | 11998)
        host.sm_exec(3, isa.encode_pull())
        host.sm_exec(3, isa.encode_mov(isa.MOVD_ISR, isa.MOV_OP_NONE, isa.SRC_OSR))
        host.sm_exec(3, isa.encode_out(isa.OUT_Y, 14))
        host.sm_exec(3, isa.encode_out(isa.OUT_NULL, 18))

    for page, program in pages.items():
        host.store_page(page, programs[program])
    host.store_write(832, _header())
    host.look_up(0)
    host.enable_in_sync(15)
    host.bus.idle(350)
