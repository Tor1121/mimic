"""At the model's maximum release delay, leave at least one clock to spare."""
import test_i2c as bus
from test_lift_limits import Controller


def test_high_after_a_one_microsecond_rise():
    b = Controller(standard=True, clock=48, data=48)
    scl, sda = bus._three_transfers(b)
    times = bus.bus_times(scl, sda, 1000 / 48)
    assert times['clock high'] >= 193 * 1000 / 48, times
    assert times['clock low'] >= 227 * 1000 / 48, times
    assert all(times[k] >= limit for k, limit in bus.STANDARD_MODE.items())
