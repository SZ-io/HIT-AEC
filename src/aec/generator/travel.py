"""Checks whether a user can get from one city to another in time."""

from math import asin, cos, radians, sin, sqrt

from generator.cities import CITIES

EARTH_RADIUS_KM = 6371
ROAD_SPEED_KMH = 60
FLIGHT_SPEED_KMH = 800
AIRPORT_HOURS = 3  # getting to the airport, security, passport control and getting out


def distance_km(city_a, city_b):
    """Straight-line distance between two cities (the haversine formula)."""
    a, b = CITIES[city_a], CITIES[city_b]
    lat_a, lat_b = radians(a.latitude), radians(b.latitude)
    half_lat = (lat_b - lat_a) / 2
    half_lon = radians(b.longitude - a.longitude) / 2
    root = sqrt(sin(half_lat) ** 2 + cos(lat_a) * cos(lat_b) * sin(half_lon) ** 2)
    return 2 * EARTH_RADIUS_KM * asin(root)


def travel_hours(city_a, city_b):
    """The shortest possible trip: by road inside a country, by plane between countries."""
    distance = distance_km(city_a, city_b)
    if CITIES[city_a].country == CITIES[city_b].country:
        return distance / ROAD_SPEED_KMH
    return distance / FLIGHT_SPEED_KMH + AIRPORT_HOURS


def can_travel(city_a, time_a, city_b, time_b):
    """Can someone who was in city_a at time_a be in city_b at time_b?

    The times need a fixed UTC offset, as local_time in normal_logins.py creates them. Then
    subtracting them gives the real time that passed, also between time zones.
    """
    return (time_b - time_a).total_seconds() / 3600 >= travel_hours(city_a, city_b)
