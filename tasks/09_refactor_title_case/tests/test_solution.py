from solution import title_case


def test_basic():
    assert title_case("hello world") == "Hello World"


def test_collapses_whitespace():
    assert title_case("hello   WORLD") == "Hello World"


def test_apostrophe():
    assert title_case("don't stop") == "Don't Stop"


def test_empty():
    assert title_case("") == ""


def test_whitespace_only():
    assert title_case("   ") == ""


def test_mixed_case():
    assert title_case("mIxEd CaSe") == "Mixed Case"


def test_unicode():
    assert title_case("café niño") == "Café Niño"
