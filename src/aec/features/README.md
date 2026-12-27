Shared code that turns raw logins into behavioural features, used by both the notebook and the detection service.

```python
from features.login_features import FEATURE_NAMES, FeatureCalculator, calculate_features

calculator = FeatureCalculator()
train = calculate_features(train_logins, calculator)            # a whole dataset, in time order
validation = calculate_features(validation_logins, calculator)  # continues the same history
features = calculator.process(login)                            # one live login. The same numbers.
```

- `login_features.py` – the features. A whole dataset is processed one login at a time, with the same function as a live login.
- `feature_report.py` – prints how the features look on validation: `python -m features.feature_report`, from `src/aec`.

## The rules

- **Only earlier logins of the same user.** The features are calculated first, and only then is the login added to the history.
- **No labels.** The code gets only a `LoginEvent`. Earlier attacks stay in the history, because a live system doesn't know about them.
- **The history is in memory.** To continue it after a restart, process the earlier logins again.
- **Each user's logins must be in time order.** Otherwise there is an error.
- **No scaling.** The values are raw numbers, and the models scale them if they need to.

## The features

They always come in this order. The user name and the login ID are not features.

| Feature | Meaning | Range | Neutral value |
|---|---|---|---|
| `ip_uses` | Earlier logins from this IP address | 0-10 | 10 |
| `ip_age_days` | Days since the user first used this IP address | 0-30 | 30 |
| `device_share` | Recent logins with this device and browser together | 0-1 | 1 |
| `provider_share` | Recent logins with this provider | 0-1 | 1 |
| `city_share` | Recent logins from this city | 0-1 | 1 |
| `combination_share` | Recent logins with this device, browser, provider and city all together | 0-1 | 1 |
| `hour_share` | Recent logins within 2 hours of this one's local time of day. 23:00 and 00:00 are 1 hour apart. | 0-1 | 0.5 |
| `weekday_share` | Recent logins on this weekday, in local time | 0-1 | 1/7 |
| `failed_now` | Failed attempts just before this login | 0 or more | - |
| `failed_24h` | Failed attempts of the earlier logins in the last 24 hours, without this one | 0 or more | - |
| `failed_7d` | The same for the last 7 days | 0 or more | - |
| `travel_speed_kmh` | Straight-line speed needed since the previous login. 0 if there is none, or if a city is not in `cities.py`. | 0-1000 | - |

**Recent logins** are the user's last 100 (`RECENT_LOGINS`). People replace devices and networks, so a new one becomes normal after a while and the old one is forgotten. For a user with 2 logins a day, 100 logins are about 7 weeks. After half of that, a new phone that replaced the old one already has half of the old one's share.

## New users

With no history everything is new, but that isn't suspicious. So a new user gets neutral values, which look like an ordinary login. They slowly turn into the real ones:

```
trust = the smallest of: earlier logins / 20, days since the first login / 30, and 1
feature = trust * real value + (1 - trust) * neutral value
```

- **Both limits are needed.** A busy user has 20 logins after 4 days, before we saw every weekday.
- **Why 0.5 for `hour_share`:** 1 would mean that every login is at the same time of day, and few users are like that. In train, the median for users with full trust is 0.53.
- **Why 1/7 for `weekday_share`:** it means that all days are equally common.
- **The price:** in a user's first month, a new IP address or device stands out less. Failed attempts and travel speed always count in full.
