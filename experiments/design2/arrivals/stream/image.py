"""Use the actual receive instructions and settings from the shipped driver."""
from pathlib import Path

from mimic import model
from mimic.asm import assemble
from mimic.drivers.ethernet import StoreEthernet
from mimic.sim import Sim


def generate():
    host = Sim().host
    init = host.sm_init
    settings = {}

    def capture(index, config, *args):
        if index == 0:
            settings.update(vars(config))
        init(index, config, *args)

    host.sm_init = capture
    examples = Path(model.__file__).resolve().parents[1] / "examples"
    tx = assemble((examples / "ethernet_tx.pio").read_text())
    rx = assemble((examples / "ethernet_store_rx.pio").read_text())
    port = StoreEthernet(host, tx, rx, 4, 6, pulse_log2=None)
    assert port.NEXT == 5 and port.WORDS == 761
    words = rx[port.RX_PROGRAM].instructions
    image = sum(word << (16 * i) for i, word in enumerate(words))
    lines = [f"localparam RX_ROM = 512'h{image:0128x};"]
    for field, value in settings.items():
        width = 24 if field == "wdt_limit" else 32
        lines.append(f"localparam RX_{field.upper()} = {width}'h{value:x};")
    Path("image.vh").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    generate()
