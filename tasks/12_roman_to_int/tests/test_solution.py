import pytest
from solution import roman_to_int


def test_simple():
    assert roman_to_int("III") == 3


def test_subtractive_four():
    assert roman_to_int("IV") == 4


def test_subtractive_nine():
    assert roman_to_int("IX") == 9


def test_fifty_eight():
    assert roman_to_int("LVIII") == 58


def test_big():
    assert roman_to_int("MCMXCIV") == 1994


def test_empty():
    assert roman_to_int("") == 0


def test_invalid_char():
    with pytest.raises(ValueError):
        roman_to_int("IIA")
