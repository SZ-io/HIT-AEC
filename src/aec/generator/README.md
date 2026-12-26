Creates simulated users and their logins, both normal and attacks, for training and for the live demo.

## Users

```python
from generator.users import create_users

users = create_users(seed=42)  # the same seed always gives the same 15 users
```

- `habits.py` – the habits of every user, with an explanation of each one. **To adjust a user, edit only this file.**
- `users.py` – creates the users. The seed picks their known IP addresses and slightly moves their usual hour, mistype chance and new IP chance. Everything else is the same for every seed.
- `cities.py` – the shared list of cities, with country, coordinates and time zone.
- `networks.py` – internet providers and their IP ranges.

The rules for shifts after midnight and trips abroad are explained at the top of `habits.py`.

## Logins

```python
from generator.generate import create_logins

pairs = create_logins(seed=42, weeks=24)  # the same seed always gives the same logins and IDs
login, label = pairs[0]                   # a LoginEvent and its LoginLabel
```

The history starts on Sunday 2026-01-04 and is in time order. Everyday logins get the scenario `normal`, user 06's trips get `regular_trip`, and each harmless surprise has its own scenario name.

- `generate.py` – `create_logins`, the one function that other code calls.
- `normal_logins.py` – the everyday logins and trips of one user.
- `surprises.py` – turns some of the normal logins into harmless surprises.
- `travel.py` – distance between cities, and whether the user can get there in time.

### Hours

Each login is at a random time around the user's usual hour (a normal distribution). Most are within 1 spread, and **none is more than 3 spreads away**. So a user with 09:00 ± 1 hour usually logs in between 08:00 and 10:00, and on rare days at 06:30 or 11:30. About 1 login in 20 is more than 2 spreads away. This way, an unusual hour alone doesn't mean an attack.

### New IP addresses

Each login in Israel has the user's own chance (`new_ip_percent`) of coming from an address they never used before. The place decides what kind of address it is:

- **Home:** a provider change or a cafe. **A provider change happens at most once in 30 days for each user**, and the new address replaces the home IP from then on. When a change is allowed, 20% of the new home IPs are one. Any other new IP at home is a cafe.
- **Work:** a cafe in the work city.
- **Phone network:** a new address from the same provider, which replaces one of the user's 4 known ones.

A cafe IP is used once and comes from a random home provider. The limit on provider changes only decides the kind of new IP, so the total rate still matches the user's habit.

### Travel

A user can only log in from a city they had time to reach since their last login:

- **Inside Israel:** straight-line distance at 60 km/h.
- **Flights:** straight-line distance at 800 km/h, **plus 3 hours for airports**. For example, Tel Aviv to London takes about 4.5 + 3 = 7.5 hours.

If a day's logins are impossible, their hours are drawn again, up to 100 times. If that fails, the day gets one login fewer. This is rare, and happens mostly on the day after a flight from New York.

## Harmless surprises

Real users are sometimes unusual. These logins look a little suspicious, but their label is "not an attack":

| Scenario | What happens | Percent of all logins |
|---|---|---|
| `business_trip` | A user who doesn't usually travel goes abroad for 2-5 days. All logins on those days come from one city, with one hotel IP, a local provider and local time. | 2 |
| `new_device` | A user replaces a phone or computer with a type they never had, and keeps using it. Only the first 5 logins get this scenario. After that it's normal. | 1 |
| `late_work` | The last login of a day moves to 3-6 hours after the user's usual hour. | 1.5 |
| `forgotten_password` | 3-6 failed attempts before a login from an IP and a device the user already used. | 1.5 |

**To change the amounts, edit `SURPRISE_PERCENT` in `surprises.py`.** Trips and new devices come in groups, so the result is close to these numbers, not exact.

- **Spread over time:** the period is split into 5 equal parts, and each part gets a fifth of every kind. So the first 60%, the next 20% and the last 20% all have some of each. A very short history, such as 2 weeks, can miss some.
- **Spread over users:** the users take turns in random order.
- **No logins are added or removed.** A surprise changes a `normal` login and keeps its ID. All other logins stay the same, except that a new device also replaces the old one in the user's later logins.
- **Travel stays possible:** a trip or a late login is used only if `can_travel` allows it. Otherwise another one is picked.

### Why 4 users have no late work

Users 06, 07, 09 and 14 have a spread of 3 hours, and a normal login can be up to 3 spreads from the usual hour. So 3-6 hours late is only 1-2 spreads for them, which happens often in their normal logins. Calling it `late_work` would give the same behaviour two different names. That's why only the other 11 users, with a spread of 2 hours or less, get this surprise.

## Adding attacks

`attacks.py` (issue #8) can be added without changing `normal_logins.py`. It has a function like this:

```python
from generator.normal_logins import create_pair


def add_attacks(users, pairs, rng):
    login, label = create_pair(
        rng, scenario=..., attack_type=..., user_id=..., timestamp=..., city=...,
        device=..., browser=..., isp=..., ip=..., failed_attempts=...,
    )
    return pairs + [(login, label)]
```

Then add the function to the list in `generate.py`: `EXTRA_STEPS = [add_surprises, add_attacks]`.

- `users` are the 15 users, and `pairs` are all the pairs so far. The function returns the new full list. It can also remove or replace pairs, as `surprises.py` does.
- Use only the given `rng` for random choices, so that the same seed gives the same logins.
- `create_pair` creates the ID, the country and the label. With an `attack_type`, the label says it is an attack.
- Create timestamps with `local_time(day, hour, city)`, which sets the correct time zone.
- `create_logins` sorts the pairs at the end. It doesn't check travel again.
