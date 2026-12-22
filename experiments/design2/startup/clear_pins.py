"""Initialize the whole store, then use the unmodified frame reader."""
import readback


def prefix(work, clock):
    from clear import clear_at_power_on
    from mimic import regs as R
    from mimic.spi import SpiBus
    from mimic.store import StoreHost

    commands = []
    # Each stream must end at its specified stop address, with run low.
    status = [512 << 16 | 512, 0]

    def exchange(tx):
        if tx[0] == R.STREAM_RX:
            data, mask = status.pop(0).to_bytes(4, "little"), 0xffffffff
        elif tx[0] & 128:
            data, mask = bytes(4), 0
        else:
            raise ValueError("unexpected read")
        commands.append(f"transfer({len(tx)*8}, 40'h{tx.hex()}, 32'h{data.hex()}, 32'h{mask:08x});")
        return bytes(1) + data

    def idle(cycles):
        commands.append(f"#{cycles * 2 * round(500000 / clock)};")

    clear_at_power_on(StoreHost(SpiBus(exchange, idle)))
    if status:
        raise ValueError("one of the streams went unchecked")
    (work / "initialize.vh").write_text("\n".join(commands) + "\n")


if __name__ == "__main__":
    readback.main(prefix)
