from calc import add, multiply, subtract


def test_add_adds_two_numbers():
    assert add(2, 3) == 5


def test_subtract_subtracts_two_numbers():
    assert subtract(5, 3) == 2


def test_multiply_multiplies_two_numbers():
    assert multiply(2, 3) == 6


def test_multiply_by_zero_returns_zero():
    assert multiply(5, 0) == 0


def test_multiply_with_negative_numbers():
    assert multiply(-2, 3) == -6
    assert multiply(-2, -3) == 6
