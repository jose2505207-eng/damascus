import pytest
from solution import clamp


def test_within():
    assert clamp(5, 0, 10) == 5


def test_below():
    assert clamp(-3, 0, 10) == 0


def test_above():
    assert clamp(42, 0, 10) == 10


def test_at_bounds():
    assert clamp(0, 0, 10) == 0
    assert clamp(10, 0, 10) == 10


def test_equal_bounds():
    assert clamp(7, 5, 5) == 5


def test_floats():
    assert clamp(1.5, 1.0, 2.0) == 1.5


def test_invalid_bounds():
    with pytest.raises(ValueError):
        clamp(1, 10, 0)
