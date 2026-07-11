from solution import flatten


def test_basic():
    assert flatten([1, [2, [3, 4]], 5]) == [1, 2, 3, 4, 5]


def test_empty():
    assert flatten([]) == []


def test_strings_intact():
    assert flatten(["ab", ["cd", "ef"]]) == ["ab", "cd", "ef"]


def test_already_flat():
    assert flatten([1, 2, 3]) == [1, 2, 3]


def test_deep():
    assert flatten([[[[1]]], 2]) == [1, 2]


def test_tuples_not_flattened():
    assert flatten([(1, 2), [3]]) == [(1, 2), 3]


def test_empty_sublists():
    assert flatten([[], [1, []], 2]) == [1, 2]
