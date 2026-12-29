import copy
import json
import math
from collections import namedtuple

import numpy as np
import pytest

from features.login_features import FEATURE_NAMES, FeatureCalculator, LoginFeatures
from generator.attacks import ATTACK_COUNTS
from generator.dataset import labels_file, logins_file, write_records
from login_event import LoginLabel
from models import base, training
from models.autoencoder import AutoencoderModel, split_last_part
from models.compression import CompressionModel
from models.gaussian_mixture import GaussianMixtureModel
from models.isolation_forest import IsolationForestModel
from models.local_outlier_factor import LocalOutlierFactorModel
from models.variational_autoencoder import VariationalAutoencoderModel

TINY = {
    IsolationForestModel: {"trees": 10, "logins_per_tree": 32},
    AutoencoderModel: {"hidden": 4, "middle": 2, "epochs": 2, "networks": 2},
    LocalOutlierFactorModel: {"neighbors": 10},
    GaussianMixtureModel: {"components": 2, "n_init": 1},
    VariationalAutoencoderModel: {"hidden": 4, "latent": 2, "epochs": 2, "networks": 2},
}
BOTH = pytest.mark.parametrize("model_class", TINY)


def made_up_rows(count=80, seed=1):
    numbers = np.random.default_rng(seed).normal(size=(count, len(FEATURE_NAMES)))
    return [LoginFeatures(*row) for row in numbers.tolist()]


ROWS = made_up_rows()
STRANGE = LoginFeatures(*[50.0] * len(FEATURE_NAMES))


@pytest.fixture(scope="module")
def trained():
    """Train each tiny model only once."""
    return {model_class: model_class(**settings).train(ROWS) for model_class, settings in TINY.items()}


def change_info(folder, **changes):
    path = folder / "info.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | changes))


@BOTH
def test_saved_and_loaded_model_gives_the_same_scores(trained, model_class, tmp_path):
    model = trained[model_class]
    model.save(tmp_path, threshold=0.7)
    loaded = model_class.load(tmp_path)
    rows = made_up_rows(30, seed=2) + [STRANGE]
    assert loaded.score(rows) == model.score(rows)
    assert (loaded.threshold, loaded.settings) == (0.7, model.settings)


@BOTH
def test_one_login_gets_the_same_score_as_in_a_batch(trained, model_class):
    model = trained[model_class]
    rows = ROWS + [STRANGE]
    assert [model.score([row])[0] for row in rows] == model.score(rows)
    assert model.score([]) == []


@BOTH
def test_strange_login_gets_a_high_score(trained, model_class):
    scores = trained[model_class].score(ROWS + [STRANGE])
    assert scores[-1] > np.quantile(scores[:-1], 0.9)


@BOTH
def test_same_seed_gives_the_same_model(trained, model_class):
    again = model_class(**TINY[model_class]).train(ROWS)
    assert again.score(ROWS) == trained[model_class].score(ROWS)


@BOTH
def test_wrong_features_give_a_clear_error(trained, model_class):
    model = trained[model_class]
    missing = namedtuple("Missing", FEATURE_NAMES[1:])(*ROWS[0][1:])
    other_order = namedtuple("OtherOrder", FEATURE_NAMES[::-1])(*ROWS[0])
    with pytest.raises(ValueError, match=r"Missing: \['ip_uses'\]"):
        model.score([missing])
    with pytest.raises(ValueError, match="order must be"):
        model.score([other_order])
    with pytest.raises(ValueError, match="must be a LoginFeatures"):
        model.score([list(ROWS[0])])


@pytest.mark.parametrize("value", [None, math.nan, math.inf, "3", True])
def test_value_that_is_not_a_normal_number_gives_a_clear_error(trained, value):
    with pytest.raises(ValueError, match="failed_now must be a normal number"):
        trained[IsolationForestModel].score([ROWS[0]._replace(failed_now=value)])


@BOTH
def test_untrained_model_gives_a_clear_error(model_class, tmp_path):
    with pytest.raises(ValueError, match="not trained yet"):
        model_class().score(ROWS)
    with pytest.raises(ValueError, match="not trained yet"):
        model_class().save(tmp_path, threshold=1)


def test_loading_the_wrong_files_gives_a_clear_error(trained, tmp_path):
    with pytest.raises(FileNotFoundError, match="no saved model"):
        IsolationForestModel.load(tmp_path)
    trained[IsolationForestModel].save(tmp_path, threshold=1)
    with pytest.raises(ValueError, match="has the model isolation_forest, not autoencoder"):
        AutoencoderModel.load(tmp_path)
    change_info(tmp_path, features=list(FEATURE_NAMES[1:]))
    with pytest.raises(ValueError, match="trained on other features"):
        IsolationForestModel.load(tmp_path)


def test_other_library_version_gives_a_clear_error(trained, tmp_path):
    trained[IsolationForestModel].save(tmp_path, threshold=1)
    change_info(tmp_path, versions={"scikit-learn": "0.1", "numpy": "0.1"})
    with pytest.raises(ValueError, match="requirements.txt"):
        IsolationForestModel.load(tmp_path)


def test_linux_ending_of_the_pytorch_version_is_ignored(monkeypatch):
    monkeypatch.setattr(base, "version", lambda library: "2.15.0+cpu")
    assert base.library_versions(["torch"]) == {"torch": "2.15.0"}


def test_early_stopping_gets_only_the_latest_logins():
    first, last = split_last_part(np.arange(100))
    assert (len(first), len(last)) == (85, 15)
    assert first.max() < last.min()


def test_autoencoder_score_is_the_average_of_different_networks(trained):
    model = trained[AutoencoderModel]
    together = model.score(ROWS)
    alone = []
    for network in model.networks:
        one = copy.copy(model)
        one.networks = [network]
        alone.append(one.score(ROWS))
    assert len(alone) == 2 and alone[0] != alone[1]
    assert together == pytest.approx(np.mean(alone, axis=0), abs=2e-6)


def test_shares_become_rarity_and_other_features_stay():
    row = ROWS[0]._replace(device_share=1.0, city_share=0.1, hour_share=0.0, failed_now=3.0)
    values = np.array([row])
    changed = LoginFeatures(*base.with_rarity(values)[0])
    assert (changed.device_share, changed.city_share) == pytest.approx((0, 2.3026), abs=1e-4)
    assert changed.hour_share == pytest.approx(5.2983, abs=1e-4)  # a share of 0 has a limit
    assert (changed.failed_now, changed.ip_uses) == (3, row.ip_uses)
    assert values[0][FEATURE_NAMES.index("city_share")] == 0.1  # the original table didn't change


def test_isolation_forest_ignores_earlier_failed_attempts(trained):
    changed = [row._replace(failed_24h=30.0, failed_7d=50.0) for row in ROWS]
    forest, network = trained[IsolationForestModel], trained[AutoencoderModel]
    assert forest.score(changed) == forest.score(ROWS)
    assert network.score(changed) != network.score(ROWS)  # the Autoencoder still uses them


def test_lof_and_gmm_use_all_features_and_cap_on_small_training_sets():
    assert LocalOutlierFactorModel.ignored == ()
    assert GaussianMixtureModel.ignored == ()
    few = ROWS[:3]
    lof = LocalOutlierFactorModel(neighbors=20).train(few)
    gmm = GaussianMixtureModel(components=5, n_init=1).train(few)
    assert len(lof.score(few)) == 3
    assert len(gmm.score(few)) == 3


def test_compression_model_train_score_save_load_and_strange_login(tmp_path):
    logins = training.example_logins()
    history, live = logins[:40], logins[40:]
    model = CompressionModel().train(history)
    scores = model.score(live)
    assert len(scores) == len(live)
    # Single login gives identical score as batch.
    assert [model.score([login])[0] for login in live] == scores
    assert model.score([]) == []
    # Unusual login (new IP, city, ISP, device) scores higher than ordinary login.
    assert scores[-1] > scores[0]
    # Save and load round-trip.
    model.save(tmp_path, threshold=0.8)
    loaded = CompressionModel.load(tmp_path)
    assert loaded.score(live) == scores
    assert loaded.threshold == 0.8
    # Committed compression model matches example_scores.json.
    expected = json.loads((base.SAVED_FOLDER / training.EXAMPLES_FILE).read_text(encoding="utf-8"))
    committed = CompressionModel.load()
    assert committed.score(live) == pytest.approx(expected["compression"], abs=1e-5, rel=1e-6)


def test_autoencoder_scaling_ignores_the_early_stopping_logins():
    changed = ROWS[:68] + [STRANGE] * 12  # the last 15% of 80
    model = AutoencoderModel(**TINY[AutoencoderModel]).train(changed)
    assert model.mean == pytest.approx(np.mean(base.with_rarity(np.array(ROWS[:68])), axis=0))


def test_attacks_stay_in_the_history_but_not_in_training(tmp_path):
    logins = training.example_logins()
    attack = 44  # the last login
    labels = [
        LoginLabel(
            login_id=login.login_id, is_attack=number in (10, attack),
            attack_type="mimic" if number in (10, attack) else None,
            scenario="mimic" if number in (10, attack) else "normal",
        )
        for number, login in enumerate(logins)
    ]  # fmt: skip
    for part, chosen in [("train", slice(0, 40)), ("validation", slice(40, None))]:
        write_records(logins_file(tmp_path, part), logins[chosen])
        write_records(labels_file(tmp_path, part), labels[chosen])
    # There is no test file here, so opening it would fail.
    data = training.prepare_data(tmp_path)
    calculator = FeatureCalculator()
    rows = [calculator.process(login) for login in logins]
    assert data.train_attacks == 1
    assert data.harmless == rows[:10] + rows[11:40]
    assert data.validation == rows[40:]
    assert data.for_training(skip_first_logins=True) == rows[15:40]  # trust 0.5 needs 15 of 30 days


def fake_runs(*caught):
    return [{"attacks_caught": {"flagged": number}} for number in caught]


def test_a_simpler_setting_stays_unless_the_gain_is_clear():
    assert training.choose({"A": fake_runs(30, 32), "B": fake_runs(33, 34)}) == "A"  # only 2.5 more
    assert training.choose({"A": fake_runs(30, 32), "B": fake_runs(34, 34)}) == "B"
    assert training.choose({"A": fake_runs(30, 32), "B": fake_runs(10, 10)}) == "A"


@BOTH
def test_committed_model_gives_the_expected_scores(model_class):
    """The models in GitHub were trained on a Mac, and must work the same on Linux and Windows."""
    expected = json.loads((base.SAVED_FOLDER / training.EXAMPLES_FILE).read_text(encoding="utf-8"))
    model = model_class.load()
    assert model.score(training.example_features()) == pytest.approx(expected[model.name], abs=1e-5, rel=1e-6)


def test_committed_thresholds_match_the_evaluation_results():
    for model_class in TINY:
        result = training.RESULTS_FOLDER / f"{model_class.name}_validation.json"
        assert model_class.load().threshold == json.loads(result.read_text(encoding="utf-8"))["threshold"]
        assert set(json.loads(result.read_text(encoding="utf-8"))["attacks_caught_by_type"]) == set(ATTACK_COUNTS)
