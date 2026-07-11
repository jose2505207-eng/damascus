from solution import rle_encode


def test_basic():
    assert rle_encode("aaabbc") == "a3b2c1"


def test_all_distinct_still_counted():
    assert rle_encode("abc") == "a1b1c1"


def test_empty():
    assert rle_encode("") == ""


def test_single_char():
    assert rle_encode("z") == "z1"


def test_long_run():
    assert rle_encode("x" * 12) == "x12"


def test_unicode():
    assert rle_encode("ααβ") == "\u03b12\u03b21"
