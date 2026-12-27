"""Older register scripts and equivalent tiny rp2.asm_pio kernels."""
from steps import ROOT, lock
from unittest.mock import patch


def replay_old(name, model):
    if name in ("in_stall", "pico_random"):
        from mimic import sim
        import pico_random
        import test_silicon
        factory = sim.Sim

        def measured():
            with patch.object(sim, "Mimic", model):
                bench = factory(store=False)
            bench.model.write(lock.R.PIO_COMPAT, 0x50)
            return bench

        if name == "in_stall":
            with patch.object(test_silicon, "Bench", measured):
                for args in test_silicon.MEASURED:
                    test_silicon.test_an_in_that_waits_for_room_is_as_on_an_rp2040(*args, 1)
        else:
            with patch.object(sim, "Sim", measured):
                assert pico_random.cmd_rehearse() == 0
        return
    matches = list(ROOT.glob("pio_"+name+"-20*.txt"))
    if name != "corner_cases":
        assert len(matches) == 1 and matches[0].read_text().strip()
    if name in ("input_age", "irq_release"):
        import test_silicon_readings as readings
        with patch.dict(
                lock.Registers.__init__.__globals__, Mimic=model):
            lines = readings.run((ROOT/("pio_"+name+".py")).read_text(), 0x50)
        assert lines == readings.pico(matches[0].name)
        return

    # Hand translations of the short rp2 decorators. Relocate to zero.
    b = 0x50200000
    def kernel(words, shift=0, tx=(), restart=0, inject=False):
        regs = lock.Bus(name, None, model)
        for j, w in enumerate(words):
            regs[b+72+4*j] = w
        for i in range(2 if name == "restart_edge" else 1):
            r = b+200+24*i
            regs[r+4] = (len(words)-1) << 12
            regs[r+8] = shift
            for w in tx:
                regs[b+16+4*i] = w
        if name == "inject_delay":
            regs[b+200] = 60000 << 16
            regs[b] = 0x101
            regs[b] = 0
            if inject:
                regs[b+216] = 0xa042
            if restart:
                regs[b] = restart
            regs[b] = 0x101
            regs[b] = 0
        else:
            mask = 3 if name == "restart_edge" else 1
            regs[b] = 0x101*mask
            for j in range(40):
                regs.tick(("w", lock.R.CTRL, mask | restart) if j == 17 else None)

    if name == "corner_cases":
        for words, shift, tx in (
            ([0x6028, 0x80a0, 0xa0c7, 0x8020], 0xa0000, (0x11223344, 0x55667788)),
            ([0x6028, 0x80a0, 0x6048, 0xa0c2, 0x8020], 0x100a0000, (0xa1, 0xb2, 0xc3)),
            ([0x6028, 0xa042, 0xa042, 0xa0c7, 0x8020], 0x100a0000, (0xa1, 0xb2)),
            ([0x80a0, 0x6020, 0xa0c7, 0x8020], 0x80000, (0xffffffff,))):
            kernel(words+[len(words)], shift, tx)
        # D and D-prime are the whole-word cases in in_stall.
        replay_old("in_stall", model)
    elif name == "inject_delay":
        kernel([0xbf42, 0xa042])
        kernel([0xbf42, 0xa042], restart=16)
        kernel([0xbf42, 0xa042], inject=True)
    elif name == "restart_edge":
        for mask in (0, 16, 32):
            kernel([0x8080]*2, restart=mask)
    elif name == "txstall":
        for word, data in ((0x80c0, ()), (0x80a0, ()), (0xa042, ()), (0x80c0, (1,))):
            kernel([word], tx=data)
    elif name == "reserved":
        from test_silicon_reserved import QUESTIONS
        from mimic import asm
        for body, w, tx, config in QUESTIONS.values():
            p = asm.assemble_one(".program t\n"+body.format(w=".word 0x%04x"%w)+"done:\n jmp done\n")
            shift = 0
            for key, (right, auto, threshold) in config.items():
                shift |= ((right << 18 | auto << 16) << (key == "out_shift"))
                shift |= (threshold & 31) << (25 if key == "out_shift" else 20)
            kernel(p.instructions, shift, tx)
    else:
        raise ValueError(name)
