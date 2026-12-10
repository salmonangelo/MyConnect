import math
import re
from dataclasses import dataclass

# Free built-in Chennai pincode & area coordinate lookup (no external API required)
CHENNAI_PINCODE_COORDS: dict[str, tuple[float, float, str]] = {
    "600001": (13.0915, 80.2877, "Parrys / George Town"),
    "600004": (13.0338, 80.2687, "Mylapore"),
    "600006": (13.0604, 80.2496, "Thousand Lights"),
    "600008": (13.0732, 80.2609, "Egmore"),
    "600010": (13.0827, 80.2425, "Kilpauk"),
    "600014": (13.0537, 80.2636, "Royapettah"),
    "600016": (13.0017, 80.2016, "Alandur"),
    "600017": (13.0418, 80.2341, "T. Nagar"),
    "600018": (13.0389, 80.2490, "Teynampet"),
    "600020": (13.0012, 80.2565, "Adyar"),
    "600024": (13.0510, 80.2209, "Kodambakkam"),
    "600026": (13.0500, 80.2121, "Vadapalani"),
    "600028": (13.0213, 80.2544, "RA Puram"),
    "600032": (13.0068, 80.2206, "Guindy"),
    "600034": (13.0569, 80.2425, "Nungambakkam"),
    "600035": (13.0319, 80.2400, "Nandanam"),
    "600037": (13.0853, 80.1750, "Mogappair"),
    "600040": (13.0850, 80.2101, "Anna Nagar"),
    "600041": (12.9830, 80.2594, "Thiruvanmiyur"),
    "600042": (12.9815, 80.2180, "Velachery"),
    "600045": (12.9249, 80.1000, "Tambaram"),
    "600049": (13.0499, 80.1749, "Porur"),
    "600053": (13.1143, 80.1548, "Ambattur"),
    "600078": (13.0373, 80.1920, "KK Nagar"),
    "600083": (13.0374, 80.2123, "Ashok Nagar"),
    "600084": (13.0764, 80.2450, "Chetpet"),
    "600090": (13.0010, 80.2667, "Besant Nagar"),
    "600097": (12.9416, 80.2362, "Thoraipakkam"),
    "600100": (12.9175, 80.1924, "Medavakkam"),
    "600101": (13.0954, 80.1846, "Anna Nagar West"),
    "600116": (13.0358, 80.1588, "Porur West"),
    "600119": (12.9010, 80.2279, "Sholinganallur"),
}

CHENNAI_AREA_ALIASES: dict[str, str] = {
    "kilpauk": "600010",
    "chetpet": "600084",
    "egmore": "600008",
    "anna nagar": "600040",
    "annanagar": "600040",
    "mogappair": "600037",
    "adyar": "600020",
    "besant nagar": "600090",
    "thiruvanmiyur": "600041",
    "t nagar": "600017",
    "t. nagar": "600017",
    "tnagar": "600017",
    "nungambakkam": "600034",
    "velachery": "600042",
    "thoraipakkam": "600097",
    "thuraipakkam": "600097",
    "sholinganallur": "600119",
    "guindy": "600032",
    "alandur": "600016",
    "ashok nagar": "600083",
    "vadapalani": "600026",
    "kodambakkam": "600024",
    "porur": "600049",
    "tambaram": "600045",
    "ambattur": "600053",
    "mylapore": "600004",
    "nandanam": "600035",
    "parrys": "600001",
    "medavakkam": "600100",
    "omr": "600097",
}

_PIN_RE = re.compile(r"\b(\d{6})\b")


@dataclass(frozen=True)
class GeoMatch:
    latitude: float
    longitude: float
    pincode: str | None
    matched_area: str


def resolve_chennai_location(location_input: str) -> GeoMatch | None:
    """Resolve a Chennai pincode or area string to coordinates using built-in lookup."""
    raw = (location_input or "").strip()
    if not raw:
        return None

    pin_match = _PIN_RE.search(raw)
    if pin_match:
        pin = pin_match.group(1)
        if pin in CHENNAI_PINCODE_COORDS:
            lat, lng, area = CHENNAI_PINCODE_COORDS[pin]
            return GeoMatch(latitude=lat, longitude=lng, pincode=pin, matched_area=area)

    lowered = raw.lower()
    for alias, pin in sorted(CHENNAI_AREA_ALIASES.items(), key=lambda item: -len(item[0])):
        if alias in lowered:
            lat, lng, area = CHENNAI_PINCODE_COORDS[pin]
            return GeoMatch(latitude=lat, longitude=lng, pincode=pin, matched_area=area)

    return None


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Calculate great-circle distance in kilometers between two WGS84 points."""
    r = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return r * c
