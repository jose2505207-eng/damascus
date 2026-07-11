from solution import edit_distance


def test_classic():
    assert edit_distance("kitten", "sitting") == 3


def test_equal():
    assert edit_distance("abc", "abc") == 0


def test_empty_a():
    assert edit_distance("", "abc") == 3


def test_empty_both():
    assert edit_distance("", "") == 0


def test_pure_insertion():
    assert edit_distance("cat", "cats") == 1


def test_substitution():
    assert edit_distance("flaw", "lawn") == 2


def test_symmetric():
    assert edit_distance("sunday", "saturday") == 3
    assert edit_distance("saturday", "sunday") == 3


def test_unicode():
    assert edit_distance("café", "cafe") == 1
