from collections import Counter
from dataclasses import fields
from datetime import datetime
from ipaddress import ip_address, ip_network
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from generator.cities import CITIES
from generator.habits import KNOWN_IP_COUNTS
from generator.networks import PROVIDERS
from generator.users import User, create_users
from login_event import LoginEvent

USERS = create_users()
PLACES = {"home", "work", "phone_network"}
WEEKDAYS = {"Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"}
PHONES = {"iPhone", "Android"}
COMPUTERS = {"MacBook", "Windows"}

each_user = pytest.mark.parametrize("user", USERS, ids=lambda user: user.user_id)


def test_number_of_users():
    assert len(USERS) == 15
    assert len({user.user_id for user in USERS}) == 15


def test_same_seed_gives_same_users():
    assert create_users(seed=7) == create_users(seed=7)


def test_different_seed_gives_different_users():
    for first, second in zip(create_users(seed=1), create_users(seed=2)):
        assert first.known_ips != second.known_ips
        assert first.usual_hour != second.usual_hour


@each_user
def test_every_habit_is_filled_in(user):
    for field in fields(User):
        if field.name != "trips":  # None for users who don't travel
            assert getattr(user, field.name), f"{user.user_id} has no {field.name}"


@each_user
def test_every_place_has_devices_provider_and_ips(user):
    for habit in (user.places, user.devices, user.providers, user.known_ips):
        assert set(habit) == PLACES
    for place in PLACES:
        assert len(user.devices[place]) >= 1
        assert len(user.known_ips[place]) == KNOWN_IP_COUNTS[place]


@each_user
def test_shares_add_up_to_100(user):
    for shares in (user.places, *user.devices.values()):
        assert sum(shares.values()) == 100
        assert all(share > 0 for share in shares.values())


@each_user
def test_numbers_and_days_are_valid(user):
    assert user.logins_per_day > 0
    assert 0 <= user.usual_hour <= 24
    assert user.hour_spread > 0
    assert 0 < user.mistype_percent < 100
    assert 0 < user.new_ip_percent < 100
    assert set(user.usual_days) <= WEEKDAYS
    assert len(set(user.usual_days)) == len(user.usual_days)


@each_user
def test_phones_and_computers_are_used_in_the_right_places(user):
    phone_logins = Counter()
    for place, shares in user.devices.items():
        for (device, _), share in shares.items():
            if device in PHONES:
                phone_logins[place] += user.places[place] * share
    # Phones: more logins on the phone network than at home and at work together.
    if phone_logins:
        assert phone_logins["phone_network"] > phone_logins["home"] + phone_logins["work"]
    # Laptops and desktops: rare on the phone network.
    computer_share = sum(
        share for (device, _), share in user.devices["phone_network"].items() if device in COMPUTERS
    )
    assert computer_share <= 10


@each_user
def test_values_fit_the_login_format(user):
    for place, provider in user.providers.items():
        city = user.home_city if place == "home" else user.work_city
        for device, browser in user.devices[place]:
            for ip in user.known_ips[place]:
                LoginEvent(
                    login_id=uuid4(),
                    user_id=user.user_id,
                    timestamp=datetime(2026, 5, 12, 9, 30, tzinfo=ZoneInfo(CITIES[city].timezone)),
                    city=city,
                    country=CITIES[city].country,
                    device=device,
                    browser=browser,
                    isp=provider,
                    ip_address=ip_address(ip),
                    failed_attempts=0,
                )


@each_user
def test_known_ips_match_their_provider(user):
    for place, provider in user.providers.items():
        for ip in user.known_ips[place]:
            assert ip_address(ip) in ip_network(PROVIDERS[provider].ip_range)


def test_known_ips_are_not_shared():
    ips = [ip for user in USERS for place_ips in user.known_ips.values() for ip in place_ips]
    assert len(set(ips)) == len(ips)


def test_no_city_device_or_provider_identifies_one_user():
    for get_values in (
        lambda user: {user.home_city, user.work_city},
        lambda user: {device for shares in user.devices.values() for device, _ in shares},
        lambda user: set(user.providers.values()),
    ):
        counts = Counter(value for user in USERS for value in get_values(user))
        assert min(counts.values()) >= 2, counts


def test_trips():
    travellers = [user for user in USERS if user.trips]
    assert [user.user_id for user in travellers] == ["user_06"]
    trips = travellers[0].trips
    assert all(CITIES[city].country != "IL" for city in trips["cities"])
    assert trips["trips_per_month"] > 0
    assert 1 < trips["min_days"] <= trips["max_days"]


def test_cities_and_providers_are_valid():
    provider_countries = {provider.country for provider in PROVIDERS.values()}
    for city in CITIES.values():
        assert -90 <= city.latitude <= 90
        assert -180 <= city.longitude <= 180
        ZoneInfo(city.timezone)  # raises an error if the time zone doesn't exist
        assert city.country in provider_countries
