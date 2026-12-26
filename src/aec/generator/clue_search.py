"""Searches for accidental clues: details that give an attack away, but that a real attacker wouldn't leave.

A small decision tree learns from the raw fields of validation and is tested on test.
data_check.py runs it.
"""

from sklearn.feature_extraction import DictVectorizer
from sklearn.inspection import permutation_importance
from sklearn.metrics import roc_auc_score
from sklearn.tree import DecisionTreeClassifier

# Fixed before looking at the results. Don't tune these.
TREE_SETTINGS = {"max_depth": 4, "min_samples_leaf": 10, "random_state": 42}
CLUE_AUC = 0.60  # 0.50 is guessing


def meaningless_fields(login, position):
    """Fields that should say nothing about an attack. The position is a share of the file, from 0 to 1."""
    fields = {"minute": login.timestamp.minute, "second": login.timestamp.second, "position": position}
    # The 32 characters of the ID, each as a number from 0 to 15.
    fields |= {f"id_{i:02}": int(character, 16) for i, character in enumerate(login.login_id.hex)}
    return fields


def all_fields(login, position):
    """Every raw field of one login, without the user's history."""
    fields = {name: getattr(login, name) for name in ["user_id", "city", "country", "device", "browser", "isp"]}
    fields |= {f"ip_{i}": int(part) for i, part in enumerate(str(login.ip_address).split("."), start=1)}
    fields |= {
        "failed_attempts": login.failed_attempts,
        "weekday": login.timestamp.weekday(),
        "hour": login.timestamp.hour,
    }
    return fields | meaningless_fields(login, position)


def make_table(pairs, make_fields):
    """Return the fields of every login, and whether it is an attack."""
    last = max(len(pairs) - 1, 1)
    fields = [make_fields(login, i / last) for i, (login, _) in enumerate(pairs)]
    return fields, [label.is_attack for _, label in pairs]


def search_clues(train_pairs, test_pairs, make_fields):
    """Train a tree on one part and test it on another.

    Returns its ROC AUC on the test pairs, and {field: (share of the tree, AUC lost on test)} for the fields it uses.
    The AUC lost is how much worse the tree gets when that field is shuffled.
    """
    train_fields, train_answers = make_table(train_pairs, make_fields)
    test_fields, test_answers = make_table(test_pairs, make_fields)
    # Text becomes one yes/no column for each value, such as "city=Haifa". Numbers stay as they are.
    columns = DictVectorizer(sparse=False)
    train_values, test_values = columns.fit_transform(train_fields), columns.transform(test_fields)
    tree = DecisionTreeClassifier(**TREE_SETTINGS).fit(train_values, train_answers)
    auc = roc_auc_score(test_answers, tree.predict_proba(test_values)[:, 1])
    lost = permutation_importance(tree, test_values, test_answers, scoring="roc_auc", n_repeats=20, random_state=42)
    used = {
        str(name): (float(share), float(drop))
        for name, share, drop in zip(columns.get_feature_names_out(), tree.feature_importances_, lost.importances_mean)
        if share > 0
    }
    return float(auc), used
