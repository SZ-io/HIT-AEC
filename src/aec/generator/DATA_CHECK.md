# Is the data too easy?

If one simple rule catches almost every attack, a good model result on this data proves nothing. This page checks that. **The data is not too easy, and we know of no accidental clue in it.** The first version did have one: see "The clue we missed at first" below.

To run it again, from `src/aec`:

```bash
python -m generator.dataset      # only if the dataset is not on your computer yet
python -m generator.data_check   # prints all the tables below, and writes nothing
```

The last line says if the data is too easy, and why. These results are for the default dataset: seed 42, 24 weeks.

## The rules

All rules and limits were fixed before we saw any result, and were not changed after. They also stayed the same when we fixed the dataset. While planning that fix we saw a preview of the new results, but we did not tune anything because of them.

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
| 1. New IP | 52.0 | 100.0 | 73.3 | 80.0 | 0.0 | 6.7 |
| 2. New device | 28.0 | 33.3 | 26.7 | 0.0 | 73.3 | 6.7 |
| 3. New provider | 18.7 | 60.0 | 26.7 | 6.7 | 0.0 | 0.0 |
| 4. Failed attempts | 20.0 | 0.0 | 100.0 | 0.0 | 0.0 | 0.0 |
| 5. Impossible travel | 20.0 | 100.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 6. At least two | 36.0 | 100.0 | 73.3 | 6.7 | 0.0 | 0.0 |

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
| 1. New IP | 50.5 | 100.0 | 60.0 | 77.5 | 0.0 | 15.0 |
| 2. New device | 17.0 | 7.5 | 15.0 | 0.0 | 60.0 | 2.5 |
| 3. New provider | 8.5 | 30.0 | 5.0 | 7.5 | 0.0 | 0.0 |
| 4. Failed attempts | 20.0 | 0.0 | 100.0 | 0.0 | 0.0 | 0.0 |
| 5. Impossible travel | 20.0 | 100.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 6. At least two | 35.0 | 100.0 | 65.0 | 7.5 | 0.0 | 2.5 |

### Test: false alarms (%)

| Rule | All harmless (1008) | normal (943) | business_trip (25) | new_device (10) | late_work (15) | forgotten_password (15) |
| --- | --- | --- | --- | --- | --- | --- |
| 1. New IP | 9.7 | 9.9 | 12.0 | 20.0 | 0.0 | 0.0 |
| 2. New device | 0.2 | 0.0 | 0.0 | 20.0 | 0.0 | 0.0 |
| 3. New provider | 0.4 | 0.1 | 12.0 | 0.0 | 0.0 | 0.0 |
| 4. Failed attempts | 1.4 | 0.0 | 0.0 | 0.0 | 0.0 | 93.3 |
| 5. Impossible travel | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 6. At least two | 0.5 | 0.1 | 12.0 | 10.0 | 0.0 | 0.0 |

## What the rules show

- **No rule comes close to the limit.** In test, the best one is a new IP. It catches 50.5% of the attacks (52.0% in validation), with false alarms on 9.7% of the harmless logins. Rule 6 has almost no false alarms (0.5%), but catches only 35.0%.
- **"Unknown network = attack" clearly fails on some types.** In test, it catches 0% of `known_network` and 15% of `slow_attack`.
- **Two types are easy, each for one rule.** Rule 4 catches every `password_guessing`, and rule 5 catches every `impossible_travel`, with 1.4% and 0% false alarms in test. This follows from how we defined them: they always have 4 or more failed attempts, or an impossible trip. Together they are 40% of the attacks. So a model that catches only these two types is no better than two simple rules.
- **The other three types are the real test:** `mimic`, `known_network` and `slow_attack`. For each of them, the best rule catches 77.5%, 60% and 15% in test. **Always report the results for each type, not only the total.** A new IP catches more of the `mimic` attacks than before the fix (62.5% then), but it also raises false alarms on about 10% of the harmless logins.
- **Rule 5 never raises a false alarm because of how we built the data.** The generator makes all the user's own trips possible. Real data would have some false alarms here, for example from a VPN.
- **Some groups are small.** Each kind of surprise has only 10-25 logins in each part, so one login changes its percentage by 4-10 points.

## Search for accidental clues

An accidental clue is a detail that gives an attack away, but that a real attacker wouldn't leave, such as a special pattern in the login ID. We trained two small decision trees on validation and tested them on test. The ROC AUC is 0.5 for guessing and 1 for a perfect result.

- **All raw fields:** user, city, country, device, browser, provider, the 4 parts of the IP address, failed attempts, weekday, hour, and the meaningless fields below.
- **Only the meaningless fields:** minute, second, position in the file (a share from 0 to 1) and the 32 characters of the login ID. We decided in advance that **a ROC AUC above 0.60 means there is a clue**.

"AUC lost" is how much worse the tree gets on test when the values of that field are shuffled. Around 0 means that the field doesn't help.

### Decision tree: all raw fields

ROC AUC on test: 0.700

| Field | Share of the tree (%) | AUC lost on test without it |
| --- | --- | --- |
| failed_attempts | 48.7 | 0.217 |
| browser=Firefox | 15.3 | -0.000 |
| isp=Cellcom | 13.4 | -0.004 |
| id_04 | 6.3 | 0.006 |
| id_15 | 6.2 | -0.001 |
| position | 3.2 | 0.000 |
| id_08 | 2.2 | -0.004 |
| ip_1 | 1.6 | -0.018 |
| hour | 1.6 | 0.003 |
| country=IL | 1.5 | 0.000 |

### Decision tree: only the meaningless fields

ROC AUC on test: 0.484

| Field | Share of the tree (%) | AUC lost on test without it |
| --- | --- | --- |
| id_11 | 34.8 | -0.003 |
| id_22 | 17.9 | 0.003 |
| id_23 | 10.7 | -0.004 |
| id_06 | 9.9 | -0.002 |
| id_13 | 8.1 | -0.002 |
| id_08 | 7.2 | 0.007 |
| id_07 | 5.5 | -0.015 |
| id_03 | 4.8 | 0.006 |
| second | 1.0 | -0.006 |

## What the trees show

- **The meaningless fields don't help.** The ROC AUC is 0.484, about the same as guessing.
- **With all raw fields, only the failed attempts help on test.** A real attacker leaves them too, so this is a fair clue. The tree also used the browser, the provider and a few others, but they lose about 0 on test. They matched validation by chance.
- **This doesn't prove that there is no clue at all.** A small tree can miss a complicated pattern, or one that depends on the user's earlier logins. That is exactly how we missed the clue below.

## The clue we missed at first

**What it was:** in the first version, an attack could copy an IP address or a device from any earlier login of the user. That included home and phone addresses that were already replaced, old devices, and cafe addresses that were used once. A normal login never goes back to those. So "the user came back to something they gave up" meant an attack, every time. A real attacker wouldn't leave such a clue.

**How we found it:** in a review of the whole generator, not with the checks on this page. The decision trees look at one login at a time, so they can't see what the user gave up.

**How we fixed it:** an attack may copy the user's IP address, or their device and browser, only if it is still in use. That means the user had it before the attack, and either uses it again later or still has it at the end of the history. The live stream follows the same rule. The attack types, the amounts and all the other rules are the same.

**Attacks that used something given up:**

| Attack type | Before: seed 42 (of 63) | Before: average of 8 seeds (%) | After: all 8 seeds (%) |
| --- | --- | --- | --- |
| impossible_travel | 4 | 12.5 | 0 |
| password_guessing | 14 | 21.2 | 0 |
| mimic | 16 | 28.2 | 0 |
| known_network | 18 | 31.7 | 0 |
| slow_attack | 8 | 17.7 | 0 |
| All attacks | 60 (19.0%) | 22.3 | 0 |

The 8 seeds are 42 and 1-7. In the live stream it was 29.5% before and 0% after. `data_check` now counts this too, and **more than 1% of all attacks is an accidental clue**:

| Attack type | Attacks | Given-up IP | Given-up device | Any of them | Any of them (%) |
| --- | --- | --- | --- | --- | --- |
| impossible_travel | 63 | 0 | 0 | 0 | 0.0 |
| password_guessing | 63 | 0 | 0 | 0 | 0.0 |
| mimic | 63 | 0 | 0 | 0 | 0.0 |
| known_network | 63 | 0 | 0 | 0 | 0.0 |
| slow_attack | 63 | 0 | 0 | 0 | 0.0 |
| All attacks | 315 | 0 | 0 | 0 | 0.0 |

**Why 22% here and 26% in the review?** Most likely because of the final state. If we count only later logins, the first version gives 25% for seed 42 and 27% on average, close to the review's number. But that also counts an address the user still has, and just didn't use again before the history ended. We don't count those, so our number is lower. We don't have the review's exact calculation, so we can't be certain.
