import pytest
from solution import chunk


def test_divisible():
    assert chunk([1, 2, 3, 4], 2) == [[1, 2], [3, 4]]


def test_remainder():
    assert chunk([1, 2, 3, 4, 5], 2) == [[1, 2], [3, 4], [5]]


def test_empty():
    assert chunk([], 3) == []


def test_size_one():
    assert chunk([1, 2, 3], 1) == [[1], [2], [3]]


def test_size_larger_than_list():
    assert chunk([1, 2], 5) == [[1, 2]]


def test_invalid_size():
    with pytest.raises(ValueError):
        chunk([1, 2, 3], 0)
    with pytest.raises(ValueError):
        chunk([1, 2, 3], -1)
