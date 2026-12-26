# Is the data too easy?

If one simple rule catches almost every attack, a good model result on this data proves nothing. This page checks that. **The data is not too easy, and we found no accidental clue.**

To run it again, from `src/aec`:

```bash
python -m generator.dataset      # only if the dataset is not on your computer yet
python -m generator.data_check   # prints all the tables below, and writes nothing
```

These results are for the default dataset: seed 42, 24 weeks.

## The rules

All rules and limits were fixed before we saw any result, and were not changed after.

1. **New IP:** the user never used this IP address before.
2. **New device:** the user never used this device and browser together before.
3. **New provider:** the user never used this internet provider before.
4. **Failed attempts:** 4 or more before the login.
5. **Impossible travel:** the user couldn't get here in time from their previous login, by `can_travel` in `travel.py`.
6. **At least two** of rules 1-5 at once.

**The data is too easy if** any rule catches more than 80% of all attacks, with false alarms on 5% or less of all harmless logins, in validation or in test.

Each login is compared with all earlier logins of the same user, starting from train. **Earlier attacks stay in that history**, because a live system doesn't know which logins were attacks. So the second login of a `slow_attack` series no longer has a new IP address.

## Results of the rules

The number of logins is in brackets. `normal` includes the regular trips of user 06.

### Validation: attacks caught (%)

| Rule | All attacks (75) | impossible_travel (15) | password_guessing (15) | mimic (15) | known_network (15) | slow_attack (15) |
| --- | --- | --- | --- | --- | --- | --- |
| 1. New IP | 44.0 | 100.0 | 53.3 | 53.3 | 0.0 | 13.3 |
| 2. New device | 22.7 | 26.7 | 26.7 | 0.0 | 60.0 | 0.0 |
| 3. New provider | 16.0 | 66.7 | 13.3 | 0.0 | 0.0 | 0.0 |
| 4. Failed attempts | 20.0 | 0.0 | 100.0 | 0.0 | 0.0 | 0.0 |
| 5. Impossible travel | 20.0 | 100.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 6. At least two | 33.3 | 100.0 | 66.7 | 0.0 | 0.0 | 0.0 |

### Validation: false alarms (%)

| Rule | All harmless (1021) | normal (962) | business_trip (18) | new_device (10) | late_work (16) | forgotten_password (15) |
| --- | --- | --- | --- | --- | --- | --- |
| 1. New IP | 10.7 | 10.9 | 16.7 | 10.0 | 0.0 | 0.0 |
| 2. New device | 0.3 | 0.0 | 0.0 | 30.0 | 0.0 | 0.0 |
| 3. New provider | 0.3 | 0.1 | 11.1 | 0.0 | 0.0 | 0.0 |
| 4. Failed attempts | 1.1 | 0.0 | 0.0 | 0.0 | 0.0 | 73.3 |
| 5. Impossible travel | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 6. At least two | 0.3 | 0.1 | 11.1 | 0.0 | 0.0 | 0.0 |

### Test: attacks caught (%)

| Rule | All attacks (200) | impossible_travel (40) | password_guessing (40) | mimic (40) | known_network (40) | slow_attack (40) |
| --- | --- | --- | --- | --- | --- | --- |
| 1. New IP | 51.5 | 100.0 | 80.0 | 62.5 | 0.0 | 15.0 |
| 2. New device | 17.5 | 7.5 | 17.5 | 0.0 | 57.5 | 5.0 |
| 3. New provider | 9.5 | 35.0 | 7.5 | 5.0 | 0.0 | 0.0 |
| 4. Failed attempts | 20.0 | 0.0 | 100.0 | 0.0 | 0.0 | 0.0 |
| 5. Impossible travel | 20.0 | 100.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 6. At least two | 39.5 | 100.0 | 87.5 | 5.0 | 0.0 | 5.0 |

### Test: false alarms (%)

| Rule | All harmless (1008) | normal (943) | business_trip (25) | new_device (10) | late_work (15) | forgotten_password (15) |
| --- | --- | --- | --- | --- | --- | --- |
| 1. New IP | 9.7 | 9.9 | 12.0 | 20.0 | 0.0 | 0.0 |
| 2. New device | 0.3 | 0.0 | 0.0 | 30.0 | 0.0 | 0.0 |
| 3. New provider | 0.3 | 0.1 | 8.0 | 0.0 | 0.0 | 0.0 |
| 4. Failed attempts | 1.4 | 0.0 | 0.0 | 0.0 | 0.0 | 93.3 |
| 5. Impossible travel | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 6. At least two | 0.4 | 0.1 | 8.0 | 10.0 | 0.0 | 0.0 |

## What the rules show

- **No rule comes close to the limit.** In test, the best one is a new IP. It catches 51.5% of the attacks, with false alarms on 9.7% of the harmless logins. Rule 6 has almost no false alarms (0.4%), but catches only 39.5%.
- **"Unknown network = attack" clearly fails on some types.** In test, it catches 0% of `known_network` and 15% of `slow_attack`.
- **Two types are easy, each for one rule.** Rule 4 catches every `password_guessing`, and rule 5 catches every `impossible_travel`, with 1.4% and 0% false alarms in test. This follows from how we defined them: they always have 4 or more failed attempts, or an impossible trip. Together they are 40% of the attacks. So a model that catches only these two types is no better than two simple rules.
- **The other three types are the real test:** `mimic`, `known_network` and `slow_attack`. For each of them, the best rule catches 62.5%, 57.5% and 15% in test. **Always report the results for each type, not only the total.**
- **Rule 5 never raises a false alarm because of how we built the data.** The generator makes all the user's own trips possible. Real data would have some false alarms here, for example from a VPN.
- **Some groups are small.** Each kind of surprise has only 10-25 logins in each part, so one login changes its percentage by 4-10 points.

## Search for accidental clues

An accidental clue is a detail that gives an attack away, but that a real attacker wouldn't leave, such as a special pattern in the login ID. We trained two small decision trees on validation and tested them on test. The ROC AUC is 0.5 for guessing and 1 for a perfect result.

- **All raw fields:** user, city, country, device, browser, provider, the 4 parts of the IP address, failed attempts, weekday, hour, and the meaningless fields below.
- **Only the meaningless fields:** minute, second, position in the file (a share from 0 to 1) and the 32 characters of the login ID. We decided in advance that **a ROC AUC above 0.60 means there is a clue**.

"AUC lost" is how much worse the tree gets on test when the values of that field are shuffled. Around 0 means that the field doesn't help.

### Decision tree: all raw fields

ROC AUC on test: 0.692

| Field | Share of the tree (%) | AUC lost on test without it |
| --- | --- | --- |
| failed_attempts | 56.6 | 0.195 |
| ip_3 | 22.1 | 0.000 |
| second | 11.3 | 0.000 |
| user_id=user_04 | 4.2 | -0.001 |
| device=Android | 2.3 | 0.001 |
| id_17 | 1.7 | -0.001 |
| id_30 | 1.6 | -0.008 |

### Decision tree: only the meaningless fields

ROC AUC on test: 0.467

| Field | Share of the tree (%) | AUC lost on test without it |
| --- | --- | --- |
| id_08 | 18.8 | 0.000 |
| id_17 | 18.7 | -0.001 |
| id_14 | 17.4 | 0.003 |
| id_19 | 15.5 | -0.011 |
| id_10 | 10.1 | -0.008 |
| id_28 | 7.2 | -0.019 |
| id_02 | 5.8 | 0.000 |
| position | 3.3 | -0.006 |
| id_07 | 2.4 | -0.006 |
| id_20 | 0.8 | 0.004 |

## What the trees show

- **The meaningless fields don't help.** The ROC AUC is 0.467, about the same as guessing.
- **With all raw fields, only the failed attempts help on test.** A real attacker leaves them too, so this is a fair clue. The tree also used `ip_3`, `second` and a few others, but they lose about 0 on test. They matched validation by chance.
- **This doesn't prove that there is no clue at all.** A small tree can miss a complicated pattern, or one that depends on the user's earlier logins.
