"""Drive the renderer with a trace unrelated to either demo image."""
import zlib

import pytest

from render import raster, write_images


def black_frame():
    # One clock per nominal dot, active-low sync. Leave all colour pins
    # high during blanking to make a misplaced window visible.
    blank = bytes([15]) * 96 + bytes([47]) * 704
    visible = blank[:144] + bytes([48]) * 640 + blank[-16:]
    after_sync = blank * 33 + visible * 480 + blank * 10
    return bytearray(blank * 2 + bytes(v | 64 for v in after_sync))


def image_data(path):
    # Compare decompressed RGB samples, including the zero filter byte.
    data = path.read_bytes()
    assert data.startswith(b'\x89PNG\r\n\x1a\n')
    tag = data.index(b'IDAT')
    size = int.from_bytes(data[tag - 4:tag], "big")
    return zlib.decompress(data[tag + 4:tag + 4 + size])


def test_one_pin_sample_changes_one_dot(tmp_path):
    frame = black_frame()
    x, y = 321, 123
    sample = (35 + y) * 800 + 144 + x
    changed = frame.copy()
    changed[sample] |= 8 | 2  # bright green
    # Vary the idle lead-in and put an unrelated frame between the two.
    middle = frame.copy()
    middle[sample] |= 1
    write_images(bytes([96]) * 73 + frame + middle + changed + frame[:1], tmp_path)
    black = bytes(480 * (1 + 3 * 640))
    pos = y * (1 + 3 * 640) + 1 + 3 * x
    assert image_data(tmp_path / "bars.png") == black
    assert image_data(tmp_path / "text.png") == black[:pos] + bytes([85, 255, 85]) + black[pos + 3:]


def test_sync_and_blanking():
    frame = black_frame()
    frame[35 * 800 + 144] |= 1
    frame[35 * 800 + 145] = 96 | 7  # blanked despite RGB high
    frame[514 * 800 + 783] |= 4
    rows = raster(frame)
    assert rows[0][:6] == bytes([170, 0, 0, 0, 0, 0])
    assert rows[-1][-3:] == bytes([0, 0, 170])
    # Remove one HS pulse. The decoder must notice even at a fixed file size.
    frame[800:896] = bytes([32]) * 96
    with pytest.raises(ValueError, match="525 lines"):
        raster(frame)


def test_measured_line_includes_both_edges():
    # At 1525 clocks per line both boundaries fall exactly on half ticks.
    blank = bytes(183) + bytes([32]) * (1525 - 183)
    visible = blank[:275] + bytes([63]) * 1220 + blank[-30:]
    frame = blank * 2 + bytes(v | 64 for v in blank * 33 + visible * 480 + blank * 10)
    assert raster(frame) == [b'\xff' * (3 * 640)] * 480
