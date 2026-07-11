import pytest
from solution import sum_column


def write(tmp_path, text):
    p = tmp_path / "data.csv"
    p.write_bytes(text.encode("utf-8"))
    return str(p)


def test_basic(tmp_path):
    assert sum_column(write(tmp_path, "a,b\n1,2\n3,4\n"), "b") == 6.0


def test_crlf(tmp_path):
    assert sum_column(write(tmp_path, "a,b\r\n1,2\r\n3,4\r\n"), "a") == 4.0


def test_empty_cell_is_zero(tmp_path):
    assert sum_column(write(tmp_path, "a,b\n1,\n2,5\n"), "b") == 5.0


def test_floats(tmp_path):
    assert sum_column(write(tmp_path, "x\n1.5\n2.5\n"), "x") == 4.0


def test_no_data_rows(tmp_path):
    assert sum_column(write(tmp_path, "a,b\n"), "a") == 0.0


def test_missing_column(tmp_path):
    with pytest.raises(KeyError):
        sum_column(write(tmp_path, "a,b\n1,2\n"), "z")
