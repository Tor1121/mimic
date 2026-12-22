"""Optional destructive initialization before the first program on a fresh chip."""
from mimic import isa, regs as R
from mimic.store import WORDS


def clear_at_power_on(host):
    """Overwrite the whole store. Use only immediately after a cold reset.

    The store retains data over reset. Skip this if anything must survive.
    Loading through STORE_PTR would itself read an unwritten location.
    Machine 0 instead streams zeros without touching the host data port.
    """
    host.load_program([isa.encode_push()], 0)
    ctrl = R.sm_reg(0, R.SM_EXECCTRL)
    host.bus.write(ctrl, 0)         # wrap at instruction zero
    try:
        for start in (0, WORDS // 2):
            # A single stream with start == end would mean zero words.
            host.stream_rx(0, start, WORDS // 2)
            if not start:
                host.set_enabled(1)
            stop = (start + WORDS // 2) % WORDS
            host.bus.idle(WORDS)    # real SPI may return immediately
            for _ in range(WORDS):
                status = host.bus.read(R.STREAM_RX)
                if not status >> 31:
                    # The first stream must stop at 512. A disconnected
                    # return wire tied low must not pass as a completion.
                    if status != (stop << 16 | stop):
                        raise RuntimeError("incomplete store initialization")
                    break
                host.bus.idle(4)
            else:
                raise RuntimeError("receive stream did not finish")
    finally:
        host.bus.write(R.STREAM_RX, 0)
        host.set_enabled(1, False)
        host.sm_clear_fifos(0, R.SHIFTCTRL_RESET)
        host.sm_restart(1)
        host.bus.write(ctrl, R.EXECCTRL_RESET)
        host.bus.write(R.FDEBUG, 1 << R.FDEBUG_RXSTALL_LSB)
        host.load_program([0], 0)
        host.bus.write(R.IMEM_PTR, ((1 << host.n_sm) - 1) << R.IMEM_PTR_MASK_LSB)
