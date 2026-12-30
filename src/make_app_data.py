"""Step 4. Turn the tested models into the small files the app reads.

    python -m src.make_app_data

Each square's numbers come from models that did not train on that square's block, or on any survey square.
Writes app/data/areas.json, shops.json, places.json and test.json.
"""
import json

import numpy as np
import pandas as pd
import xgboost as xgb
from scipy.optimize import minimize_scalar
from scipy.stats import nbinom

from .build_table import points_file
from .config import APP_DATA, CELL_M, PROCESSED, REPORTS, SOUTH_DELHI, SURVEY_AREAS, TYPES, cell_of, to_lonlat, to_metres
from .train import AREA_FEATURES, FIT, TEST_SPLITS, features_for, hidden_predictions, load

NEEDS = {"poisson": ["poisson"], "xgboost": ["xgboost"], "boosted_street": ["boosted_street"],
         "blend": ["poisson", "boosted_street"]}
GOOD_NEIGHBOURHOOD = 10     # fewer mapped businesses than this in the 9 squares around = "hardly mapped"
OLD_DATA_YEARS = 2


# --- reasons ------------------------------------------------------------------------------------------------
def linear_reasons(predict, Z, X_train, columns=None):
    """For a straight-line model: weight x (value here - usual value)."""
    model = predict.model
    if columns is None:                                  # the Poisson pipeline: scaler + regression
        scaler, regression = model.steps[0][1], model.steps[1][1]
        return pd.DataFrame(scaler.transform(Z) * regression.coef_, columns=Z.columns, index=Z.index)
    return pd.DataFrame((Z[columns] - X_train[columns].mean()).to_numpy() * model.coef_, columns=columns, index=Z.index)


def tree_reasons(predict, Z):
    """For XGBoost: exact SHAP values, built into the library. They split one prediction fairly between features."""
    values = predict.model.get_booster().predict(xgb.DMatrix(Z), pred_contribs=True)
    return pd.DataFrame(values[:, :-1], columns=Z.columns, index=Z.index)


def reasons_of(name, predict, X, train, test):
    Z = X[test]
    if name == "poisson":
        return linear_reasons(predict, Z, X[train])
    trees = tree_reasons(predict, Z)
    if name == "xgboost":
        return trees
    return trees.add(linear_reasons(predict.street, Z, X[train], predict.street.columns), fill_value=0)[Z.columns]


# --- range and score ----------------------------------------------------------------------------------------
def fit_spread(y, p):
    """Real counts jump around more than a plain Poisson says. Find how much more (negative binomial spread)."""
    def loss(log_a):
        size = 1 / np.exp(log_a)
        return -nbinom.logpmf(y, size, size / (size + p)).sum()
    return float(np.exp(minimize_scalar(loss, bounds=(-6, 4), method="bounded").x))


def at_most(k, runs, spread):
    """Chance that a square like this has k or fewer mapped shops, averaged over the model runs."""
    size = 1 / spread
    return np.mean([nbinom.cdf(k, size, size / (size + p)) for p in runs], axis=0)


def likely_range(runs, spread):
    """80% range: from the 10% point to the 90% point."""
    low, high = np.zeros(len(runs[0]), int), np.zeros(len(runs[0]), int)
    done_low, done_high = np.zeros(len(low), bool), np.zeros(len(low), bool)
    for k in range(400):
        chance = at_most(np.full(len(low), k), runs, spread)
        low[(chance >= .10) & ~done_low], high[(chance >= .90) & ~done_high] = k, k
        done_low, done_high = done_low | (chance >= .10), done_high | (chance >= .90)
        if done_high.all():
            break
    return low, high


def confidence(neighbours, wins, years_old):
    """One word plus the reasons for it. 'High' needs fresh data, so the 2019 map can never reach it."""
    notes = []
    if neighbours < GOOD_NEIGHBOURHOOD:
        notes.append(f"Only {int(neighbours)} businesses are mapped around here, so the map itself may be the gap")
    if wins < 0.95:
        notes.append("For this shop type the model beats a simple guess only narrowly")
    if notes:
        return "Low", notes
    if years_old > OLD_DATA_YEARS:
        return "Medium", [f"The shop map is {years_old:.0f} years old. High needs a fresh map"]
    return "High", ["Fresh map, well-mapped area, and the model clearly beats simple guesses"]


# --- names --------------------------------------------------------------------------------------------------
def place_names(points, cells):
    """Name a square after the nearest mapped locality."""
    skip = ("sector", "pocket", "pkt", "block", "phase", "d-", "b-", "c-")
    places = [(p["tags"]["name"], *to_metres(p["lon"], p["lat"])) for p in points
              if p["tags"].get("place") in ("suburb", "locality", "neighbourhood", "quarter", "village") and p["tags"].get("name")
              and not p["tags"]["name"].lower().startswith(skip)]
    xy = np.array([[x, y] for _, x, y in places])
    names = []
    for col, row in zip(cells["col"], cells["row"]):
        gap = np.hypot(xy[:, 0] - (col + .5) * CELL_M, xy[:, 1] - (row + .5) * CELL_M)
        i = int(gap.argmin())
        names.append(places[i][0] if gap[i] < 900 else f"Near {places[i][0]}")
    return names


def main():
    APP_DATA.mkdir(parents=True, exist_ok=True)
    source = json.loads(points_file().read_text(encoding="utf-8"))
    cells, is_survey = load()
    test = json.loads((REPORTS / "model_test.json").read_text())
    kept = [n for n in TYPES if test[n].get("kept")]
    years_old = (pd.Timestamp.today() - pd.Timestamp(source["date"])).days / 365.25
    south = np.flatnonzero(cells["south_delhi"])
    out = {n: {} for n in kept}
    checks = {}

    for name in kept:
        chosen = test[name]["chosen"]
        runs, reasons = [], []
        for seed in TEST_SPLITS:
            parts = {}
            def watch(m, predict, X, train, hidden):
                parts.setdefault(m, []).append(reasons_of(m, predict, X, train, hidden))
            predicted = hidden_predictions(cells, name, seed, {m: FIT[m] for m in NEEDS[chosen]}, is_survey, watch)
            runs.append(predicted[chosen])
            reasons.append(sum(pd.concat(v).sort_index() for v in parts.values()) / len(parts))
        runs, reason = np.array(runs), sum(reasons) / len(reasons)
        y = cells[f"n__{name}"].to_numpy()
        spread = fit_spread(np.tile(y[~is_survey], len(runs)), runs[:, ~is_survey].ravel())
        low, high = likely_range(runs, spread)
        score = 100 * (1 - at_most(y, runs, spread))
        inside = ((y >= low) & (y <= high))[~is_survey]
        busy = (runs.mean(0) >= 0.5)[~is_survey]
        checks[name] = {"spread": spread, "range_holds": float(inside.mean()),
                        "range_holds_busy": float(inside[busy].mean()), "busy_squares": int(busy.sum())}
        for i in south:
            top = reason.loc[i].sort_values(key=np.abs, ascending=False).head(6)
            word, notes = confidence(cells.at[i, f"others_here__{name}"] + cells.at[i, f"others_around__{name}"],
                                     test[name]["wins"], years_old)
            out[name][int(i)] = {"mapped": int(y[i]), "expected": round(float(runs[:, i].mean()), 2), "low": int(low[i]),
                                 "high": int(high[i]), "score": round(float(score[i])), "confidence": word, "notes": notes,
                                 "others": [int(cells.at[i, f"others_here__{name}"]), int(cells.at[i, f"others_around__{name}"])],
                                 "reasons": [[f, round(float(v), 3)] for f, v in top.items() if abs(v) >= 0.05]}
        print(name, chosen, {k: round(v, 3) for k, v in checks[name].items()})

    # similar areas: closest on roads, land, transport and institutions (shops are left out on purpose)
    facts = cells.loc[south, AREA_FEATURES]
    scaled = np.log1p(facts)
    scaled = ((scaled - scaled.mean()) / scaled.std()).to_numpy()
    names = dict(zip(south, place_names(source["points"], cells.loc[south])))
    survey = {cell_of(lon, lat): k for k, (lat, lon) in SURVEY_AREAS.items()}
    areas = []
    for at, i in enumerate(south):
        c = cells.loc[i]
        gap = np.sqrt(((scaled - scaled[at]) ** 2).mean(1))
        far = np.hypot(cells.loc[south, "col"] - c["col"], cells.loc[south, "row"] - c["row"]).to_numpy() > 2
        alike = [int(south[j]) for j in np.argsort(gap) if far[j]][:4]
        west, north = to_lonlat(c["col"] * CELL_M, c["row"] * CELL_M)
        east, down = to_lonlat((c["col"] + 1) * CELL_M, (c["row"] + 1) * CELL_M)
        areas.append({"id": int(i), "name": names[i], "lat": round(c["lat"], 5), "lon": round(c["lon"], 5),
                      "box": [round(v, 5) for v in (west, down, east, north)],
                      "facts": {f: round(float(c[f]), 3) for f in AREA_FEATURES},
                      "businesses_here": int(c[f"others_here__{kept[0]}"] + c[f"n__{kept[0]}"]),
                      "businesses_near": int(c[f"others_here__{kept[0]}"] + c[f"others_around__{kept[0]}"] + c[f"n__{kept[0]}"]),
                      "similar": alike, "survey": survey.get((int(c["col"]), int(c["row"]))),
                      "types": {n: out[n][int(i)] for n in kept}})
    keep = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
    (APP_DATA / "areas.json").write_text(keep({"shops_date": source["date"], "types": {n: TYPES[n][0] for n in kept}, "areas": areas}), encoding="utf-8")

    s, w, n, e = SOUTH_DELHI
    pad = 0.012
    nearby = [x for x in json.loads((PROCESSED / "shops.json").read_text(encoding="utf-8"))["shops"]
              if s - pad < x["lat"] < n + pad and w - pad < x["lon"] < e + pad]
    (APP_DATA / "shops.json").write_text(keep([{"name": x["name"], "types": x["types"], "lat": round(x["lat"], 5),
                                                "lon": round(x["lon"], 5)} for x in nearby]), encoding="utf-8")
    places, seen = [], set()
    for p in source["points"]:
        t = p["tags"]
        kind = "locality" if t.get("place") in ("suburb", "locality", "neighbourhood", "quarter", "village") else \
               "metro" if t.get("railway") == "station" and t.get("station") == "subway" else \
               "market" if t.get("amenity") == "marketplace" else None
        label = t.get("name", "").strip()
        if kind and len(label) > 3 and s < p["lat"] < n and w < p["lon"] < e and (label.lower(), kind) not in seen:
            seen.add((label.lower(), kind))
            places.append({"name": label, "kind": kind, "lat": round(p["lat"], 5), "lon": round(p["lon"], 5)})
    (APP_DATA / "places.json").write_text(keep(places), encoding="utf-8")
    (REPORTS / "range_check.json").write_text(json.dumps(checks, indent=1))
    small = {n: {k: v for k, v in test[n].items() if k in ("label", "shops", "shops_south", "kept", "reason", "chosen", "best_simple", "wins")}
             | ({"scores": {m: {k: round(x[k], 4) for k in ("deviance", "deviance_south", "mae_south", "top10_south")}
                            for m, x in test[n]["scores"].items()}} if "scores" in test[n] else {}) for n in test}
    (APP_DATA / "test.json").write_text(keep({"types": small, "ranges": checks}))
    print(f"{len(areas)} areas, {len(nearby)} shops, {len(places)} search places")


if __name__ == "__main__":
    main()
