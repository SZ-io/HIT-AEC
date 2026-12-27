Notebooks for training and comparing the models.

- `train_models.ipynb` – trains Isolation Forest and the Autoencoder, compares them with the simple rules, and saves the final models. It is saved with its output, so you can read it without running it.

It needs the dataset (`python -m generator.dataset`). To run it from top to bottom, from `src/aec`:

```bash
python -m nbconvert --to notebook --execute --inplace notebooks/train_models.ipynb
```

It takes about 2 minutes on our Mac. **It replaces the saved models** on your computer. See [models/README.md](../models/README.md) before you commit them.
