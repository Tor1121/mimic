"""Check a proposed set of SMConfig objects before touching the host bus.

    from mimic.pins import check_outputs
    masks = check_outputs({0: uart, 1: spi}, host_irq=True)
    host.sm_init(0, uart)
    host.sm_init(1, spi)

Use the final configurations of *all* concurrent machines, including any
already running. Repeat the check when remapping pins. This is a static
check. It neither locks pins nor observes host writes, old output enables or
pending coder transitions. The chip still allows intentional sharing.
"""

from . import regs as R


def _pads(base, width):
    # A window can start on a virtual pin and wrap back to pad zero.
    bits = ((1 << width) - 1) << (base & 31)
    return (bits | (bits >> 32)) & 0xffff


def output_mask(cfg):
    """Physical positions that a machine could write, including directions.

    Count the configured windows even if the current program never uses
    them. A forced or computed instruction can write the same windows.
    Exclude inputs and virtual pins. Include GPIO11 here so check_outputs
    can report that the corresponding output is always MISO.
    """
    p = cfg.pinctrl
    out = min(32, (p >> R.PINCTRL_OUT_COUNT_LSB) & 63)
    if (cfg.extctrl >> R.EXTCTRL_CODER_LSB) & 1:
        # A Manchester second half writes the pair independently of OUT_COUNT.
        out = max(out, 2)
    sets = min(5, (p >> R.PINCTRL_SET_COUNT_LSB) & 7)
    side = min(5, (p >> R.PINCTRL_SIDESET_COUNT_LSB) & 7)
    if (cfg.execctrl >> R.EXECCTRL_SIDE_EN_LSB) & 1:
        side = max(0, side - 1)
    mask = _pads(p >> R.PINCTRL_SIDESET_BASE_LSB, side)
    if (cfg.execctrl >> R.EXECCTRL_SIDE_PINDIR_LSB) & 1:
        mask &= 0xff
    return (mask | _pads(p >> R.PINCTRL_OUT_BASE_LSB, out)
            | _pads(p >> R.PINCTRL_SET_BASE_LSB, sets))


def check_outputs(configs, host_irq=False, quad_reads=False):
    """Return {sm: output_mask} or raise ValueError identifying a conflict.

    Supply a mapping from machine index to SMConfig. One machine may write
    the same pad in several ways. Different machines must have disjoint
    windows, even for a direction and a level. Set host_irq if using GPIO10
    for interrupts and quad_reads if SPI reads can borrow outputs 8 to 10.
    Several machines can sample the same input. Shared FIFOs, IRQs, virtual
    pins, global settings and external wiring are outside this check.
    """
    owners = {11: "host MISO"}
    if host_irq:
        owners[10] = "host IRQ"
    if quad_reads:
        for pin in range(8, 11):
            owners[pin] = "quad read"
    masks = {}
    for sm, cfg in configs.items():
        if not isinstance(sm, int) or not 0 <= sm < 4:
            raise ValueError("expected a machine index from 0 to 3")
        mask = output_mask(cfg)
        name = "SM%d" % sm
        for pin in range(16):
            if (mask >> pin) & 1:
                if pin in owners:
                    raise ValueError("GPIO%d used by %s and %s" % (pin, owners[pin], name))
                owners[pin] = name
        masks[sm] = mask
    return masks
