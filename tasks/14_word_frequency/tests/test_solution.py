from solution import top_words


def write(tmp_path, text):
    p = tmp_path / "text.txt"
    p.write_text(text, encoding="utf-8")
    return str(p)


def test_basic(tmp_path):
    path = write(tmp_path, "the cat sat the mat the")
    assert top_words(path, 1) == [("the", 3)]


def test_tie_break_alphabetical(tmp_path):
    path = write(tmp_path, "banana apple banana apple cherry")
    assert top_words(path, 2) == [("apple", 2), ("banana", 2)]


def test_case_insensitive(tmp_path):
    path = write(tmp_path, "Go go GO stop")
    assert top_words(path, 1) == [("go", 3)]


def test_punctuation_split(tmp_path):
    path = write(tmp_path, "a.b,a b")
    assert top_words(path, 2) == [("a", 2), ("b", 2)]


def test_empty_file(tmp_path):
    assert top_words(write(tmp_path, ""), 5) == []


def test_n_exceeds_distinct(tmp_path):
    path = write(tmp_path, "one two two")
    assert top_words(path, 99) == [("two", 2), ("one", 1)]


def test_n_zero(tmp_path):
    assert top_words(write(tmp_path, "a b c"), 0) == []
