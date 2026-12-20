"""Long sweep. One deterministic payload per length, including padding."""
import pytest

from send import check_size


@pytest.mark.parametrize("size", range(1515))
def test_every_length(size):
    check_size(size)
