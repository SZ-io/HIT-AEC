Measures every model in the same way. It gets one suspicion score per login (higher = more suspicious), and doesn't know which model made it.

```python
from evaluation.evaluate import evaluate

evaluate("my_model", scores)  # scores = {login_id: score}, one for every validation login
```

With a saved JSON file like `{"login_id": score}`, from `src/aec`:

```bash
python -m evaluation.evaluate --name my_model --scores scores.json
python -m evaluation.simple_scores    # the simple scores below
```

- `metrics.py` – the calculations: checks the scores, chooses the threshold and counts.
- `evaluate.py` – loads the labels, prints the tables and saves the result.
- `simple_scores.py` – the simple scores to compare with.
- `results` – one small JSON file for each result. Evaluating the same name again overwrites its file.

## How we measure

- **Main result:** the attacks caught when at most 1% of harmless logins are flagged. Harmless means normal logins and surprises together.
- **The threshold is chosen on validation.** 1% of its 1021 harmless logins is 10 logins, so the threshold is the 11th highest harmless score. Only scores above it are flagged.
- **Equal scores never pass the limit.** If flagging a group of equal scores would be too many, none of them are flagged.
- **ROC AUC is an extra number.** It looks at all thresholds together: 0.5 is guessing and 1 is perfect.
- **It stops with an error** if a score is missing or infinite, or if the scores and labels don't have the same login IDs.

**Test is only for the final evaluation (#31)**, with `--final-test`, or `final_test=True` in Python. It reuses the threshold saved from validation under the same name, so the real false alarm rate can be above or below 1%.

## The numbers to beat

On validation, for the default dataset (seed 42, 24 weeks). All four were fixed before we saw the results.

| Score | Attacks caught (75) | False alarms (1021) | ROC AUC |
|---|---|---|---|
| Random | 0.0% (0) | 1.0% (10) | 0.49 |
| New IP | 0.0% (0) | 0.0% (0) | 0.71 |
| At least two rules | 40.0% (30) | 0.4% (4) | 0.70 |
| Failed attempts and IP | 22.7% (17) | 0.9% (9) | 0.83 |

**Why the new IP rule gets 0:** without our limit it catches 52.0% of attacks, but with 10.7% false alarms. A rule only says yes or no, so it can't be made stricter. At 1% it can't flag anything.

Attacks caught by type, 15 of each:

| Score | impossible_travel | password_guessing | mimic | known_network | slow_attack |
|---|---|---|---|---|---|
| Random | 0 | 0 | 0 | 0 | 0 |
| New IP | 0 | 0 | 0 | 0 | 0 |
| At least two rules | 15 | 13 | 2 | 0 | 0 |
| Failed attempts and IP | 0 | 11 | 0 | 0 | 6 |

- **New IP** and **at least two rules** are rules 1 and 6 of [DATA_CHECK.md](../generator/DATA_CHECK.md). The score is 1 for an alarm and 0 for none.
- **Failed attempts and IP** is `min(failed_now, 4) / 4 + (10 - ip_uses) / 10`. Both halves count equally.
- **The main number to beat is 40%.** But almost all of it is the two easy attack types. The simple scores catch 2 of 15 `mimic`, 6 of 15 `slow_attack` and no `known_network` at best, so that is where a model can really help.
- **A higher ROC AUC doesn't mean more attacks caught at 1%.** Failed attempts and IP has the best ROC AUC, but catches fewer attacks than the two rules.
