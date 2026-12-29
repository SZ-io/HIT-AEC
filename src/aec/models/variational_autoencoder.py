"""Variational Autoencoder (VAE): neural model that learns a smooth probability space of harmless logins.

CPU-only, float64 precision, and averages 5 seeded networks for stability.
During scoring, uses the deterministic latent mean (z_mean) so single logins match batches identically.
"""

import os

os.environ["KERAS_BACKEND"] = "torch"  # must be set before keras is imported

import keras
import numpy as np
from keras import layers

from features.login_features import FEATURE_NAMES
from models.autoencoder import BATCH_SIZE, PATIENCE, PRECISION, SEED_STEP, split_last_part
from models.base import FeatureModel


class _VAENetwork(keras.Model):
    """Minimal dense Variational Autoencoder trained with MSE + beta * KL divergence."""

    def __init__(self, input_dim, hidden, latent, beta):
        super().__init__()
        self.beta = beta
        self.encoder_hidden = layers.Dense(hidden, activation="relu", dtype=PRECISION)
        self.z_mean = layers.Dense(latent, dtype=PRECISION)
        self.z_log_var = layers.Dense(latent, dtype=PRECISION)
        self.decoder_hidden = layers.Dense(hidden, activation="relu", dtype=PRECISION)
        self.decoder_out = layers.Dense(input_dim, dtype=PRECISION)
        self.loss_tracker = keras.metrics.Mean(name="loss")

    def call(self, inputs, training=False):
        h = self.encoder_hidden(inputs)
        mean = self.z_mean(h)
        log_var = keras.ops.clip(self.z_log_var(h), -10.0, 10.0)
        if training:
            eps = keras.random.normal(shape=keras.ops.shape(mean), dtype=PRECISION)
            z = mean + keras.ops.exp(0.5 * log_var) * eps
        else:
            z = mean  # deterministic at inference
        return self.decoder_out(self.decoder_hidden(z))

    def _compute_loss(self, x, training):
        h = self.encoder_hidden(x)
        mean = self.z_mean(h)
        log_var = keras.ops.clip(self.z_log_var(h), -10.0, 10.0)
        if training:
            eps = keras.random.normal(shape=keras.ops.shape(mean), dtype=PRECISION)
            z = mean + keras.ops.exp(0.5 * log_var) * eps
        else:
            z = mean
        rebuilt = self.decoder_out(self.decoder_hidden(z))
        recon = keras.ops.mean(keras.ops.square(x - rebuilt), axis=-1)
        kl = -0.5 * keras.ops.mean(1.0 + log_var - keras.ops.square(mean) - keras.ops.exp(log_var), axis=-1)
        return keras.ops.mean(recon + self.beta * kl)

    def train_step(self, data):
        import torch

        x = data[0] if isinstance(data, tuple) else data
        self.zero_grad()
        loss = self._compute_loss(x, training=True)
        loss.backward()
        grads = [v.value.grad for v in self.trainable_variables]
        with torch.no_grad():
            self.optimizer.apply(grads, self.trainable_variables)
        self.loss_tracker.update_state(loss)
        return {"loss": self.loss_tracker.result()}

    def test_step(self, data):
        x = data[0] if isinstance(data, tuple) else data
        loss = self._compute_loss(x, training=False)
        self.loss_tracker.update_state(loss)
        return {"loss": self.loss_tracker.result()}

    @property
    def metrics(self):
        return [self.loss_tracker]


def _build_network(hidden, latent, beta):
    network = _VAENetwork(len(FEATURE_NAMES), hidden, latent, beta)
    # Build weights immediately with a single dummy input.
    network(np.zeros((1, len(FEATURE_NAMES)), dtype=PRECISION), training=False)
    network.compile(optimizer=keras.optimizers.Adam(learning_rate=1e-3))
    return network


class VariationalAutoencoderModel(FeatureModel):
    name = "variational_autoencoder"
    libraries = ("keras", "torch")

    def __init__(self, hidden=32, latent=6, beta=0.01, epochs=150, networks=5, seed=42):
        super().__init__(
            seed=seed,
            hidden=hidden,
            latent=latent,
            beta=beta,
            epochs=epochs,
            networks=networks,
        )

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
        keras.utils.set_random_seed(seed)
        with keras.device("cpu"):
            network = _build_network(
                self.settings["hidden"], self.settings["latent"], self.settings["beta"]
            )
            stopping = keras.callbacks.EarlyStopping("val_loss", patience=PATIENCE, restore_best_weights=True)
            history = network.fit(
                train,
                train,
                validation_data=(last, last),
                epochs=self.settings["epochs"],
                batch_size=BATCH_SIZE,
                callbacks=[stopping],
                verbose=0,
            ).history
        return network, history

    def raw_scores(self, scaled):
        """Deterministic rebuilding MSE (using z_mean), averaged over all seeded networks."""
        with keras.device("cpu"):
            return [np.mean([_rebuilding_error(network, login) for network in self.networks]) for login in scaled]

    def save_model(self, folder):
        for path, network in zip(self.weight_files(folder), self.networks):
            network.save_weights(path)

    def load_model(self, folder):
        with keras.device("cpu"):
            self.networks = []
            for path in self.weight_files(folder):
                network = _build_network(
                    self.settings["hidden"], self.settings["latent"], self.settings["beta"]
                )
                network.load_weights(path)
                self.networks.append(network)

    def weight_files(self, folder):
        return [folder / f"network_{number + 1}.weights.h5" for number in range(self.settings["networks"])]


def _rebuilding_error(network, login):
    rebuilt = keras.ops.convert_to_numpy(network(login[None, :], training=False))[0]
    return np.mean((login - rebuilt) ** 2)
