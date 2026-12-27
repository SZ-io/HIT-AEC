"""Autoencoder: a small neural network squeezes each login and rebuilds it.

It learns only harmless logins, so it rebuilds an unusual login badly. The error is the score.
"""

import os

os.environ["KERAS_BACKEND"] = "torch"  # must be set before keras is imported

import keras
import numpy as np
from keras import layers

from features.login_features import FEATURE_NAMES
from models.base import FeatureModel

FILE = "model.keras"
LAST_PART = 0.15  # the last logins of the training part are only for early stopping
PATIENCE = 10  # stop after this many epochs without improvement
BATCH_SIZE = 32
PRECISION = "float64"  # so that one login and a batch get the same score. It works only on CPU.


class AutoencoderModel(FeatureModel):
    name = "autoencoder"
    libraries = ("keras", "torch")

    def __init__(self, hidden=32, middle=8, epochs=150, seed=42):
        super().__init__(seed=seed, hidden=hidden, middle=middle, epochs=epochs)

    def fit(self, values):
        train, last = split_last_part(values)
        self.fit_scaling(train)
        train, last = self.scaled(train), self.scaled(last)
        keras.utils.set_random_seed(self.settings["seed"])
        with keras.device("cpu"):
            self.network = build_network(self.settings["hidden"], self.settings["middle"])
            stopping = keras.callbacks.EarlyStopping("val_loss", patience=PATIENCE, restore_best_weights=True)
            self.history = self.network.fit(
                train, train, validation_data=(last, last), epochs=self.settings["epochs"],
                batch_size=BATCH_SIZE, callbacks=[stopping], verbose=0,
            ).history  # fmt: skip

    def raw_scores(self, scaled):
        """The average squared difference between each login and its rebuilt copy."""
        with keras.device("cpu"):
            rebuilt = keras.ops.convert_to_numpy(self.network(scaled, training=False))
        return np.mean((scaled - rebuilt) ** 2, axis=1)

    def save_model(self, folder):
        self.network.save(folder / FILE)

    def load_model(self, folder):
        with keras.device("cpu"):
            self.network = keras.saving.load_model(folder / FILE)


def split_last_part(values):
    """Split by time: the first 85% to learn from, and the last 15% to decide when to stop."""
    last = max(1, round(len(values) * LAST_PART))
    return values[:-last], values[-last:]


def build_network(hidden, middle):
    """Features -> hidden -> middle -> hidden -> rebuilt features."""
    network = keras.Sequential(
        [
            layers.Input((len(FEATURE_NAMES),), dtype=PRECISION),
            layers.Dense(hidden, activation="relu", dtype=PRECISION),
            layers.Dense(middle, activation="relu", dtype=PRECISION),
            layers.Dense(hidden, activation="relu", dtype=PRECISION),
            layers.Dense(len(FEATURE_NAMES), dtype=PRECISION),
        ]
    )
    network.compile(optimizer=keras.optimizers.Adam(learning_rate=1e-3), loss="mse")
    return network
