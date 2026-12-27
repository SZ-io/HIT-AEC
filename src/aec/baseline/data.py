"""Lab 2 data: generated logins, the harder-data step and the 60/20/20 split.

Copied from Labs/lab2 Anomaly Detection/work/AnomalyDetectionComparison.ipynb.
This is our "before" result, so the logic, seeds and settings stay as they were in the lab.
"""
import ipaddress
import platform
from datetime import date, datetime, time

import numpy as np
import pandas as pd
from faker import Faker
from sklearn.model_selection import train_test_split

SEED = 42
n_normal = 1000
n_attack = 40
numeric_cols = ["hour", "is_weekend", "distance_km", "failed_attempts"]
categorical_cols = ["country", "city", "device", "browser", "isp"]

fake = Faker()
if platform.system() == "Windows":
    # On Windows, Faker picks random dates in a different way, so the same seed gives other dates and IPs.
    # This is its method on Mac and Linux, so everyone gets the data of the lab.
    fake.provider("faker.providers.date_time")._rand_seconds = lambda start, end: fake.random.uniform(start, end)

# ---- Shared value lists: User and attacker draw from the SAME lists ----
cities = {   # (latitude, longitude)
    "Tel Aviv": (32.0853, 34.7818), "Ramat Gan": (32.0684, 34.8248), "Herzliya": (32.1624, 34.8447),
    "Holon": (32.0158, 34.7874), "Petah Tikva": (32.0840, 34.8878), "Rishon LeZion": (31.9730, 34.7925),
    "Kfar Saba": (32.1750, 34.9070), "Netanya": (32.3215, 34.8532), "Ashdod": (31.8044, 34.6553),
    "Jerusalem": (31.7683, 35.2137), "Haifa": (32.7940, 34.9896), "Be'er Sheva": (31.2518, 34.7913),
}
devices = ["MacBook", "iPhone", "Windows", "Android"]
browsers = ["Safari", "Chrome", "Firefox", "Edge"]
isp_networks = {   # illustrative Israeli-like address ranges, one per ISP
    "Bezeq": "79.176.0.0/13", "HOT": "89.138.0.0/15", "Partner": "85.64.0.0/15",
    "Cellcom": "77.124.0.0/14", "Pelephone": "37.142.0.0/16", "Golan Telecom": "5.28.0.0/16",
}
isps = list(isp_networks)

HOME = cities["Tel Aviv"]
usual_isp = {"Ramat Gan": "Partner", "Tel Aviv": "Bezeq", "Herzliya": "HOT"}   # User's routine
MOBILE_ISP = "Cellcom"                                                          # User's phone plan

user_profile = {
    "hour_mean": 12.5, "hour_std": 2.0,
    "p_weekend": 0.05,
    "city": {"Ramat Gan": 0.50, "Tel Aviv": 0.33, "Herzliya": 0.07, "Holon": 0.015, "Petah Tikva": 0.015,
             "Jerusalem": 0.015, "Rishon LeZion": 0.01, "Kfar Saba": 0.01, "Netanya": 0.01, "Haifa": 0.01,
             "Ashdod": 0.005, "Be'er Sheva": 0.005},
    "failed_mean": 0.3,
    "device": {"MacBook": 0.78, "iPhone": 0.17, "Windows": 0.03, "Android": 0.02},
    "browser_apple": {"Safari": 0.62, "Chrome": 0.33, "Firefox": 0.03, "Edge": 0.02},
    "browser_other": {"Chrome": 0.80, "Firefox": 0.10, "Edge": 0.10},
    "p_usual_isp": 0.85,
    "isp": {"Bezeq": 0.25, "HOT": 0.25, "Partner": 0.20, "Cellcom": 0.20, "Pelephone": 0.05, "Golan Telecom": 0.05},
    "p_known_ip": 0.90,
}

attacker_profile = {
    "hour_mean": 15.0, "hour_std": 4.0,
    "p_weekend": 0.25,
    "city": {"Tel Aviv": 0.20, "Ramat Gan": 0.12, "Herzliya": 0.05, "Holon": 0.09, "Petah Tikva": 0.10,
             "Jerusalem": 0.10, "Rishon LeZion": 0.08, "Kfar Saba": 0.05, "Netanya": 0.08, "Haifa": 0.05,
             "Ashdod": 0.05, "Be'er Sheva": 0.03},
    "failed_mean": 1.3,
    "device": {"MacBook": 0.40, "iPhone": 0.15, "Windows": 0.30, "Android": 0.15},
    "browser_apple": {"Safari": 0.35, "Chrome": 0.45, "Firefox": 0.12, "Edge": 0.08},
    "browser_other": {"Chrome": 0.60, "Firefox": 0.20, "Edge": 0.20},
    "p_usual_isp": 0.15,
    "isp": {"Bezeq": 0.15, "HOT": 0.15, "Partner": 0.10, "Cellcom": 0.15, "Pelephone": 0.20, "Golan Telecom": 0.25},
    "p_known_ip": 0.0,
}


def pick(weights, size, rng):
    """Random choice with probabilities. weights = {value: probability}"""
    p = np.array(list(weights.values()), dtype=float)
    return rng.choice(list(weights), size=size, p=p / p.sum())

def distance_from_home(city_names, rng):
    """Haversine distance from User's home + geo-IP noise (gamma distribution)."""
    lat1, lon1 = np.radians(HOME)
    lat2 = np.radians([cities[c][0] for c in city_names])
    lon2 = np.radians([cities[c][1] for c in city_names])
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    km = 2 * 6371 * np.arcsin(np.sqrt(a))
    return np.round(km + rng.gamma(shape=2.0, scale=1.5, size=len(city_names))).astype(int)

def random_ip(isp):
    """Faker picks a random address inside the ISP's range."""
    net = ipaddress.ip_network(isp_networks[isp])
    return str(net[fake.random_int(1, net.num_addresses - 2)])


def make_ips(isp_values, p_known, known_ips, rng):
    out = []
    for isp in isp_values:
        if isp in known_ips and rng.random() < p_known:
            out.append(str(rng.choice(known_ips[isp])))   # an IP User used before
        elif isp in isp_networks:
            out.append(random_ip(isp))                    # new IP from an Israeli ISP
        else:
            out.append(fake.ipv4_public())                # abroad
    return out

def make_timestamps(hours, is_weekend):
    """Faker date (May-Oct 2026) with the right weekday type, plus the given hour."""
    out = []
    for h, weekend in zip(hours, is_weekend):
        while True:
            d = fake.date_between(start_date=date(2026, 5, 1), end_date=date(2026, 10, 31))
            if (d.weekday() in (4, 5)) == bool(weekend):      # Friday / Saturday = Israeli weekend
                break
        out.append(datetime.combine(d, time(int(h), fake.random_int(0, 59))))
    return out


def generate_logins(n, profile, known_ips, rng):
    """Same code for User and attacker - only the probabilities in `profile` differ."""
    hour = np.clip(np.round(rng.normal(profile["hour_mean"], profile["hour_std"], n)), 0, 23).astype(int)
    is_weekend = (rng.random(n) < profile["p_weekend"]).astype(int)
    city = pick(profile["city"], n, rng)
    device = pick(profile["device"], n, rng)
    apple = np.isin(device, ["MacBook", "iPhone"])
    browser = np.where(apple, pick(profile["browser_apple"], n, rng), pick(profile["browser_other"], n, rng))
    usual = np.array([MOBILE_ISP if d in ("iPhone", "Android") else usual_isp.get(c, "")
                      for c, d in zip(city, device)])
    random_isp = pick(profile["isp"], n, rng)
    isp = np.where((usual != "") & (rng.random(n) < profile["p_usual_isp"]), usual, random_isp)
    return pd.DataFrame({
        "timestamp": make_timestamps(hour, is_weekend),
        "hour": hour,
        "is_weekend": is_weekend,
        "distance_km": distance_from_home(city, rng),
        "failed_attempts": rng.poisson(profile["failed_mean"], n),
        "country": "IL",
        "city": city,
        "device": device,
        "browser": browser,
        "isp": isp,
        "ip_address": make_ips(isp, profile["p_known_ip"], known_ips, rng),
    })


def refresh(frame, idx, p_known, known_ips, rng):
    """Generate timestamp and IP again, so they match the changed hour / weekend / ISP."""
    frame.loc[idx, "timestamp"] = make_timestamps(frame.loc[idx, "hour"], frame.loc[idx, "is_weekend"])
    frame.loc[idx, "ip_address"] = make_ips(frame.loc[idx, "isp"], p_known, known_ips, rng)


def generate_base_logins(seed=50):
    """The lab's first dataset. Seeds are set here, so every call gives the same data."""
    rng = np.random.default_rng(seed)
    Faker.seed(seed)
    known_ips = {isp: [random_ip(isp) for _ in range(3)] for isp in isps}   # User's routers / phone
    user = generate_logins(n_normal, user_profile, known_ips, rng)
    user["is_attack"] = 0
    attacker = generate_logins(n_attack, attacker_profile, known_ips, rng)
    attacker["is_attack"] = 1
    return user, attacker, known_ips


def make_harder(user, attacker, known_ips, seed=42):
    """Add legitimate exceptions and mimic attacks, then join and shuffle the rows."""
    rng = np.random.default_rng(seed)

    user_hard = user.copy()
    attacker_hard = attacker.copy()
    user_hard["scenario"] = "normal"
    attacker_hard["scenario"] = "attack"

    # Legitimate exceptions: each normal row gets at most one
    exceptions = {"late_work": 0.02, "trip_in_israel": 0.02, "forgot_password": 0.02, "business_trip": 0.01}
    free_idx = user_hard.index.to_numpy()
    for name, share in exceptions.items():
        n = int(round(share * len(user_hard)))
        idx = rng.choice(free_idx, size=n, replace=False)
        free_idx = np.setdiff1d(free_idx, idx)
        user_hard.loc[idx, "scenario"] = name
        if name == "late_work":
            user_hard.loc[idx, "hour"] = rng.integers(19, 23, size=n)
        elif name == "trip_in_israel":
            trip_city = pick({"Jerusalem": 0.4, "Haifa": 0.4, "Be'er Sheva": 0.2}, n, rng=rng)
            user_hard.loc[idx, "city"] = trip_city
            user_hard.loc[idx, "distance_km"] = distance_from_home(trip_city, rng=rng)
            user_hard.loc[idx, "isp"] = MOBILE_ISP
        elif name == "forgot_password":
            user_hard.loc[idx, "failed_attempts"] = rng.integers(3, 6, size=n)
        elif name == "business_trip":
            user_hard.loc[idx, "country"] = rng.choice(["GR", "CY"], size=n)
            user_hard.loc[idx, "city"] = "abroad"
            user_hard.loc[idx, "distance_km"] = rng.integers(500, 2001, size=n)
            user_hard.loc[idx, "device"] = "MacBook"
            user_hard.loc[idx, "browser"] = "Safari"
            user_hard.loc[idx, "isp"] = "Foreign ISP"
            user_hard.loc[idx, "hour"] = rng.integers(9, 18, size=n)
        refresh(user_hard, idx, p_known=user_profile["p_known_ip"], known_ips=known_ips, rng=rng)

    # Mimic attacks: about 25% of attack rows copy User's habits
    n_mimic = int(round(0.25 * len(attacker_hard)))
    mimic_idx = rng.choice(attacker_hard.index, size=n_mimic, replace=False)
    mimic_city = pick({"Tel Aviv": 0.5, "Ramat Gan": 0.5}, n_mimic, rng=rng)
    attacker_hard.loc[mimic_idx, "hour"] = np.clip(np.round(rng.normal(12.5, 2.0, n_mimic)), 8, 18).astype(int)
    attacker_hard.loc[mimic_idx, "is_weekend"] = 0
    attacker_hard.loc[mimic_idx, "city"] = mimic_city
    attacker_hard.loc[mimic_idx, "distance_km"] = distance_from_home(mimic_city, rng=rng)
    attacker_hard.loc[mimic_idx, "failed_attempts"] = rng.integers(0, 2, size=n_mimic)
    attacker_hard.loc[mimic_idx, "device"] = "MacBook"
    attacker_hard.loc[mimic_idx, "browser"] = pick({"Safari": 0.6, "Chrome": 0.4}, n_mimic, rng=rng)
    attacker_hard.loc[mimic_idx, "scenario"] = "mimic_attack"
    refresh(attacker_hard, mimic_idx, p_known=attacker_profile["p_known_ip"], known_ips=known_ips, rng=rng)

    df = pd.concat([user_hard, attacker_hard], ignore_index=True)
    df = df.sample(frac=1, random_state=seed).reset_index(drop=True)
    scenario = df.pop("scenario")   # kept outside df, only for explanations

    # consistency checks
    assert (df["timestamp"].dt.hour == df["hour"]).all()
    assert ((df["timestamp"].dt.weekday.isin([4, 5])).astype(int) == df["is_weekend"]).all()

    return df, scenario


def load_data(base_seed=50, harder_seed=42):
    """Return the final 1,040 logins and the scenario name of each one. The defaults are the lab's seeds."""
    # Faker keeps its own random state, so the harder step must run right after the first one.
    return make_harder(*generate_base_logins(base_seed), seed=harder_seed)


def split_data(df, seed=SEED):
    """60% train, 20% validation, 20% test, with the same share of attacks in each."""
    train_df, temp_df = train_test_split(df, test_size=0.40, stratify=df["is_attack"], random_state=seed)
    val_df, test_df = train_test_split(temp_df, test_size=0.50, stratify=temp_df["is_attack"], random_state=seed)
    return train_df, val_df, test_df
