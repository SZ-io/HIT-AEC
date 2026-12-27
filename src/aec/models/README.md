The detection models. Each one learns only from harmless logins, and gives every login a score. A higher score is more suspicious.

```python
from models.isolation_forest import IsolationForestModel

model = IsolationForestModel.load()  # the saved model from GitHub. Nothing is trained.
scores = model.score(rows)           # rows = a list of LoginFeatures, also for one login
flagged = scores[0] > model.threshold
```

- `base.py` – the shared structure, the check of the features and the scaling.
- `isolation_forest.py` and `autoencoder.py` – the two models.
- `training.py` and `charts.py` – what the notebook needs: the data, the comparison of settings, tables and charts.
- `saved` – the final models.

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

## The saved models

Each folder in `saved` has the model file and `info.json`, with the settings, threshold, feature names in order, scaling and library versions. They take about 1 MB together.

- **They are committed to GitHub on purpose**, so the service and everyone in the project use exactly the same models without training.
- **Running the notebook again replaces them**, on your computer only. To undo it, run this from `src/aec`: `git restore models/saved evaluation/results notebooks/train_models.ipynb`
- **Commit new ones only when we decide to change the models.** Then commit all of these together: `models/saved`, the two results in `evaluation/results` and the notebook.
- **Trial models are never saved.** Only the two final models, with seed 42, are here.
- **The library versions must match.** Each model checks only what it needs: scikit-learn and numpy for Isolation Forest, keras and torch for the Autoencoder. After updating one of them, train again.
- **Load only model files from our own repo.** Loading a `joblib` file can run code that is hidden in it.
- `example_scores.json` has the expected scores of a few made-up logins. A test on GitHub checks them, so we know that the models work the same on Mac and Linux.

## Results on validation

The number to beat is 40% of attacks caught, from the "at least two rules" score. **Neither model beats it yet.**

| Model | Average of 5 seeds | Range | Saved model (seed 42) |
|---|---|---|---|
| Isolation Forest | 35.2% | 33.3-37.3% | 36.0% (27 of 75) |
| Autoencoder | 21.1% | 10.7-32.0% | 25.3% (19 of 75) |

The [notebook](../notebooks/train_models.ipynb) has the settings we compared, the results for each attack type, and why the models miss attacks.
