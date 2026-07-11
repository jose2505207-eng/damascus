import pytest
from solution import parse_config


def write(tmp_path, text):
    p = tmp_path / "cfg.ini"
    p.write_text(text, encoding="utf-8")
    return str(p)


def test_basic(tmp_path):
    assert parse_config(write(tmp_path, "a=1\nb=2\n")) == {"a": "1", "b": "2"}


def test_strips_whitespace(tmp_path):
    assert parse_config(write(tmp_path, "  name =  Ada  \n")) == {"name": "Ada"}


def test_value_with_equals(tmp_path):
    assert parse_config(write(tmp_path, "url=a=b=c\n")) == {"url": "a=b=c"}


def test_comments_and_blanks(tmp_path):
    text = "# header\n\n   # indented\nk=v\n"
    assert parse_config(write(tmp_path, text)) == {"k": "v"}


def test_last_wins(tmp_path):
    assert parse_config(write(tmp_path, "x=1\nx=2\n")) == {"x": "2"}


def test_missing_equals_raises(tmp_path):
    with pytest.raises(ValueError):
        parse_config(write(tmp_path, "novalue\n"))


def test_empty_file(tmp_path):
    assert parse_config(write(tmp_path, "")) == {}
