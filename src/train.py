"""Step 3. Train, and test honestly against simple guesses.

    python -m src.train

Every number here is for squares the model did NOT see: whole 3 km blocks are hidden, never random squares.
Writes reports/model_test.json, reports/model_test.csv and data/processed/predictions.csv.
"""
import json
import warnings

import numpy as np
import pandas as pd
import xgboost as xgb
from sklearn.linear_model import PoissonRegressor
from sklearn.neighbors import NearestNeighbors
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .config import BLOCK_CELLS, MIN_CELLS, MIN_SHOPS, PROCESSED, REPORTS, SURVEY_AREAS, TYPES, cell_of

AREA_FEATURES = ["main_road_m", "local_road_m", "street_m", "service_road_m", "residential_share", "commercial_share",
                 "industrial_share", "green_share", "military_share", "big_floor_m2", "building_height_m", "metro_km",
                 "bus_stops_near", "schools_colleges_near", "hospitals_clinics_near", "offices_near", "banks_atms_near",
                 "hotels_near", "markets_cinemas_near", "map_detail"]
LOG_FEATURES = {f for f in AREA_FEATURES if not f.endswith("_share") and f != "building_height_m"}
FOLDS, SIMILAR = 5, 25
CHOOSE_SPLITS = [0, 1, 2]                # used to choose between our models
TEST_SPLITS = [10, 11, 12, 13, 14]       # new splits: the pass/fail numbers come only from these
SIMPLE = ["city_average", "similar_areas", "busy_street"]      # the simple guesses to beat
MODELS = ["poisson", "xgboost", "boosted_street", "blend"]     # from simple to complex
warnings.filterwarnings("ignore", category=UserWarning)


def features_for(cells, name):
    """Features for one shop type. log1p squeezes big counts: 100 vs 200 matters less than 0 vs 1."""
    X = cells[AREA_FEATURES].copy()
    X["others_here"] = cells[f"others_here__{name}"]            # never includes shops of this type
    X["others_around"] = cells[f"others_around__{name}"]
    for column in X:
        if column in LOG_FEATURES or column.startswith("others_"):
            X[column] = np.log1p(X[column])
    return X


def deviance(y, p):
    """Poisson deviance per square. 0 = perfect. Punishes missing a crowded square more than a small miss."""
    p = np.clip(p, 1e-6, None)
    return 2 * (np.where(y > 0, y * np.log(np.where(y > 0, y, 1) / p), 0) - (y - p))


def block_ids(cells):
    return (cells["col"] // BLOCK_CELLS).astype(str) + "_" + (cells["row"] // BLOCK_CELLS).astype(str)


def block_folds(cells, seed, folds=FOLDS):
    """Give each whole block to one fold."""
    blocks = block_ids(cells)
    names = np.array(sorted(blocks.unique()))
    np.random.default_rng(seed).shuffle(names)
    return blocks.map({b: i % folds for i, b in enumerate(names)}).to_numpy()


def touching(cells, test):
    """Squares next to a hidden square. They share neighbours with it, so they are not trained on either."""
    hidden = set(zip(cells["col"][test], cells["row"][test]))
    return np.array([any((c + i, r + j) in hidden for i in (-1, 0, 1) for j in (-1, 0, 1))
                     for c, r in zip(cells["col"], cells["row"])])


# --- the models: each takes training data and returns a function that predicts ---------------------------
def fit_city_average(X, y, groups):
    mean = max(y.mean(), 1e-6)
    return lambda Z: np.full(len(Z), mean)


def fit_similar_areas(X, y, groups):
    scale = StandardScaler().fit(X)
    near = NearestNeighbors(n_neighbors=SIMILAR).fit(scale.transform(X))
    prior = y.mean()
    # one extra "average square" is mixed in, so the guess is never exactly 0
    return lambda Z: (y[near.kneighbors(scale.transform(Z), return_distance=False)].sum(1) + prior) / (SIMILAR + 1)


def fit_busy_street(X, y, groups):
    """More of any shop where there are already many other shops. Uses nothing else."""
    columns = ["others_here", "others_around"]
    model = PoissonRegressor(alpha=1e-4, max_iter=2000).fit(X[columns], y)
    def predict(Z):
        return model.predict(Z[columns])
    predict.model, predict.columns = model, columns
    return predict


def pick(X, y, groups, options, fit):
    """Choose a setting with an inner block test, using training data only."""
    names = np.array(sorted(set(groups)))
    np.random.default_rng(0).shuffle(names)
    part = pd.Series(groups).map({g: i % 3 for i, g in enumerate(names)}).to_numpy()
    scores = []
    for option in options:
        total = 0
        for k in range(3):
            inside, outside = part != k, part == k
            total += deviance(y[outside], fit(X[inside], y[inside], option)(X[outside])).sum()
        scores.append(total)
    return options[int(np.argmin(scores))]


def _poisson(X, y, alpha):
    model = make_pipeline(StandardScaler(), PoissonRegressor(alpha=alpha, max_iter=3000)).fit(X, y)
    # a straight-line model can explode far outside what it saw: cap at 3 x the highest training count
    def predict(Z):
        return np.clip(model.predict(Z), 1e-6, 3 * y.max())
    predict.model = model
    return predict


def _xgboost(X, y, option, seed=0):
    depth, rounds = option
    model = xgb.XGBRegressor(objective="count:poisson", max_depth=depth, n_estimators=rounds, learning_rate=0.05,
                             subsample=0.8, colsample_bytree=0.6, min_child_weight=2, reg_lambda=5, max_delta_step=0.7,
                             n_jobs=1, random_state=seed).fit(X, y)
    def predict(Z):
        return np.clip(model.predict(Z), 1e-6, None)
    predict.model = model
    return predict


ALPHAS = [0.001, 0.01, 0.1, 1.0]
TREES = [(1, 100), (1, 300), (2, 60), (2, 150), (3, 60), (3, 150)]


def fit_poisson(X, y, groups):
    return _poisson(X, y, pick(X, y, groups, ALPHAS, _poisson))


def fit_xgboost(X, y, groups):
    return _xgboost(X, y, pick(X, y, groups, TREES, _xgboost))


def _boosted_street(X, y, option, seed=0):
    """XGBoost that starts from the busy-street guess and only learns corrections to it."""
    depth, rounds = option
    street = fit_busy_street(X, y, None)
    model = xgb.XGBRegressor(objective="count:poisson", max_depth=depth, n_estimators=rounds, learning_rate=0.03,
                             subsample=0.8, colsample_bytree=0.6, min_child_weight=2, reg_lambda=10, max_delta_step=0.7,
                             n_jobs=1, random_state=seed)
    start = lambda Z: np.log(np.clip(street(Z), 1e-6, None))
    model.fit(X, y, base_margin=start(X))
    def predict(Z):
        return np.clip(model.predict(Z, base_margin=start(Z)), 1e-6, None)
    predict.model, predict.start, predict.street = model, start, street
    return predict


def fit_boosted_street(X, y, groups):
    return _boosted_street(X, y, pick(X, y, groups, TREES, _boosted_street))


def blend(a, b):
    """Average on the log scale (geometric mean)."""
    return np.exp((np.log(np.clip(a, 1e-6, None)) + np.log(np.clip(b, 1e-6, None))) / 2)


FIT = {"city_average": fit_city_average, "similar_areas": fit_similar_areas, "busy_street": fit_busy_street,
       "poisson": fit_poisson, "xgboost": fit_xgboost, "boosted_street": fit_boosted_street}
ALL = [*FIT, "blend"]


def hidden_predictions(cells, name, seed, models=FIT, banned=None, watch=None):
    """Predict every square with models that never saw its block.

    banned: squares that must never be trained on (the survey squares).
    watch:  optional function(model name, predictor, squares) called for each hidden part; used to collect reasons.
    """
    X, y = features_for(cells, name), cells[f"n__{name}"].to_numpy()
    fold, groups = block_folds(cells, seed), block_ids(cells).to_numpy()
    out = {m: np.zeros(len(cells)) for m in models}
    for k in range(FOLDS):
        test = fold == k
        train = ~touching(cells, test)
        if banned is not None:
            train &= ~banned
        for m, fit in models.items():
            predict = fit(X[train], y[train], groups[train])
            out[m][test] = predict(X[test])
            if watch:
                watch(m, predict, X, train, test)
    if "poisson" in out and "boosted_street" in out:
        out["blend"] = blend(out["poisson"], out["boosted_street"])
    return out


def top_tenth(y, p):
    """Rank squares by prediction. What share of the hidden shops is in the top 10% of squares?"""
    best = np.argsort(-p, kind="stable")[:max(1, len(p) // 10)]
    return float(y[best].sum() / y.sum()) if y.sum() else None


def resample_wins(cells, y, p, q, times=1000):
    """Redraw the blocks 1,000 times. How often is p's total error lower than q's?"""
    diff = pd.Series(deviance(y, p) - deviance(y, q)).groupby(block_ids(cells).to_numpy()).sum().to_numpy()
    rng = np.random.default_rng(1)
    return float(np.mean([diff[rng.integers(0, len(diff), len(diff))].sum() < 0 for _ in range(times)]))


def load():
    cells = pd.read_csv(PROCESSED / "cells.csv")
    survey = {cell_of(lon, lat) for lat, lon in SURVEY_AREAS.values()}
    is_survey = np.array([(c, r) in survey for c, r in zip(cells["col"], cells["row"])])
    return cells, is_survey


def main():
    REPORTS.mkdir(exist_ok=True)
    cells, is_survey = load()
    data = cells[~is_survey].reset_index(drop=True)              # survey squares are gone from here on
    south = data["south_delhi"].to_numpy()
    rows, results, saved = [], {}, {}
    for name in TYPES:
        y = data[f"n__{name}"].to_numpy()
        entry = {"label": TYPES[name][0], "shops": int(y.sum()), "squares": int((y > 0).sum()),
                 "shops_south": int(y[south].sum())}
        results[name] = entry
        if entry["shops"] < MIN_SHOPS or entry["squares"] < MIN_CELLS:
            entry.update(kept=False, reason=f"too few mapped shops ({entry['shops']} in {entry['squares']} squares)")
            print(f"{name}: not tested, {entry['reason']}")
            continue
        first = [hidden_predictions(data, name, seed, {m: FIT[m] for m in ("poisson", "xgboost", "boosted_street")})
                 for seed in CHOOSE_SPLITS]
        choose = {m: float(np.mean([deviance(y, r[m]).mean() for r in first])) for m in MODELS}
        chosen = min(MODELS, key=lambda m: choose[m])                      # a tie goes to the simpler model
        runs = [hidden_predictions(data, name, seed) for seed in TEST_SPLITS]
        mean = {m: np.mean([r[m] for r in runs], axis=0) for m in ALL}
        entry["choose_scores"] = choose
        entry["scores"] = {}
        for m in ALL:
            score = {"deviance": float(np.mean([deviance(y, r[m]).mean() for r in runs])),
                     "deviance_south": float(np.mean([deviance(y[south], r[m][south]).mean() for r in runs])),
                     "mae_south": float(np.mean([np.abs(y - r[m])[south].mean() for r in runs])),
                     "top10_south": float(np.mean([top_tenth(y[south], r[m][south]) for r in runs])),
                     "per_split": [float(deviance(y, r[m]).mean()) for r in runs]}
            entry["scores"][m] = score
            rows.append({"type": name, "model": m, **{k: v for k, v in score.items() if k != "per_split"}})
        s = entry["scores"]
        rival = min(SIMPLE, key=lambda m: s[m]["deviance"])
        wins = float(np.mean([resample_wins(data, y, r[chosen], r[rival]) for r in runs]))
        good = s[chosen]["deviance"] < s[rival]["deviance"]
        good_south = s[chosen]["deviance_south"] < s["city_average"]["deviance_south"]
        entry.update(chosen=chosen, best_simple=rival, wins=wins, kept=bool(good and good_south and wins >= 0.9))
        if not entry["kept"]:
            entry["reason"] = ("does not beat the simple guess" if not good else
                               "no better than the city average in South Delhi" if not good_south else
                               f"wins against the simple guess in only {wins:.0%} of resamples (90% needed)")
        saved[name] = mean
        print(f"{name:12s} " + " ".join(f"{m}={s[m]['deviance']:.4f}" for m in ALL) +
              f" | south " + " ".join(f"{s[m]['deviance_south']:.3f}" for m in ALL) +
              f" | chosen={chosen} vs {rival} wins={wins:.2f} kept={entry['kept']}")
    (REPORTS / "model_test.json").write_text(json.dumps(results, indent=1))
    pd.DataFrame(rows).round(4).to_csv(REPORTS / "model_test.csv", index=False)
    np.savez_compressed(PROCESSED / "hidden_predictions.npz",
                        **{f"{n}|{m}": p for n, d in saved.items() for m, p in d.items()})


if __name__ == "__main__":
    main()
