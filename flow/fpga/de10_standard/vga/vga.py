"""DE10-Standard VGA demo. The host can idle after show()."""
from mimic import regs as R
from mimic.host import SMConfig
from vga_programs import horizontal, vertical, pixels

WIDTH, HEIGHT = 80, 48


def bars():
    """White, yellow, cyan, green, magenta, red, blue and black."""
    return [bytearray((15, 3, 6, 2, 5, 1, 4, 0)[x // 10] for x in range(WIDTH))
            for _ in range(HEIGHT)]


def picture():
    """A framed VGA title over a striped horizon."""
    image = [bytearray(WIDTH) for _ in range(HEIGHT)]
    glyphs = (
        (17, 17, 17, 17, 17, 10, 4),
        (14, 17, 16, 23, 17, 17, 14),
        (14, 17, 17, 31, 17, 17, 17),
    )
    for y, row in enumerate(image):
        for x in range(WIDTH):
            if x in (0, 79) or y in (0, 47):
                row[x] = 6
            elif 5 <= x < 75 and 34 <= y < 43:
                row[x] = (3, 1, 5)[(y - 34) // 3]
    for i, glyph in enumerate(glyphs):
        for y, bits in enumerate(glyph):
            for x in range(5):
                if bits & (16 >> x):
                    left = 6 + 24 * i + 4 * x
                    for dy in range(3):
                        row = image[8 + 3 * y + dy]
                        row[left:left + 4] = b'\x0f' * 4
    return image


def pack(image):
    if len(image) != HEIGHT or any(len(row) != WIDTH for row in image):
        raise ValueError("need 80 x 48 pixels")
    words = []
    for row in image:
        if any(not 0 <= p <= 15 for p in row):
            raise ValueError("need four-bit pixels")
        for x in range(0, WIDTH, 4):
            words.append(row[x] | row[x + 1] << 4 | row[x + 2] << 8 | row[x + 3] << 12)
    words.reverse()  # SM2 counts down from address 960 to 1
    return words


def update(host, image):
    """Replace the picture in place over SPI. Scanout continues."""
    words = pack(image)
    bus = host.bus
    bus.write(R.STORE_PTR, 1)
    for word in words:
        bus.write(R.STORE_DATA, word)
    bus.write(R.STORE_PTR, 1)
    for address, word in enumerate(words, 1):
        if bus.read(R.STORE_DATA) & 0xffff != word:
            raise ValueError("store readback failed at word %d" % address)


def show(host, image):
    bus = host.bus
    bus.write(R.STREAM_RX, 0)
    bus.write(R.STREAM_TX, 0)
    host.clear()
    update(host, image)

    for sm, program in enumerate((horizontal, vertical, pixels)):
        host.load_program(program, sm)
        cfg = SMConfig.for_program(program)
        if sm == 2:
            cfg.set_out_pins(0, 4).set_set_pins(0, 4).set_sideset_pins(4)
            cfg.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
            cfg.set_jmp_pin(R.VPIN_IRQ_LSB + 4)
        else:
            cfg.set_set_pins(5 + sm, 1)
        host.sm_init(sm, cfg)
    host.put(1, 47)
    host.sm_set_pins(0, 0x60, 0x7f)
    host.sm_set_pindirs(0, 0x7f, 0x7f)
    bus.write(R.STREAM_RX, (1 << 31) | (1 << R.STREAM_LOOK_LSB) | (2 << 28))
    host.enable_in_sync(7)


def run(host, seconds=5):
    import time
    show(host, bars())
    time.sleep(seconds)
    update(host, picture())
