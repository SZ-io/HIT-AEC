"""The one shared list of cities: country, coordinates and time zone.

Later issues use it for travel speed and for correct local times.
"""

from typing import NamedTuple


class City(NamedTuple):
    country: str  # ISO 3166 code, as in the login format
    latitude: float
    longitude: float
    timezone: str  # name for Python's zoneinfo


IL_TIME = "Asia/Jerusalem"

CITIES = {
    # Israel (same coordinates as the lab)
    "Tel Aviv": City("IL", 32.0853, 34.7818, IL_TIME),
    "Ramat Gan": City("IL", 32.0684, 34.8248, IL_TIME),
    "Herzliya": City("IL", 32.1624, 34.8447, IL_TIME),
    "Holon": City("IL", 32.0158, 34.7874, IL_TIME),
    "Petah Tikva": City("IL", 32.0840, 34.8878, IL_TIME),
    "Rishon LeZion": City("IL", 31.9730, 34.7925, IL_TIME),
    "Kfar Saba": City("IL", 32.1750, 34.9070, IL_TIME),
    "Netanya": City("IL", 32.3215, 34.8532, IL_TIME),
    "Ashdod": City("IL", 31.8044, 34.6553, IL_TIME),
    "Jerusalem": City("IL", 31.7683, 35.2137, IL_TIME),
    "Haifa": City("IL", 32.7940, 34.9896, IL_TIME),
    "Be'er Sheva": City("IL", 31.2518, 34.7913, IL_TIME),
    # Abroad
    "London": City("GB", 51.5074, -0.1278, "Europe/London"),
    "Berlin": City("DE", 52.5200, 13.4050, "Europe/Berlin"),
    "New York": City("US", 40.7128, -74.0060, "America/New_York"),
    "Athens": City("GR", 37.9838, 23.7275, "Europe/Athens"),
    "Larnaca": City("CY", 34.9003, 33.6232, "Asia/Nicosia"),
}
