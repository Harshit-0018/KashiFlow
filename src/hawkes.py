"""Offline multivariate Hawkes study for continuously monitored onset times."""

import math
from dataclasses import dataclass
from datetime import date

import numpy as np
from scipy.optimize import minimize

from .models import paired_interval
from .queue_model import SITES

HALVES = (5, 15, 30)
CAP = 0.95


@dataclass(frozen=True)
class Session:
    day: str
    start: int
    end: int
    # Minutes from the session boundary and source index, sorted by time.
    events: tuple


def parse_sessions(data):
    """One complete co-monitored window per IST date, including quiet dates."""
    if data.get("clock") != "Asia/Kolkata" or data.get("resolution") != "onset_seconds":
        raise ValueError("Use exact verified onset seconds in IST")
    sites = data["sites"]
    if len(sites) < 2 or len(set(sites)) != len(sites) or not set(sites) <= set(SITES):
        raise ValueError("Specify two or more distinct study roads")
    sessions = []
    seen = set()
    for s in data["sessions"]:
        day = date.fromisoformat(s["day"]).isoformat()
        a, b = s["start_hour"], s["end_hour"]
        if day in seen or type(a) != int or type(b) != int or not 0 <= a < b <= 24:
            raise ValueError("Expected a single whole-hour session per date")
        if s.get("continuous") is not True:
            raise ValueError("Exclude interrupted monitoring")
        seen.add(day)
        pairs = []
        for seconds, site in s["onsets"]:
            if (
                site not in sites
                or type(seconds) != int
                or not 0 <= seconds < 3600 * (b - a)
            ):
                raise ValueError("Invalid onset site or time outside observation")
            pairs.append((seconds / 60, sites.index(site)))
        if len(set(pairs)) != len(pairs):
            raise ValueError("Repeated onset at the same site")
        sessions.append(Session(day, a, b, tuple(sorted(pairs))))
    return sites, sorted(sessions, key=lambda s: s.day)


def design(s, n, half):
    """Return history just before each event and its exact exposure integral."""
    beta = math.log(2) / half
    end = (s.end - s.start) * 60
    state = np.zeros(n)
    mass = np.zeros(n)
    rows = []
    prev = 0.0
    for t, source in s.events:
        state *= math.exp(-beta * (t - prev))
        # All events at a tied time see the same left limit.
        if rows and prev == t:
            history = rows[-1][2]
        else:
            history = state.copy()
        rows.append((source, s.start + int(t // 60), history))
        state[source] += beta
        mass[source] += -math.expm1(-beta * (end - t))
        prev = t
    return rows, mass


@dataclass
class Model:
    half: int
    background: np.ndarray
    weights: np.ndarray  # source by target

    def score(self, s):
        rows, mass = design(s, len(self.weights), self.half)
        log_events = sum(
            math.log(self.background[h, j] + x @ self.weights[:, j]) for j, h, x in rows
        )
        return float(
            log_events
            - 60 * self.background[s.start : s.end].sum()
            - (mass @ self.weights).sum()
        )


def fit(sessions, n, half, kind):
    """Constrained maximum likelihood with an hourly background per target."""
    if kind not in ("seasonal", "self", "network") or half not in HALVES:
        raise ValueError("Unsupported model or half-life")
    exposure = np.zeros(24 + n)
    training = [[] for _ in range(n)]
    for s in sessions:
        rows, mass = design(s, n, half)
        exposure[s.start : s.end] += 60
        exposure[24:] += mass
        for j, h, x in rows:
            training[j].append((h, x))
    hours = np.flatnonzero(exposure[:24])
    bg = np.zeros((24, n))
    weights = np.zeros((n, n))
    for j, events in enumerate(training):
        if not events:
            raise ValueError("Every target requires training onsets")
        sources = {"seasonal": [], "self": [j], "network": list(range(n))}[kind]
        idx = list(hours) + [24 + i for i in sources]
        full = np.zeros((len(events), 24 + n))
        for i, (h, x) in enumerate(events):
            full[i, h] = 1
            full[i, 24:] = x
        X = full[:, idx]
        integral = exposure[idx]
        # Rates are optimized in events per hour for numerical conditioning.
        X[:, : len(hours)] /= 60
        integral[: len(hours)] /= 60
        initial = np.zeros(len(idx))
        initial[: len(hours)] = np.maximum(
            1e-5, full[:, hours].sum(axis=0) / integral[: len(hours)]
        )

        def objective(coef):
            rate = X @ coef
            cost = integral @ coef - np.log(rate).sum()
            grad = integral - X.T @ (1 / rate)
            return cost / len(events), grad / len(events)

        coef = initial
        if sources:
            result = minimize(
                objective,
                initial,
                jac=True,
                method="SLSQP",
                bounds=[(1e-5, None)] * len(hours) + [(0, CAP)] * len(sources),
                constraints={
                    "type": "ineq",
                    "fun": lambda c: CAP - c[len(hours) :].sum(),
                },
                options=dict(ftol=1e-10, maxiter=400),
            )
            if not result.success or not np.isfinite(result.fun):
                raise RuntimeError("Hawkes optimization did not converge")
            coef = result.x
        bg[hours, j] = coef[: len(hours)] / 60
        weights[sources, j] = coef[len(hours) :]
    if weights.sum(axis=0).max() > CAP + 1e-7:
        raise RuntimeError("Unstable excitation fit")
    return Model(half, bg, weights)


def study(data):
    sites, sessions = parse_sessions(data)
    n = len(sites)
    split1, split2 = int(0.6 * len(sessions)), int(0.8 * len(sessions))
    train, val, test = sessions[:split1], sessions[split1:split2], sessions[split2:]
    waiting = dict(
        status="waiting_for_precise_onsets", days=len(sessions), enabled=False
    )
    if len(sessions) < 50:
        return dict(
            waiting, reason="Require 50 complete dates, including quiet sessions"
        )
    counts = np.bincount([j for s in train for _, j in s.events], minlength=n)
    if counts.min() < 30 or any(
        all(t % 5 == 0 for s in train for t, k in s.events if k == j) for j in range(n)
    ):
        return dict(
            waiting, reason="Require 30 training onsets per site and non-grid timing"
        )
    covered = {h for s in train for h in range(s.start, s.end)}
    if any(h not in covered for s in val + test for h in range(s.start, s.end)):
        return dict(waiting, reason="Missing training exposure for an evaluation hour")
    scores = {}
    models = {}
    validation = {}
    for name in ("seasonal", "self", "network"):
        candidates = {
            half: fit(train, n, half, name)
            for half in ((15,) if name == "seasonal" else HALVES)
        }
        likelihood = {
            half: sum(m.score(s) for s in val) for half, m in candidates.items()
        }
        model = candidates[max(likelihood, key=likelihood.get)]
        models[name] = model
        validation[name] = {str(h): round(v, 4) for h, v in likelihood.items()}
        scores[name] = np.array([model.score(s) for s in test])
    network = models["network"]
    comparisons = {}
    for name in ("seasonal", "self"):
        diff = scores["network"] - scores[name]
        comparisons[name] = dict(
            mean_daily_gain=round(float(diff.mean()), 4),
            ci95=paired_interval([(x, 1) for x in diff]),
        )
    evaluation_support = all(
        np.bincount([j for s in block for _, j in s.events], minlength=n).min() >= 5
        for block in (val, test)
    )
    stable = bool(evaluation_support) and all(
        m["ci95"] and m["ci95"][0] > 0 for m in comparisons.values()
    )
    return dict(
        status="retrospective_only",
        enabled=False,
        sites=sites,
        dates=[len(train), len(val), len(test)],
        training_counts=counts.tolist(),
        evaluation_support=evaluation_support,
        test_events=sum(len(s.events) for s in test),
        validation_log_likelihood=validation,
        test_log_likelihood={k: round(float(v.sum()), 4) for k, v in scores.items()},
        half_life_minutes=network.half,
        self_half_life_minutes=models["self"].half,
        source_to_target=network.weights.round(6).tolist(),
        spectral_radius=round(float(max(abs(np.linalg.eigvals(network.weights)))), 6),
        comparison=comparisons,
        stable_gain=stable,
    )


def simulate(coupling, seed=42, days=120):
    """Synthetic two-road branching process. Zero coupling is the common-rush-hour control."""
    from datetime import timedelta

    if not 0 <= coupling < 1:
        raise ValueError("Unstable synthetic process")
    rng = np.random.default_rng(seed)
    sessions = []
    for d in range(days):
        onsets = set()
        for hour, rate in enumerate([1.7, 4.2, 2.1]):
            for site in ("gir", "god"):
                for sec in rng.integers(0, 3600, size=rng.poisson(rate)):
                    onsets.add((3600 * hour + int(sec), site))
        for t, site in sorted(onsets):
            if site == "gir":
                for lag in rng.exponential(
                    900 / math.log(2), size=rng.poisson(coupling)
                ):
                    when = t + max(1, round(lag))
                    if when < 10800:
                        onsets.add((when, "god"))
        sessions.append(
            dict(
                day=str(date(2000, 1, 1) + timedelta(days=d)),
                continuous=True,
                start_hour=17,
                end_hour=20,
                onsets=sorted(onsets),
            )
        )
    return dict(
        clock="Asia/Kolkata",
        resolution="onset_seconds",
        sites=["gir", "god"],
        sessions=sessions,
    )
