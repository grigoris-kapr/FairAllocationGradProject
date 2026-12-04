import pytest

from main import parse_instance_selection


def test_parse_instance_selection_supports_all_and_ranges():
    available = [1, 2, 3, 4, 5]

    assert parse_instance_selection("all", available) == available
    assert parse_instance_selection("1, 3-5", available) == [1, 3, 4, 5]


def test_parse_instance_selection_rejects_unavailable_range_members():
    with pytest.raises(ValueError, match="unavailable"):
        parse_instance_selection("1-3", [1, 3])


def test_parse_instance_selection_rejects_unknown_instance():
    with pytest.raises(ValueError, match="not found"):
        parse_instance_selection("4", [1, 2, 3])
