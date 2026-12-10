import pytest

from app.core.geo import haversine_km, resolve_chennai_location


def test_chennai_pincode_and_area_resolution():
    pin_match = resolve_chennai_location("600010")
    assert pin_match is not None
    assert pin_match.pincode == "600010"
    assert "Kilpauk" in pin_match.matched_area

    area_match = resolve_chennai_location("Anna Nagar West, Chennai")
    assert area_match is not None
    assert area_match.pincode in ("600040", "600101")

    assert resolve_chennai_location("Unknown Atlantis Village") is None


def test_haversine_distance_sanity():
    # Kilpauk (13.0827, 80.2425) to Anna Nagar (13.0850, 80.2101) ~ 3.5 km
    dist = haversine_km(13.0827, 80.2425, 13.0850, 80.2101)
    assert 2.0 < dist < 5.0
