The detection models. Each one learns only from harmless logins, and gives every login a score. A higher score is more suspicious.

```python
from models.isolation_forest import IsolationForestModel

model = IsolationForestModel.load()  # the saved model from GitHub. Nothing is trained.
scores = model.score(rows)           # rows = a list of LoginFeatures, also for one login
flagged = scores[0] > model.threshold
```

- `base.py` – the shared structure, the check of the features, the rarity and the scaling.
- `isolation_forest.py`, `autoencoder.py`, `variational_autoencoder.py`, `local_outlier_factor.py` and `gaussian_mixture.py` – the five feature-based models.
- `compression.py` – raw-login compression model (zlib, CPU-only, 0.0627 ms/login on validation).
- `calibration.py` – unified 0-1 empirical-CDF score normalization fitted on harmless validation logins only.
- `training.py` and `charts.py` – what the notebooks need: the data, the comparison of settings, tables and charts.
- `saved` – the final models, `calibration.json`, and `decision_thresholds.json`.

## The structure

Every model has the same four actions:

| Action | What it does |
|---|---|
| `train(rows)` | Learns from the features of harmless logins, in time order |
| `score(rows)` | Returns one score for each login |
| `save(folder, threshold)` | Saves everything needed to get the same scores later |
| `load(folder)` | Loads a saved model. Without a folder, the one from GitHub. |

**To add a model that uses the features**, inherit from `FeatureModel` and write its `fit`, `raw_scores`, `save_model` and `load_model`. A model that needs the logins themselves, like the compression model, should have the same four actions but not inherit from `FeatureModel`.

- **Wrong features stop with a clear error:** missing, unknown or in another order, or a value that is not a normal number.
- **Scores are rounded to 6 decimals**, so one live login gets the same score as in a big batch.
- **The Autoencoder runs only on CPU**, on every computer.

## What the models do with the features

- **Rarity:** every share feature becomes its negative log, so a very rare value stands out. A share of 1 becomes 0, 0.1 becomes 2.3, and a value the user never had becomes 5.3, because the smallest share is 0.005. This happens in `base.py`, so every model that inherits from `FeatureModel` gets it. The code in `features` stays the same.
- **Isolation Forest doesn't use `failed_24h` and `failed_7d`.** The reason is in "Attacks stay in the history" below. The Autoencoder uses all 12 features.
- **The Autoencoder is 5 networks**, and its score is their average. With seed 42 they have the seeds 42, 142, 242, 342 and 442. From outside it is one model, with the same four actions.

## The saved models

Each folder in `saved` has the model file (5 files for the Autoencoder, one for each network) and `info.json`, with the settings, threshold, feature names in order, scaling and library versions. They take about 1 MB together.

- **They are committed to GitHub on purpose**, so the service and everyone in the project use exactly the same models without training.
- **Running the notebook again replaces them**, on your computer only. To undo it, run this from `src/aec`: `git restore models/saved evaluation/results notebooks/train_models.ipynb`
- **Commit new ones only when we decide to change the models.** Then commit all of these together: `models/saved`, the two results in `evaluation/results` and the notebook.
- **Trial models are never saved.** Only the two final models, with seed 42, are here.
- **The library versions must match.** Each model checks only what it needs: scikit-learn and numpy for Isolation Forest, keras and torch for the Autoencoder. After updating one of them, train again.
- **Load only model files from our own repo.** Loading a `joblib` file can run code that is hidden in it.
- `example_scores.json` has the expected scores of a few made-up logins. A test on GitHub checks them, so we know that the models work the same on Mac, Linux and Windows.

## Results on validation

The number to beat is 40% of attacks caught, from the "at least two rules" score. **The models are now about as good as the rules, but not clearly better.**

| Model | Average of 5 seeds, before | Average of 5 seeds, now | Range now | Saved model (seed 42) |
|---|---|---|---|---|
| Isolation Forest | 35.2% | 42.7% | 38.7-46.7% | 38.7% (29 of 75) |
| Autoencoder | 21.1% | 39.7% | 33.3-48.0% | 41.3% (31 of 75) |
| Local Outlier Factor | — | 21.3% (deterministic) | — | 21.3% (16 of 75) |
| Gaussian Mixture | — | 38.4% | (5 seeds, 0 above 40%) | 40.0% (30 of 75) |
| Variational AE | — | — | — | 36.0% (27 of 75) |
| Compression (zlib, raw logins) | — | 8.0% (deterministic) | — | 8.0% (6 of 75, 0.0627 ms/login) |

- Run `python -m evaluation.compare_models` to see the full 6-model × 5-attack-type matrix and uniquely caught attacks on validation (`Autoencoder`: 1 `mimic`, `Gaussian Mixture`: 2 `known_network` + 1 `password_guessing`, `Variational AE`: 2 `slow_attack`; union = 42/75).

- **LOF and GMM (issue #18)** use all 12 features with the shared rarity step and pre-chosen minimal settings (`neighbors=20` with `novelty=True`; `components=5`, `covariance_type="full"`, `reg_covar=1e-4`, `n_init=3`). Neither beats the 40% simple rules on average, and both miss `mimic` completely, **but they complement the earlier models well on `known_network`** (LOF: 6 of 15, GMM: 8 of 15, vs. 0 for the rules) and trigger **0 false alarms on `business_trip`**.
- Note that `GaussianMixtureModel` can return **negative raw scores** (when density > 1), which Issue #22 (unified 0–1 scale) will handle.

- **The differences from the rules are small.** 40% is 30 of 75 attacks, so the saved models are one attack below and one above.
- **On 5 extra datasets** (other generator seeds) it is similar: 40.9% for Isolation Forest and 35.4% for the Autoencoder, against 38.9% for the rules. We chose the changes on these datasets, so the 40.9% may be slightly optimistic.
- **The models and the rules catch different attacks.** The rules are better at `password_guessing`. The models catch some `known_network`, which the rules miss completely.
- **Business trips are the new weak point of Isolation Forest:** 6 of its 10 false alarms, out of only 18 such logins.

The [notebook](../notebooks/train_models.ipynb) has what was wrong, what we changed, and the results for each attack type.

## Attacks stay in the history

**An attack also makes the real user look suspicious afterwards.** A live system doesn't know which logins were attacks, so they stay in the user's history. The attacker's failed attempts are then counted in `failed_24h` and `failed_7d` of the user's own next logins, for up to 7 days.

We measured this on the 5 extra datasets, with the first version of Isolation Forest:

- **96% of the harmless logins with the highest scores** came within 7 days after an attack on the same user. Among all harmless logins it is 62%.
- **They push the threshold up**, so real attacks are missed:

| Isolation Forest, first version | Attacks caught at 1% false alarms |
|---|---|
| As it was | 30.8% |
| If earlier attacks never entered the history | 36.1% |
| If harmless logins up to 7 days after an attack were not counted | 44.8% |

The last two lines are only to understand the problem. A live system can't do this, because it doesn't have the labels.

**What we did:** we compared three options on the 5 extra datasets, with rarity and the 5 networks already in place. We decided before the comparison to change only for a gain of at least 3 percentage points.

| Model | Keep them | Limit each to 3 | Don't give them | Choice |
|---|---|---|---|---|
| Isolation Forest | 35.6% | 38.4% | 40.9% | Don't give them |
| Autoencoder | 35.4% | 33.5% | 37.2% | Keep them |

- **The price:** Isolation Forest can't see failed attempts that are spread over several days, as in `slow_attack`. It still sees the ones just before the login, in `failed_now`.
- **Our data makes the effect look bigger than in real life.** Validation has 75 attacks on 15 users in about 5 weeks, so most logins come soon after an attack. With rarer attacks it should be much smaller.
