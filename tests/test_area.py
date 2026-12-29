"""Tests for area.py."""

import pytest

from area import Area, load_area, save_area


def test_save_and_load(tmp_path):
    path = tmp_path / "area.json"
    assert load_area(path) == Area()
    save_area(path, "  Red   Deer ", "AB")
    assert load_area(path).name == "Red Deer, AB"


def test_extras_are_dropped_when_the_town_changes(tmp_path):
    path = tmp_path / "area.json"
    path.write_text('{"city": "Toronto", "province": "ON", "facebook_id": "123"}')
    assert save_area(path, "toronto", "ON").facebook_id == "123"
    assert save_area(path, "Ottawa", "ON") == Area("Ottawa", "ON")


@pytest.mark.parametrize("text", ["", "not json", "[]", '{"latitude": "north"}'])
def test_damaged_file_means_not_set(tmp_path, text):
    path = tmp_path / "area.json"
    path.write_text(text)
    assert load_area(path) == Area()
