from solution import dedupe


def test_preserves_first_order():
    assert dedupe([3, 1, 2, 1, 3]) == [3, 1, 2]


def test_empty():
    assert dedupe([]) == []


def test_no_duplicates():
    assert dedupe([1, 2, 3]) == [1, 2, 3]


def test_all_same():
    assert dedupe([7, 7, 7]) == [7]


def test_strings():
    assert dedupe(["b", "a", "b", "c", "a"]) == ["b", "a", "c"]


def test_order_differs_from_sorted():
    assert dedupe([5, 4, 4, 5, 1]) == [5, 4, 1]
