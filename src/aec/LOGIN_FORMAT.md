# Login event format

Every part of the project uses the same login format, defined once in [`login_event.py`](login_event.py).

- Every event is a **successful login**. `failed_attempts` counts the wrong passwords entered just before it.
- The event holds raw data only. Calculated values, such as distance or travel speed, are features and don't belong here.

## Login event (`LoginEvent`)

All fields are required, and no other fields are allowed.

| Field | Type and allowed values | Meaning | Example |
|---|---|---|---|
| `login_id` | text, a UUID | Identifies this login | `"7b0c4c1e-5d0f-4b57-9a53-2f6c1f0e8a11"` |
| `user_id` | text, not empty | The user who logged in | `"user_01"` |
| `timestamp` | date and time with a time zone (ISO 8601) | When the login happened | `"2026-05-12T09:30:00+03:00"` |
| `city` | text, not empty | City of the login | `"Tel Aviv"` |
| `country` | 2 capital letters (ISO 3166 code) | Country of the login | `"IL"` |
| `device` | text, not empty | Device used | `"MacBook"` |
| `browser` | text, not empty | Browser used | `"Safari"` |
| `isp` | text, not empty | Internet provider | `"Bezeq"` |
| `ip_address` | IPv4 or IPv6 address | Network address of the login | `"79.176.10.25"` |
| `failed_attempts` | whole number, 0 or more | Wrong passwords entered just before this login | `0` |

**Time zone:** `timestamp` uses the local time zone of the login's city, so 09:30 means 09:30 for whoever logged in. The code checks that a time zone is present, but it can't check that it matches the city. The generator must set it correctly.

**Open text:** city, device, browser and provider have no fixed list. A new device should be scored as unusual, not rejected as invalid. Spaces at the start and end are removed.

### Example

```json
{
  "login_id": "7b0c4c1e-5d0f-4b57-9a53-2f6c1f0e8a11",
  "user_id": "user_01",
  "timestamp": "2026-05-12T09:30:00+03:00",
  "city": "Tel Aviv",
  "country": "IL",
  "device": "MacBook",
  "browser": "Safari",
  "isp": "Bezeq",
  "ip_address": "79.176.10.25",
  "failed_attempts": 0
}
```

## Label (`LoginLabel`)

The true answer is a separate record, linked by `login_id`. It is used only for training and evaluation. A live login that contains any of these label fields is rejected.

| Field | Type and allowed values | Meaning | Example |
|---|---|---|---|
| `login_id` | text, a UUID | The login this label belongs to | `"7b0c4c1e-5d0f-4b57-9a53-2f6c1f0e8a11"` |
| `is_attack` | `true` or `false` | Whether the login is an attack | `false` |
| `attack_type` | text for an attack, `null` for a normal login | The kind of attack | `null` |
| `scenario` | text, not empty | The story behind the login | `"business_trip"` |

## Use it in code

```python
from login_event import LoginEvent

login = LoginEvent.model_validate_json(text)  # read a login from JSON text
text = login.model_dump_json()                # write it back to JSON text
```

An invalid login raises a `ValidationError` that names the field and the problem. Types are strict: `"3"` is not accepted as the number `3`.
