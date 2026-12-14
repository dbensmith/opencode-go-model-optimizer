import math

from opencode_go_model_optimizer import numbers as n


def test_numeric_helpers():
    assert n.coerce_nested_float(None) is None and n.finite_float(None) is None
    assert n.coerce_nested_float(True) is None and n.finite_float(True) is None
    assert n.coerce_nested_float("unlimited") is None and n.finite_float("unlimited") is None
    assert n.parse_inf_float("unlimited") == float("inf")
    assert n.parse_float("3.14") == n.finite_float("3.14") == n.coerce_nested_float("3.14") == 3.14
    assert n.coerce_nested_float("n/a") is None and n.finite_float("n/a") is None
    assert n.coerce_nested_float({"price": 5.0}) == 5.0
    assert n.coerce_nested_float({"price": "bad", "default": 1.25}) is None
    assert n.coerce_nested_float({"key": "bad", "another": 7.5}) is None
    assert n.finite_float(float("inf")) is None and n.finite_float(float("nan")) is None
    assert n.serialize_inf_float(float("inf")) == "unlimited" and n.serialize_inf_float(1.5) == 1.5
    assert n.serialize_inf_float(None) is None
    assert n.serialize_inf_float(float("inf")) == n.UNLIMITED
    assert n.json_count(float("inf")) == n.UNLIMITED
    assert n.json_count(3.0) == 3 and n.json_count(3.5) == 3.5


def test_parse_int():
    assert n.parse_int(5) == 5
    assert n.parse_int(5.9) == 5
    assert n.parse_int("5.5") == 5
    assert n.parse_int("42") == 42
    assert n.parse_int(None) is None
    assert n.parse_int(True) is None
    assert n.parse_int(False) is None
    assert n.parse_int("abc") is None
    assert n.parse_int(float("inf")) is None
    assert n.parse_int(float("nan")) is None
    assert n.parse_int(None, default=7) == 7
    assert n.parse_int("abc", default=7) == 7
    assert n.parse_int(True, default=7) == 7
    assert n.parse_int(float("inf"), default=7) == 7


def test_positive_int():
    assert n.positive_int(5) == 5
    assert n.positive_int("5.5") == 5
    assert n.positive_int(0) == 0
    assert n.positive_int(-3) == 0
    assert n.positive_int(None) == 0
    assert n.positive_int("abc") == 0
    assert n.positive_int("abc", default=7) == 7
    assert n.positive_int(0, default=7) == 7
    assert n.positive_int(True, default=7) == 7


def test_finite_float_or_zero():
    assert n.finite_float_or_zero("3.14") == 3.14
    assert n.finite_float_or_zero(0) == 0.0
    assert n.finite_float_or_zero(None) == 0.0
    assert n.finite_float_or_zero(True) == 0.0
    assert n.finite_float_or_zero(float("inf")) == 0.0
    assert n.finite_float_or_zero(float("nan")) == 0.0
    assert n.finite_float_or_zero("abc") == 0.0


def test_is_number_excludes_bool():
    assert n.is_number(1) is True
    assert n.is_number(1.5) is True
    assert n.is_number(0) is True
    assert n.is_number(True) is False
    assert n.is_number(False) is False
    assert n.is_number("1") is False
    assert n.is_number(None) is False


def test_parse_allowance_map():
    assert n.parse_allowance_map(None) == {}
    assert n.parse_allowance_map("go") == {}
    assert n.parse_allowance_map([("go", 15.0)]) == {}
    assert n.parse_allowance_map({}) == {}
    result = n.parse_allowance_map({"go": "unlimited", "go-plus": 60, "bad": None, "junk": "n/a"})
    assert result == {"go": float("inf"), "go-plus": 60.0}
    assert math.isinf(result["go"])
    assert n.parse_allowance_map({1: 2}) == {"1": 2.0}


def test_parse_display_number():
    assert n.parse_display_number("$1,200") == 1200.0
    assert n.parse_display_number("2,640") == 2640.0
    assert n.parse_display_number("$200") == 200.0
    assert n.parse_display_number("∞") == float("inf")
    assert math.isinf(n.parse_display_number("∞"))
    assert n.parse_display_number("unlimited") == float("inf")
    assert n.parse_display_number("garbage") is None
    assert n.parse_display_number("") is None
    assert n.parse_display_number(None) is None
