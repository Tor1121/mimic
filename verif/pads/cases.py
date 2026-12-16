"""Replay the original model tests through their last stimulus, before decoding."""
import importlib.util
from pathlib import Path
import sys
from unittest.mock import patch

from mimic.sim import Sim
from .check import check

ROOT = Path(__file__).resolve().parents[2]
TESTS = ROOT / "sw/tests"
HELD = ROOT / "verif/heldout"


class RecordingComplete(Exception):
    """Boundary between a held-out stimulus and its external decoder."""


def load_test(path):
    # Held-out tests use unrelated modules all called "driver".
    spec = importlib.util.spec_from_file_location("pad_" + path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def replay(source, stimulus, args=(), stop=None):
    """Retain the original Sim traces even when the test returns nothing."""
    if "/" in source:
        directory = HELD / source
        name = directory.name
    else:
        directory, name = TESTS, source
    sims = []
    init = Sim.__init__

    def remember(sim, *a, **kw):
        init(sim, *a, **kw)
        sims.append(sim)

    paths = [str(directory), str(TESTS), *sys.path]
    with patch.object(sys, "path", paths), patch.dict(sys.modules), patch.object(Sim, "__init__", remember):
        sys.modules.pop("driver", None)
        module = load_test(directory / f"test_{name}.py")
        params = args(module) if callable(args) else args

        def finish(*values, **kwargs):
            # These two decoders include a final idle interval in the capture.
            if name in ("swim", "sle44xx"):
                values[0].run(1000)
            raise RecordingComplete

        if stop:
            owner, _, attr = stop.rpartition(".")
            setattr(getattr(module, owner) if owner else module, attr, finish)
        try:
            getattr(module, stimulus)(*params)
        except RecordingComplete:
            assert stop
        else:
            assert not stop, f"{source} did not reach {stop}"
    assert sims
    return sims


# Each tuple selects one physical chip and its pads. Separate records keep
# independent time origins for tests that instantiate two chips.
CASES = {
    "target": ("i2c_target", "test_what_the_wires_carried", (), None, [(0, 1), (4, 5)]),
    "clone": ("i2c_clone", "test_one_chip_does_both_one_after_the_other", (), None, [(0, 1)]),
    "clone-fast": ("i2c_clone", "test_the_clone_gives_the_same_answers_and_the_wires_carry_the_same",
                   (50,), None, [(0, 1), (0, 1)]),
    "rom": ("onewire_device", "test_reset_presence_and_read_rom", (), None, [(5, 3)]),
    "onewire": ("official_examples_more", "test_onewire_reset_write_and_read", (), None, [(3,)]),
    "search": ("onewire_search", "test_search_among_devices_sharing_short_and_long_prefixes", (), None, [(3,)]),
    "ps2-rx": ("own_protocols", "test_ps2_frames", (), None, [(2, 3)]),
    "ps2": ("more_protocols", "test_ps2_keyboard_to_computer", (), None, [(2, 3)]),
    "dht11": ("dht11", "test_published_measurement_at_timing_limits", lambda m: (m.FAST,), None, [(3,)]),
    "am2302": ("am2302", "test_sensor_reply", (1000, 652, 351), None, [(4,)]),
    "am230x": ("runs/am230x", "test_both_roles_through_the_spi_port", (), "judge", [(2, 5)]),
    "gpib-link": ("runs2/ieee488", "test_rate_chip_to_chip", (), None, [range(16)]),
    "gpib-poll": ("runs2/ieee488", "test_an_instrument_answers_a_parallel_poll_by_itself", (), "judge", [range(16)]),
    "gpib-device": ("runs2/ieee488", "test_an_instrument_with_an_address_keeps_off_the_others_data",
                    (0,), "judge", [range(16)]),
    "sda2506": ("runs2/sda2506", "test_memory_role_contents", (0,), "Pair.judge", [(0,), (0,)]),
    "cec": ("runs3/cec", "test_link", lambda m: (m.contents(0xCEC)[0],), "judge", [(0, 1)]),
    "swim": ("runs3/swim", "test_all_commands", (5,), "judge", [(0, 1)]),
    "swim-link": ("runs3/swim", "test_both_roles", (), "judge", [(0, 1), (0,)]),
    "sdq-read": ("runs3/sdq", "test_field", (1,), "judge", [(0, 1)]),
    "sdq-write": ("runs3/sdq", "test_write_buffer", (1,), "judge", [(0, 1)]),
    "sle": ("runs3/sle44xx", "test_transactions", lambda m: next(m.cases()), "decode", [(0, 3)]),
    "sle-compare": ("runs3/sle44xx", "test_protected", (), "decode", [(0, 3)]),
    # Additional shared-wire / active-low interfaces. Some intentionally
    # source high under their own electrical conventions.
    "lin": ("more_protocols", "test_lin_break_and_bytes", (), None, [(0,)]),
    "lin-node": ("lin", "test_the_node_answers_the_headers_it_owns", (), None, [(0, 1)]),
    "dali": ("dali_rx", "test_a_controller_asks_and_a_lamp_answers", (), None, [(0, 1, 2, 3), (0, 1)]),
    "can": ("can", "test_both_start_at_once_and_the_lower_identifier_goes_first",
            (0x555, 0x554), None, [(4, 5)]),
    "can-extended": ("can_extended", "test_send", (2,), None, [(4, 5)]),
    "can-errors": ("can_errors", "test_reintegration_on_separate_runs_of_eleven", (), None, [(4, 5)]),
    "vpw": ("runs3/sae_j1850_vpw", "test_answer_in_a_new_frame", (), "judge", [(14,)]),
    "pd": ("runs3/usb_power_delivery", "test_cable_and_resets", (), "judge", [(0,), (0,)]),
    "mdio": ("mdio", "test_clause22", (0x5AA5, 1), None, [(2,)]),
    "wiegand": ("more_protocols", "test_wiegand_pulses_and_cards", (), None, [(0, 1)]),
    "pjdl": ("runs3/pjdl", "test_frames", (), "judge", [(0, 1)]),
    "cjtag": ("runs3/cjtag", "exchange", lambda m: (m.CASES[0],), None, [(1, 2)]),
    "maple": ("runs2/maple_bus", "test_sends", (0,), "judge", [(0, 1)]),
    "pdi": ("runs2/avr_pdi", "test_three_contents", (1, 2), "Bench.judge", [(0,)]),
    "pdi-device": ("runs2/avr_pdi", "test_second_role_reads_from_the_store", (1,), "decode", [(0,)]),
}


def run(name):
    source, stimulus, args, stop, groups = CASES[name]
    sims = replay(source, stimulus, args, stop)
    if name == "target":
        sims = sims * 2
    assert len(sims) == len(groups)
    return [check(sim.out, sim.oe, pins) for sim, pins in zip(sims, groups)]
