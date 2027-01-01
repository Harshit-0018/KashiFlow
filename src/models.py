"""Shared offline models. All parameters are fitted on the supplied blocks only."""

import math

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier, XGBRegressor

PARAMS = dict(
    n_estimators=90,
    learning_rate=0.055,
    max_depth=3,
    reg_lambda=5,
    min_child_weight=8,
    tree_method="hist",
    random_state=42,
    n_jobs=1,
)
BLOCKS = ("train", "validation", "calibration", "test")


def partition(days):
    """Use complete observed dates, even when observations are irregular."""
    dates = sorted(set(days))
    cuts = [0] + [int(len(dates) * p) for p in (0.6, 0.7, 0.8)] + [len(dates)]
    if len(set(cuts)) != 5:
        raise ValueError("Insufficient dates for four blocks")
    return {k: dates[a:b] for k, a, b in zip(BLOCKS, cuts, cuts[1:])}


def calendar(t):
    angle = (t.hour * 60 + t.minute) * math.tau / 1440
    return (
        [math.sin(angle * i) for i in (1, 2, 3)]
        + [math.cos(angle * i) for i in (1, 2, 3)]
        + [int(t.weekday() == i) for i in range(7)]
    )


def matrix(rows, omit=()):
    return np.array(
        [
            [v for name, group in r["x"].items() if name not in omit for v in group]
            for r in rows
        ],
        dtype=float,
    )


def classifier(name):
    if name == "logistic":
        return make_pipeline(StandardScaler(), LogisticRegression(C=0.3, max_iter=1000))
    if name == "xgboost":
        return XGBClassifier(**PARAMS)
    raise ValueError(name)


def regressor():
    return XGBRegressor(**PARAMS, objective="reg:squarederror")


def calibrate(raw, y, values):
    """Fit Platt scaling on a separate past block, falling back on flat scores."""

    def logits(p):
        p = np.clip(p, 1e-6, 1 - 1e-6)
        return np.log(p / (1 - p)).reshape(-1, 1)

    model = LogisticRegression(C=1).fit(logits(raw), y)
    if model.coef_[0, 0] <= 0:
        return np.full(len(values), np.mean(y))
    return model.predict_proba(logits(values))[:, 1]


def probability_metrics(y, p):
    both = len(set(y)) > 1
    return dict(
        average_precision=round(float(average_precision_score(y, p)), 5)
        if both
        else None,
        roc_auc=round(float(roc_auc_score(y, p)), 5) if both else None,
        brier=round(float(brier_score_loss(y, p)), 5),
    )


def paired_interval(daily):
    """Resample whole dates in pairs. Daily rows contain loss difference sum and count."""
    pairs = np.array(daily, float)
    if len(pairs) < 10:
        return None
    indices = np.random.default_rng(42).integers(len(pairs), size=(2000, len(pairs)))
    totals = pairs[indices].sum(axis=1)
    totals = totals[totals[:, 1] > 0]
    if len(totals) < 1900:
        return None
    return np.quantile(totals[:, 0] / totals[:, 1], [0.025, 0.975]).round(4).tolist()
