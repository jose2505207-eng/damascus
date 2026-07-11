from solution import reverse_words


def test_basic():
    assert reverse_words("hello world") == "world hello"


def test_collapses_multiple_spaces():
    assert reverse_words("  the   quick brown  ") == "brown quick the"


def test_empty():
    assert reverse_words("") == ""


def test_whitespace_only():
    assert reverse_words("   \t  \n ") == ""


def test_single_word():
    assert reverse_words("solo") == "solo"


def test_tabs_and_newlines():
    assert reverse_words("a\tb\nc") == "c b a"


def test_unicode():
    assert reverse_words("café niño") == "niño café"
