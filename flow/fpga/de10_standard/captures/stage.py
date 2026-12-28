"""Make the exact Pico filesystem offline. Copy only to a clean bench Pico."""
from pathlib import Path
import shutil
import sys

from vectors import generate

HERE = Path(__file__).resolve().parent
SW = HERE.parents[3] / 'sw'


def stage(root):
    root.mkdir()
    for folder, names in [
        ('mimic', '__init__ isa regs program host spi'),
        ('mimic/drivers', '__init__ usb_device usb_panel usb_reports'),
        ('board', 'pico_fpga programs selftest store_demo witness usb_demo'),
    ]:
        dest = root if folder == 'board' else root / folder
        dest.mkdir(exist_ok=True)
        for name in names.split():
            shutil.copy(SW / folder / (name + '.py'), dest)
    shutil.copy(HERE / 'january.py', root)
    generate(root / 'jan_vectors')


if __name__ == '__main__':
    stage(Path(sys.argv[1]))
