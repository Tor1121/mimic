"""Mixed programs on the real core bus. No SPI, sockets or devices."""
import os
import random
import struct

import cocotb

from mimic import regs as R
from mimic.peers_eth import Cable
from pair_cases import cases
from test_lockstep import start, u


def packed(words):
    return int.from_bytes(struct.pack(f'<{len(words)}H', *words), 'little')


def compare(dut, m):
    core = dut.dut
    assert u(core.pins) == m.pin_vector(u(dut.pads_in))
    assert u(dut.fifo_status) == m.intr() & 255
    assert u(dut.hostnib) == m.syscfg >> 2 & 3
    assert u(dut.hostw) == sum((s.extctrl >> 8 & 7) << (3*i) for i, s in enumerate(m.sm))
    assert (u(core.sw_setup), u(core.sw_go)) == (m.sw_stage == 1, m.sw_stage == 2)
    for name in ('sw_data sw_addr iw_mask iw_addr inte syscfg sync_bypass in_inv out_inv oe_inv sync0 sync1 input_stage '
                 'pin_match_b match_b_q pio_compat mrx_clock cod_ctrl crc_route').split():
        assert u(getattr(core, name)) == getattr(m, name), name
    for unit, ref in [(core.u_crc, m.core), (core.u_aux_crc, m.aux)]:
        assert (u(unit.crc), u(unit.owner), u(unit.vpin), u(unit.was_en), u(unit.ctrl)) == (
            ref.crc_reg, ref.crc_owner, ref.vpin_out, ref.crc_was_en, ref.crc_ctrl)
        for i, suffix in enumerate(('a', 'b')):
            for field in ('poly', 'res', 'seed'):
                assert u(getattr(unit, field+'_'+suffix)) == getattr(ref, 'crc_'+field)[i]
    assert u(core.u_mrx.phase_hi) == m.mrx_phase_hi
    assert u(core.u_store.bank) == m.bank
    assert u(core.u_store.fair_pages) == m.fair_pages
    for i, sm in enumerate(m.sm):
        # The FIFO and active SM datapaths are checked by Lockstep.step.
        g = core.g_sm[i]
        assert u(g.u_sm.wait_index) == sm.wait_index
        assert u(g.u_sm.child_blocked) == sm.child_blocked
        assert u(g.u_sm.held_valid) == bool(sm.held)
        if sm.held:
            assert (u(g.u_sm.held_dir), u(g.u_sm.held_set), u(g.u_sm.held_data)) == sm.held
        assert u(g.mem) == packed(m.imem[i])
        for field in ('clkdiv', 'execctrl', 'shiftctrl', 'pinctrl', 'extctrl'):
            assert u(getattr(g, 'r_'+field)) == getattr(sm, field), field
    for vector, words in [(dut.pair_lower, m.mem), (dut.pair_upper, m.upper)]:
        diff = u(vector) ^ packed(words)
        assert not diff, f'{vector._name} row {(diff.bit_length()-1)//16}'


# Only count transfers, evaluated instructions or transitions. Never infer
# activity from a configuration write or from two enables being high.
def events(m, before, bus):
    a, b, irq, div, pending, old, stage = before
    result = set()
    for what, label in [('macro: tx', 'TX'), ('macro: rx_store', 'RX'),
                        ('macro: look', 'Lookup'), ('macro: write at an address', 'Write'),
                        ('macro: page', 'Page'), ('host write waits', 'Deferred')]:
        if what in m.did:
            result.add(label)
    if 'page asked by a program' in m.did:
        result.add('SelfPage')
    if 'engine: page_word' in m.did:
        result.add('Program')
    if bus and bus[0] == 'r' and 32 <= bus[1] < 96 and 9 <= bus[1] % 16 <= 13:
        result.add('Debug')
    if 'TX' in result and m.tx.wide:
        result.add('Wide')
    if 'Lookup' in result and m.rx.bytes:
        result.add('Byte')
    if 'swap done' in m.did and m.fair_pages and sum(pending) >= 2 and m.pg_sm != pending.index(True):
        result.add('Rotate')
    if a != m.match_q:
        result.add('MatchA')
    if b != m.match_b_q:
        result.add('MatchB')
    if irq != m.irq:
        result.add('IRQ')
    if m.linked:
        result.add('Link')
    if m.status_held:
        result.add('Status')
    if m.edge_synced:
        result.add('Edge')
    if bus:
        result.add('Host')
    if old != m.bank:
        result.add('Bank')
    if stage != m.input_stage and m.pio_compat & 16:
        result.add('Stage')
    for i, e in enumerate(m.last):
        if not e:
            continue
        if e.evaluated and m.measured and e.instr == 0xc021 and e.irq_set:
            result.add('Measured')
        if e.evaluated and m.v0 and e.instr == 0xa061:
            result.add('V0')
        if e.evaluated and m.pio_compat & 2 and e.instr == 0xa039:
            result.add('Mov')
        if e.evaluated and e.instr == 0xa000 and m.sm[i].sticky and e.pins_mask:
            result.add('Sticky')
        if e.wdt_fire and m.sm[i].wdt_exact:
            result.add('Exact')
        if e.wdt_fire:
            result.add('Watchdog')
        if e.evaluated and div[i] != m.sm[i].div_cnt:
            result.add('Divider')
        if e.coded and e.coded != 'rx wait':
            result.add('Coder')
        if 'stuff' in e.coded:
            result.add('Stuff')
        if e.cod_flip:
            result.add('Flip')
        if e.mrx_take:
            result.add(('RX40', 'RX48', 'Track')[m.mrx_clock])
        if e.instr == 0x80a1 and e.evaluated and not e.stalled and m.sm[i].extctrl >> 31:
            result.add('Peek')
        if e.crc_bit >= 0 or e.crc_sent:
            for unit, label in [(m.core, 'CRC'), (m.aux, 'Aux')]:
                if unit.crc_was_en and unit.crc_owner == i:
                    result.add(label)
    return result


@cocotb.test()
async def feature_pairs(dut):
    ls = await start(dut)
    m = ls.model
    pairs = {}
    recent = {}

    async def tick(*args, **kwargs):
        before = (m.match_q, m.match_b_q, m.irq, [s.div_cnt for s in m.sm],
                  m.pend[:], m.bank, m.input_stage)
        value = await ls.step(*args, **kwargs)
        compare(dut, m)
        for label in sorted(events(m, before, kwargs.get('bus'))):
            for other, when in recent.items():
                if label != other and ls.cycles - when <= 3:
                    pairs.setdefault(tuple(sorted((label, other))), (name, ls.cycles))
            recent[label] = ls.cycles
        return value

    async def write(a, v):
        await tick(bus=('w', a, v))
        for _ in range(5):
            await tick()

    for name, (writes, checks) in cases.items():
        dut._log.info(name)
        await ls.reset()
        recent.clear()
        for a, v in writes:
            await write(a, v)
        for a, mask, expected in checks:
            actual = await tick(peek=a)
            assert actual & mask == expected, (name, hex(actual), hex(expected))

    seeds = int(os.getenv('PAIR_SEEDS', '1'))
    assert seeds > 0
    for seed in range(seeds):
        rng = random.Random(0x66b + seed)
        # Manchester in three clock modes, then NRZI and equal-level stuffing.
        for mode in range(5):
            name = f's{seed}m{mode}'
            dut._log.info(name)
            recent.clear()
            await ls.reset()
            manch = mode < 3
            lookup = mode in (0, 2, 3)
            byte = mode == 2
            bank = (10, 5, 2, 13, 10)[mode]
            # INPUT_STAGE and MEASURED throughout. V0 and PAD_INPUTS in the last two.
            await write(R.PIO_COMPAT, 0x57 if manch else 0xdf)
            await write(R.CTRL, 0xff0)
            await write(R.MRX_CLOCK, mode if manch else 0)
            await write(R.CODER_CTRL, 0x5a0 if manch else (0x15 if mode == 3 else 0x804))
            await write(R.PIN_MATCH, 1 << 16)
            await write(R.PIN_MATCH_B, 2 << 16)
            await write(R.CRC_ROUTE, 2)
            await write(R.CRC_POLY_A, 0x80050000)
            await write(R.CRC_POLY_B, 0x10210000)
            await write(R.CRC_CTRL, 0x101)
            await write(R.PAGE_ORDER, 1)
            await write(R.INTE, 65535)
            # SM0 receives and times out. SM1 transmits pairs of pads.
            # SM2 alternates addressed writes and reads, or feeds SM3.
            # SM3 tests the flag and waits with a divided clock.
            reader = [0xe001, 0x4001, 0x0041, 1]
            sender = [0xe005, 0x80a1, 0x80a0, 0xe02f, 0x6001, 0x0044, 1]
            questions = ([] if byte else [0xa0c2, 0x8020]) + [0xe035, 0xa0c1, 0x8020, 0x80a0, 0xa027, 0]
            source = [0x4008, 0x8020, 0]
            waiter = ([] if lookup else [0x80a1, 0x80a0]) + [0xa025, 0xc021, 0]
            for i, (prog, ext, pins) in enumerate([
                    (reader, 0x40035000, 3 << 26 | 24 << 5),
                    (sender, 0x80005000, 3 << 26 | 24 << 5 | 2 << 20 | 8),
                    (questions if lookup else source, 0x2000, 2 << 15),
                    (waiter, 0x04018000 if lookup else 0x84018800, 0)]):
                base = 32 + 16*i
                await write(R.IMEM_PTR, 256 << i)
                for word in prog:
                    await write(R.IMEM_DATA, word)
                await write(base+5, pins)
                await write(base+8, ext)
                await write(base+14, 7)
                if i >= 2:
                    await write(base, 0x20000 | rng.randrange(256) << 8)
            if lookup and not byte:
                await write(R.sm_reg(2, R.SM_TXF), 0x04150000 | rng.randrange(65536))
                await write(R.sm_reg(2, R.SM_INSTR), 0x80a0)
                await write(R.sm_reg(2, R.SM_INSTR), 0xa047)
            # Both halves are initialized through the bus before use.
            for half in range(2):
                await write(R.STORE_BANK, half)
                await write(R.STORE_PTR, 0)
                for j in range(32):
                    await write(R.STORE_DATA, [0xe020 | half, 0xc004, 0xa025, 0][j] if j < 4
                                else rng.randrange(65536))
            await write(R.STORE_BANK, bank)
            await write(R.STORE_PTR, 21)
            await write(R.STREAM_TX, 0x98200004)
            await write(R.STREAM_RX, (0xe8000000 if byte else 0xe4000000) if lookup else 0x801e0004)
            await write(R.sm_reg(0, R.SM_SHIFTCTRL), 0x000d0000 | 16 << 20)
            await write(R.CTRL, 15)
            wire = Cable(sample_ns=500 / (48 if mode in (1, 2) else 40))
            wire.send(rng.randbytes(5), gap=500)
            # After the preamble, keep a higher and a lower request
            # pending when SM2 finishes. Rotation should select SM3.
            first = 390 if mode in (1, 2) else 318
            schedule = {first: (R.PAGE_LOAD, 512), first+12: (R.PAGE_LOAD, 768), first+24: (R.PAGE_LOAD, 0),
                        first-30: (R.STORE_BANK, bank ^ 1), first-18: (R.IRQ_FORCE, 16)}
            for t in range(690):
                pads = rng.randrange(64)
                mid = pads | wire.sample() << 6
                pads |= wire.sample() << 6
                bus = None
                if t % 6 == 0:
                    a, v = schedule.get(t, rng.choice([
                        (R.IRQ, 2), (R.IRQ_FORCE, 16), (R.IRQ, 16), (R.PIN_MATCH, 65536 | (pads & 1)),
                        (R.PIN_MATCH_B, 131072 | (pads & 2)), (R.STORE_BANK, bank ^ rng.randrange(2)),
                        (R.sm_reg(2, R.SM_CLKDIV), 0x20000 | rng.randrange(256) << 8), (R.INTE, rng.randrange(65536)),
                        (R.PAD_IN_INV, rng.randrange(4)), (R.sm_reg(3, R.SM_INSTR), 0xa142) if t < first else (R.IRQ_FORCE, 16)]))
                    bus = ('w', a, v)
                await tick(pads, bus=bus, mid=mid, peek=R.PINS)
            dut._log.info('actions %s', sorted(recent))
            if manch:
                assert ('RX40', 'RX48', 'Track')[mode] in recent
    # Keep the lookup machine off the page queue. Its questions must
    # still use free SRAM slots between consecutive program writes.
    name = 'independent_page'
    recent.clear()
    await ls.reset()
    await write(R.PIO_COMPAT, 0xd3)
    await write(R.CTRL, 0xff0)
    await write(R.STORE_BANK, 9)
    await write(R.STORE_PTR, 0)
    for _ in range(32):
        await write(R.STORE_DATA, 0xe000)
    await write(R.STORE_BANK, 8)
    await write(R.STORE_PTR, 21)
    await write(R.STORE_DATA, 0xabcd)
    await write(R.sm_reg(0, R.SM_PINCTRL), 5 << 26 | 27 << 5)
    await write(R.sm_reg(0, R.SM_EXTCTRL), 1 << 29)
    await write(R.sm_reg(2, R.SM_EXTCTRL), 0x80000800)
    await write(R.sm_reg(2, R.SM_PINCTRL), 2 << 20 | 8)
    await write(R.sm_reg(2, R.SM_EXECCTRL), 31 << 12 | 1 << 17)
    await write(R.PIN_MATCH, 65536)
    await write(R.PIN_MATCH_B, 131072)
    await write(R.STREAM_RX, 0xf4000000)
    await write(R.sm_reg(3, R.SM_TXF), 0x04150013)
    await write(R.sm_reg(3, R.SM_INSTR), 0x80a0)
    await write(R.sm_reg(3, R.SM_INSTR), 0xa047)
    for i, program in enumerate((
            [0xe000],  # self-page
            [0x4008, 0x8020, 0],  # producer
            [0x80a1, 0x80a0, 0xa000, 0xa039, 0xa061, 0],  # linked consumer
            [0xa0c2, 0x8020, 0xe035, 0xa0c1, 0x8020, 0x80a0, 0])):
        await write(R.IMEM_PTR, 256 << i)
        for word in program:
            await write(R.IMEM_DATA, word)
    await write(R.CTRL, 15)
    for t in range(240):
        bus = ('r', 73 + t // 6 % 5) if t % 6 == 0 else None
        await tick(t % 4, bus=bus, peek=R.PINS)
    assert m.swaps >= 2
    for a, b in [('Lookup', 'Page'), ('Write', 'Link'), ('TX', 'Write'),
                 ('Page', 'Wide'), ('CRC', 'Aux'), ('Exact', 'Coder'),
                 ('MatchA', 'MatchB'), ('IRQ', 'Measured'), ('Link', 'Peek')]:
        assert tuple(sorted((a, b))) in pairs, (a, b)
    dut._log.info('pairs %d in %d clocks', len(pairs), ls.cycles)
    if os.getenv('PAIR_REPORT'):
        with open(os.environ['PAIR_REPORT'], 'w') as out:
            for (a, b), (case, cycle) in sorted(pairs.items()):
                print(a, b, case, cycle, file=out)
