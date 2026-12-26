"""Lab 2 Model B: Autoencoder with embeddings. Copied from the lab notebook with the same settings."""
import os
os.environ["KERAS_BACKEND"] = "torch"   # must be set before keras is imported

import keras
import numpy as np
from keras import layers
from sklearn.preprocessing import StandardScaler

from baseline.data import SEED, categorical_cols, numeric_cols


def fit_preprocessing(train_df, normal_train_df):
    """Fit the scaler on normal train rows and give every category value a number."""
    num_scaler = StandardScaler()
    num_scaler.fit(normal_train_df[numeric_cols])

    category_maps = {}
    category_sizes = {}
    for col in categorical_cols:
        values = sorted(train_df[col].astype(str).unique().tolist())
        category_maps[col] = {value: i + 1 for i, value in enumerate(values)}  # 0 = unknown
        category_sizes[col] = len(values) + 1
    return num_scaler, category_maps, category_sizes


def prepare_ae_frame(frame, num_scaler, category_maps):
    numeric = num_scaler.transform(frame[numeric_cols]).astype("float32")
    inputs = {"numeric": numeric}
    targets = {"numeric_out": numeric}
    for col in categorical_cols:
        indices = frame[col].astype(str).map(category_maps[col]).fillna(0).astype("int32").to_numpy()
        inputs[col] = indices
        targets[f"{col}_out"] = indices
    return inputs, targets


def build_autoencoder(category_sizes):
    """Numbers + one embedding per category -> 32 -> 8 -> 32 -> rebuild the inputs."""
    numeric_input = layers.Input(shape=(len(numeric_cols),), name="numeric")
    model_inputs = {"numeric": numeric_input}
    parts = [numeric_input]

    for col in categorical_cols:
        inp = layers.Input(shape=(), dtype="int32", name=col)
        model_inputs[col] = inp
        emb_dim = min(8, max(2, int(np.ceil(np.sqrt(category_sizes[col])))))
        emb = layers.Embedding(category_sizes[col], emb_dim, name=f"{col}_embedding")(inp)
        parts.append(layers.Flatten()(emb))

    combined = layers.Concatenate(name="combined_features")(parts)
    hidden = layers.Dense(32, activation="relu")(combined)
    latent = layers.Dense(8, activation="relu", name="behavior_embedding")(hidden)
    decoded = layers.Dense(32, activation="relu")(latent)

    outputs = {"numeric_out": layers.Dense(len(numeric_cols), name="numeric_out")(decoded)}
    for col in categorical_cols:
        outputs[f"{col}_out"] = layers.Dense(category_sizes[col], activation="softmax", name=f"{col}_out")(decoded)

    autoencoder = keras.Model(inputs=model_inputs, outputs=outputs)

    losses = {"numeric_out": "mse"}
    loss_weights = {"numeric_out": 1.0}
    for col in categorical_cols:
        losses[f"{col}_out"] = "sparse_categorical_crossentropy"
        loss_weights[f"{col}_out"] = 0.35

    autoencoder.compile(
        optimizer=keras.optimizers.Adam(learning_rate=1e-3),
        loss=losses,
        loss_weights=loss_weights
    )
    return autoencoder


def ae_anomaly_scores(model, inputs, targets):
    """Numeric reconstruction error + 0.35 * categorical loss."""
    predictions = model.predict(inputs, verbose=0)
    numeric_error = np.mean(np.square(targets["numeric_out"] - predictions["numeric_out"]), axis=1)

    categorical_error = np.zeros(len(numeric_error), dtype="float32")
    eps = 1e-8
    for col in categorical_cols:
        true_idx = targets[f"{col}_out"].astype(int)
        probs = predictions[f"{col}_out"]
        categorical_error += -np.log(probs[np.arange(len(true_idx)), true_idx] + eps)

    categorical_error /= len(categorical_cols)
    return numeric_error + 0.35 * categorical_error


def run_autoencoder(train_df, val_df, test_df, seed=SEED):
    """Train on normal logins only. Return the 0/1 test predictions and the training details."""
    keras.utils.set_random_seed(seed)
    normal_train_df = train_df[train_df["is_attack"] == 0].copy()
    normal_val_df = val_df[val_df["is_attack"] == 0].copy()

    num_scaler, category_maps, category_sizes = fit_preprocessing(train_df, normal_train_df)
    ae_train_inputs, ae_train_targets = prepare_ae_frame(normal_train_df, num_scaler, category_maps)
    ae_val_inputs, ae_val_targets = prepare_ae_frame(normal_val_df, num_scaler, category_maps)
    ae_test_inputs, ae_test_targets = prepare_ae_frame(test_df, num_scaler, category_maps)

    # The lab ran on CPU. On a Mac, Keras picks the GPU by default, and the same seeds then train
    # differently (3 of 8 attacks caught instead of 5). This block affects only the baseline.
    with keras.device("cpu"):
        autoencoder = build_autoencoder(category_sizes)
        callbacks = [keras.callbacks.EarlyStopping(monitor="val_loss", patience=10, restore_best_weights=True)]
        history = autoencoder.fit(
            ae_train_inputs,
            ae_train_targets,
            validation_data=(ae_val_inputs, ae_val_targets),
            epochs=150,
            batch_size=32,
            shuffle=True,
            callbacks=callbacks,
            verbose=0
        )

        # The threshold is the 99th percentile of the normal validation scores.
        normal_val_score = ae_anomaly_scores(autoencoder, ae_val_inputs, ae_val_targets)
        ae_score = ae_anomaly_scores(autoencoder, ae_test_inputs, ae_test_targets)

    threshold = np.percentile(normal_val_score, 99)
    ae_pred = (ae_score > threshold).astype(int)

    details = {
        "device": autoencoder.weights[0].value.device.type,
        "epochs": len(history.history["loss"]),
        "best_validation_loss": round(float(min(history.history["val_loss"])), 4),
        "threshold": round(float(threshold), 4),
    }
    return ae_pred, details
