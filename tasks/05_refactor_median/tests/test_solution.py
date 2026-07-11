import pytest
from solution import median


def test_odd():
    assert median([3, 1, 2]) == 2


def test_even():
    assert median([1, 2, 3, 4]) == 2.5


def test_even_two():
    assert median([10, 20]) == 15


def test_single():
    assert median([42]) == 42


def test_negatives():
    assert median([-5, -1, -3]) == -3


def test_empty_raises():
    with pytest.raises(ValueError):
        median([])


def test_does_not_mutate():
    data = [3, 1, 2]
    median(data)
    assert data == [3, 1, 2]
