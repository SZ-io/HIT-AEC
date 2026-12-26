"""Internet providers and their IP ranges. The ranges are illustrative, as in the lab."""

from ipaddress import ip_network
from typing import NamedTuple


class Provider(NamedTuple):
    country: str
    ip_range: str


PROVIDERS = {
    # Israel (same ranges as the lab)
    "Bezeq": Provider("IL", "79.176.0.0/13"),
    "HOT": Provider("IL", "89.138.0.0/15"),
    "Partner": Provider("IL", "85.64.0.0/15"),
    "Cellcom": Provider("IL", "77.124.0.0/14"),
    "Pelephone": Provider("IL", "37.142.0.0/16"),
    "Golan Telecom": Provider("IL", "5.28.0.0/16"),
    # Abroad, one for each country in cities.py
    "BT": Provider("GB", "86.128.0.0/10"),
    "Deutsche Telekom": Provider("DE", "87.128.0.0/10"),
    "Verizon": Provider("US", "71.160.0.0/11"),
    "Cosmote": Provider("GR", "79.128.0.0/14"),
    "Cyta": Provider("CY", "31.153.0.0/16"),
}


def random_ip(provider, rng):
    """A random address inside the provider's range. rng is a random.Random."""
    network = ip_network(PROVIDERS[provider].ip_range)
    return str(network[rng.randint(1, network.num_addresses - 2)])
