"""Autoencoder: a small neural network squeezes each login and rebuilds it.

It learns only harmless logins, so it rebuilds an unusual login badly. The error is the score.
One network depends a lot on its seed, so the model is 5 networks, and the score is their average.
"""

import os

os.environ["KERAS_BACKEND"] = "torch"  # must be set before keras is imported

import keras
import numpy as np
from keras import layers

from features.login_features import FEATURE_NAMES
from models.base import FeatureModel

LAST_PART = 0.15  # the last logins of the training part are only for early stopping
PATIENCE = 10  # stop after this many epochs without improvement
BATCH_SIZE = 32
PRECISION = "float64"  # more exact than the usual float32. It works only on CPU.
SEED_STEP = 100  # seed 42 gives the networks 42, 142, 242... So models with seeds 42 and 43 share no network.


class AutoencoderModel(FeatureModel):
    name = "autoencoder"
    libraries = ("keras", "torch")

    def __init__(self, hidden=32, middle=8, epochs=150, networks=5, seed=42):
        super().__init__(seed=seed, hidden=hidden, middle=middle, epochs=epochs, networks=networks)

    def fit(self, values):
        train, last = split_last_part(values)
        self.fit_scaling(train)
        train, last = self.scaled(train), self.scaled(last)
        self.networks, self.histories = [], []
        for number in range(self.settings["networks"]):
            network, history = self.train_network(train, last, self.settings["seed"] + number * SEED_STEP)
            self.networks.append(network)
            self.histories.append(history)

    def train_network(self, train, last, seed):
        """Return one trained network, and how its error fell."""
        keras.utils.set_random_seed(seed)
        with keras.device("cpu"):
            network = build_network(self.settings["hidden"], self.settings["middle"])
            stopping = keras.callbacks.EarlyStopping("val_loss", patience=PATIENCE, restore_best_weights=True)
            history = network.fit(
                train, train, validation_data=(last, last), epochs=self.settings["epochs"],
                batch_size=BATCH_SIZE, callbacks=[stopping], verbose=0,
            ).history  # fmt: skip
        return network, history

    def raw_scores(self, scaled):
        """The average squared difference between each login and its rebuilt copy, averaged over the networks.

        Each login is scored alone, also in a big batch. Together, Keras can change their last digits.
        """
        with keras.device("cpu"):
            return [np.mean([rebuilding_error(network, login) for network in self.networks]) for login in scaled]

    def save_model(self, folder):
        for path, network in zip(self.network_files(folder), self.networks):
            network.save(path)

    def load_model(self, folder):
        with keras.device("cpu"):
            self.networks = [keras.saving.load_model(path) for path in self.network_files(folder)]

    def network_files(self, folder):
        return [folder / f"network_{number + 1}.keras" for number in range(self.settings["networks"])]


def rebuilding_error(network, login):
    rebuilt = keras.ops.convert_to_numpy(network(login[None, :], training=False))[0]  # a batch of one login
    return np.mean((login - rebuilt) ** 2)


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
