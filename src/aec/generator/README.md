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

Before generating logins, read "Shifts after midnight" and "Trips abroad" at the top of `habits.py`.
