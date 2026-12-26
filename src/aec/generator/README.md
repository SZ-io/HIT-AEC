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

The history starts on Sunday 2026-01-04 and is in time order. Everyday logins get the scenario `normal`, user 06's trips get `regular_trip`, and each harmless surprise and each type of attack has its own scenario name.

- `generate.py` – `create_logins`, the one function that other code calls.
- `normal_logins.py` – the everyday logins and trips of one user.
- `surprises.py` – turns some of the normal logins into harmless surprises.
- `attacks.py` – adds the attacks, as the last step.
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

## Attacks

The attacker has the user's real password, so **every attack is an extra successful login**. The user's own logins stay unchanged. The label has `is_attack = true`, and both `attack_type` and `scenario` hold the type:

| Type | MITRE ATT&CK | What happens |
|---|---|---|
| `password_guessing` | T1110 | 4-12 failed attempts, then a login. |
| `mimic` | T1078 | Copies the user's usual city, hours, device and browser, with 0-1 failed attempts. Only the IP address, the provider or the mix of address and device is off. |
| `known_network` | T1078 | Comes from an IP address the user has used before and still has, but with a new device or browser, an odd hour, or both. |
| `impossible_travel` | T1078 | A login from a city the user couldn't have reached since their previous login. |
| `slow_attack` | T1110 | 3-6 logins by the same attacker on different days, within 10 days. Each has 1-3 failed attempts and only 1-2 unusual details. |

### Amounts

**To change the amounts, edit `ATTACK_COUNTS` in `attacks.py`.** Each type has 8 logins in the first 60% of the period, 15 in the next 20% and 40 in the last 20%. Together that is 315. These are fixed numbers for a 24-week history, not percentages, and a short history may not have room for all of them.

**Attacks are much more common here than in real life:** about 6% of all logins, and about 16% in the last 20%. In a real company, almost all logins are harmless. We need this many at the end to measure each type properly. So the share of alarms that are real attacks will look better here than it would in real life.

### Rules that keep the data from being too easy

- **No new values.** Cities, providers and device and browser pairs are picked only from the normal logins, and new IP addresses come from the same ranges. The exception is 7-12 failed attempts: normal logins stop at 6.
- **Known addresses.** At least a quarter of the attacks come from an IP address in the user's own earlier logins. In practice it is about 40%.
- **Nothing the user gave up.** An attack uses an IP address or a device that the user had before only if they still have it: they use it again later, or have it at the end of the history. So no attack comes from a replaced address, a replaced device (with any browser) or a cafe the user visited once. An attacker's own new address can still repeat in a `slow_attack` series.
- **Easy and hard.** About half of each type is easy, with more or larger differences, such as 7-12 failed attempts instead of 4-6. The label doesn't say which.
- **Always something unusual.** Every attack differs from the user's own earlier logins in at least one of these details: IP address, device and browser, provider, city, hour (no earlier login within half an hour of it), or failed attempts (more than ever before). If the address and the device are both known, a pair that was never used together also counts. Attacks start only after a user's first 20 logins, because before that almost everything is new.
- **Nothing gives an attack away.** IDs are created in the same way as for all logins, and no attack has the same time as another login.

One unusual detail is often not enough to recognise an attack, because harmless logins have them too. For example, a hard `password_guessing` can look just like a `forgotten_password`. No model can catch them all.

### Travel

- **`impossible_travel` is clearly impossible:** it needs more than 120 km/h in a straight line inside Israel, or more than the speed of a direct flight (800 km/h) with no airport time. Hard ones use 60-95% of that shortest time, and easy ones 10-40%. The city is at least 30 km away.
- **All other attacks are possible** from the login before and to the login after, by the same `can_travel` rule as the user's own logins.
- **After every attack, the user's next login is possible too**, also after `impossible_travel`. In real life the user could log in from home a minute later, and then their own login would look impossible. We avoid that here, so that harmless logins don't look like attacks because of our own attacks.

## Dataset

```bash
python -m generator.dataset --seed 42 --weeks 24   # from src/aec. These are also the defaults.
```

This saves the logins in `src/aec/data/seed_42_weeks_24/`, split by time and not randomly, so the models are always tested on logins that come after their training data:

| Part | Share of the period |
|---|---|
| `train` | first 60% |
| `validation` | next 20% |
| `test` | last 20% |

The boundaries are in `periods.py`, and `attacks.py` uses the same ones. The shares are of the time, not of the number of logins.

- `train_logins.jsonl` – the logins, one JSON record per line, in the format of `LOGIN_FORMAT.md`. It never contains a label, attack type or scenario.
- `train_labels.jsonl` – the labels of the same logins, linked by `login_id`. `validation` and `test` have the same two files.
- `info.json` – the seed, the weeks, the library versions, and for each part its first and last login time and the number of logins of each type. `normal` includes the regular trips of user 06.

**The dataset is not committed to GitHub.** Anyone can create it again with the command, and the same seed and weeks give identical files. A different Python or pydantic version changes at least `info.json`. Use at least 6 weeks: a shorter history has fewer attacks, and below 4 weeks some types can be missing completely.

```python
from generator.dataset import dataset_folder, load_part

pairs = load_part("train", with_labels=True)     # (LoginEvent, LoginLabel) pairs, like create_logins
logins = load_part("test", with_labels=False)    # only the logins. The label file is never opened.
other = load_part("test", with_labels=False, folder=dataset_folder(seed=7, weeks=12))
```

If the dataset is not on your computer yet, you get a message with the command to run.

Every login is checked against `LoginEvent` when it is loaded, and keeps its time zone, such as `+03:00`.

### Before you train or test a model

- **Train still contains a few attacks**, 8 of each type. The models will learn only from its normal logins, so remove the attacks first, using the labels.
- **Features need the earlier parts.** A feature such as "is this a new device for the user?" depends on the user's earlier logins. To calculate features for `validation`, also load `train`. For `test`, also load `train` and `validation`. Otherwise every user looks new at the start of each part.
- **Attacks are more common in test than in real life**, about 16% of the logins. This is on purpose, so that there are enough of each type to measure it.

### Is the data too easy?

No. `DATA_CHECK.md` shows how many attacks simple rules catch, and the command to check it again.

## Live stream

```bash
python -m generator.stream --seconds 1.5 --count 100   # from src/aec
```

This prints new logins that continue the dataset, one JSON record per line, in the format of `LOGIN_FORMAT.md`. **The stream never contains labels.** Nothing is sent over the network.

| Option | Default | Meaning |
|---|---|---|
| `--seed` | 42 | The same seed gives the same stream. Use the seed of the dataset. |
| `--weeks` | 24 | The length of the dataset that the stream continues. |
| `--live-weeks` | 4 | The length of the stream. |
| `--seconds` | 1.5 | The wait between two logins. Use 0 for tests. |
| `--count` | all | How many logins to send. |
| `--attacks` | off | Include attacks, and save the labels. |

Other code uses the same stream with one function:

```python
from generator.stream import stream_logins

logins = stream_logins(seed=42, seconds_between=0)
login = next(logins)  # one LoginEvent. A for loop works too.
```

- **It continues the dataset.** The history is created again in memory from the seed, and every user continues from their last state: IP addresses, replaced devices and last login. The dataset files are not read or changed.
- **It starts after the dataset's last login.** The dataset's last shifts can end after midnight, so the few logins of the first day that would come before that, or that the user couldn't reach in time, are left out.
- **The times are simulated.** They continue from the end of the dataset, in June 2026, and are not today's date.
- **Harmless surprises are included**, at the same rates as in the dataset.
- **Attacks:** 5 logins of each type, 25 in total and about 3% of the stream. To change this, edit `LIVE_ATTACKS_PER_TYPE` in `stream.py`. The normal logins are the same with and without attacks. The rules of the attacks are the same as in the dataset.
- **Labels:** only with `--attacks`, the labels of all the logins chosen for the stream, also the normal ones, are saved in `src/aec/data/live_seed_42_weeks_24_labels.jsonl`. Each run with attacks replaces the file. It is not committed to GitHub.
