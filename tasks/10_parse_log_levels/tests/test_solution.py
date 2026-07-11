from solution import count_levels

LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")


def write(tmp_path, text):
    p = tmp_path / "app.log"
    p.write_text(text, encoding="utf-8")
    return str(p)


def test_basic(tmp_path):
    text = "INFO: a\nERROR: b\nINFO: c\n"
    assert count_levels(write(tmp_path, text)) == {
        "DEBUG": 0, "INFO": 2, "WARNING": 0, "ERROR": 1}


def test_unknown_levels_ignored(tmp_path):
    text = "TRACE: x\nINFO: y\nrandom line\n"
    assert count_levels(write(tmp_path, text)) == {
        "DEBUG": 0, "INFO": 1, "WARNING": 0, "ERROR": 0}


def test_empty_file(tmp_path):
    assert count_levels(write(tmp_path, "")) == {
        "DEBUG": 0, "INFO": 0, "WARNING": 0, "ERROR": 0}


def test_leading_whitespace(tmp_path):
    assert count_levels(write(tmp_path, "   WARNING: w\n"))["WARNING"] == 1


def test_case_sensitive(tmp_path):
    assert count_levels(write(tmp_path, "info: nope\n"))["INFO"] == 0


def test_all_levels(tmp_path):
    text = "DEBUG: 1\nINFO: 2\nWARNING: 3\nERROR: 4\n"
    assert count_levels(write(tmp_path, text)) == {
        "DEBUG": 1, "INFO": 1, "WARNING": 1, "ERROR": 1}
