from solution import is_palindrome


def test_simple():
    assert is_palindrome("racecar")


def test_phrase():
    assert is_palindrome("A man, a plan, a canal: Panama")


def test_not_palindrome():
    assert not is_palindrome("hello")


def test_empty():
    assert is_palindrome("")


def test_punctuation_only():
    assert is_palindrome(".,!?")


def test_mixed_case_and_digits():
    assert is_palindrome("1A2b2a1")


def test_unicode_letters():
    assert is_palindrome("Àn n\u00c0")
