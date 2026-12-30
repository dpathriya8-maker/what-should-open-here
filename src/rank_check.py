"""Two more honest checks, on hidden squares only.

    python -m src.rank_check

1) Inside one square: hide ONE shop type completely (from every model's view), let the models order all types, and see
   where the hidden one lands among the types that are not there. Compared with one fixed city-wide popularity order.
   An earlier version left the hidden shops visible to the other types' models, which was unfair. Both are reported.
2) Does the confidence word mean anything? Compare the model's gain over the simple guess for Medium and Low.
"""
import json

import numpy as np

from .config import PROCESSED, REPORTS, TYPES
from .make_app_data import GOOD_NEIGHBOURHOOD
from .train import FIT, deviance, features_for, hidden_predictions, load
from .make_app_data import NEEDS
from .train import blend


def order_quality(real, guess):
    """AUC inside each square: chance that a type which IS there is placed above one that is not. 0.5 = coin toss."""
    scores = []
    for r, g in zip(real, guess):
        yes, no = g[r > 0], g[r == 0]
        if len(yes) and len(no):
            scores.append(np.mean([(a > b) + .5 * (a == b) for a in yes for b in no]))
    return np.array(scores)


def fair_order(data, kept, test, splits=(10, 11)):
    """Hide type A in a square, rebuild every type's features without A, predict all types, rank A."""
    south = data["south_delhi"].to_numpy()
    shops = {n: data[f"n__{n}"].to_numpy() for n in kept}
    cases = [(i, a) for i in np.flatnonzero(south) for a in kept if shops[a][i] > 0]
    guess = {(i, a): {} for i, a in cases}
    for b in kept:
        base = features_for(data, b)
        rows = base.loc[[i for i, _ in cases]].copy()
        seen = np.array([np.expm1(base.at[i, "others_here"]) - (0 if a == b else shops[a][i]) for i, a in cases])
        rows["others_here"] = np.log1p(np.clip(seen, 0, None))       # what is left when A's shops are gone
        where = np.array([i for i, _ in cases])
        for split in splits:
            got = {}
            def watch(m, predict, X, train, hidden):
                pick = hidden[where]
                if pick.any():
                    got.setdefault(m, np.zeros(len(cases)))[pick] = predict(rows[pick])
            need = NEEDS[test[b]["chosen"]]
            hidden_predictions(data, b, split, {m: FIT[m] for m in need}, watch=watch)
            value = blend(got["poisson"], got["boosted_street"]) if test[b]["chosen"] == "blend" else got[need[0]]
            for case, v in zip(cases, value):
                guess[case][b] = guess[case].get(b, 0) + v / len(splits)
    model, popular = [], []
    city = {b: shops[b][~south].mean() for b in kept}                # popularity measured outside South Delhi
    for i, a in cases:
        absent = [b for b in kept if shops[b][i] == 0]
        if absent:
            for scores, out in ((guess[(i, a)], model), (city, popular)):
                out.append(np.mean([(scores[a] > scores[b]) + .5 * (scores[a] == scores[b]) for b in absent]))
    return np.array(model), np.array(popular), np.array([i for i, a in cases if any(shops[b][i] == 0 for b in kept)])


def main():
    cells, is_survey = load()
    data = cells[~is_survey].reset_index(drop=True)
    test = json.loads((REPORTS / "model_test.json").read_text())
    hidden = np.load(PROCESSED / "hidden_predictions.npz")
    kept = [n for n in TYPES if test[n].get("kept")]
    south = data["south_delhi"].to_numpy()
    real = np.array([data[f"n__{n}"] for n in kept]).T[south]
    model = np.array([hidden[f"{n}|{test[n]['chosen']}"] for n in kept]).T[south]
    popular = np.tile(np.array([hidden[f"{n}|city_average"].mean() for n in kept]), (len(real), 1))
    a, b = order_quality(real, model), order_quality(real, popular)
    rng = np.random.default_rng(0)
    diff = [np.mean((a - b)[rng.integers(0, len(a), len(a))]) for _ in range(2000)]
    out = {"types_in_a_square": {"squares": len(a), "model": round(float(a.mean()), 3), "popularity_order": round(float(b.mean()), 3),
                                 "difference_95": [round(float(v), 3) for v in np.percentile(diff, [2.5, 97.5])]}}
    print("fair test: hiding one type at a time (a few minutes)", flush=True)
    model_fair, popular_fair, square = fair_order(data, kept, test)
    names = np.unique(square)
    diff = []
    for _ in range(2000):                                            # redraw whole squares
        pick = rng.choice(names, len(names))
        take = np.concatenate([np.flatnonzero(square == s) for s in pick])
        diff.append((model_fair - popular_fair)[take].mean())
    out["first_unfair_version"] = out.pop("types_in_a_square")
    out["hide_one_type"] = {"cases": len(model_fair), "model": round(float(model_fair.mean()), 3),
                            "popularity_order": round(float(popular_fair.mean()), 3),
                            "difference_95": [round(float(v), 3) for v in np.percentile(diff, [2.5, 97.5])]}
    groups = {}
    for n in kept:
        near = (data[f"others_here__{n}"] + data[f"others_around__{n}"]).to_numpy()
        medium = (near >= GOOD_NEIGHBOURHOOD) & (test[n]["wins"] >= .95)
        y, p, q = data[f"n__{n}"].to_numpy(), hidden[f"{n}|{test[n]['chosen']}"], hidden[f"{n}|{test[n]['best_simple']}"]
        for word, mask in (("Medium", medium & south), ("Low", ~medium & south)):
            g = groups.setdefault(word, {"squares": 0, "shops": 0, "model": 0.0, "simple": 0.0})
            g["squares"] += int(mask.sum()); g["shops"] += int(y[mask].sum())
            g["model"] += float(deviance(y[mask], p[mask]).sum()); g["simple"] += float(deviance(y[mask], q[mask]).sum())
    out["confidence"] = {w: {"squares_x_types": g["squares"], "shops": g["shops"], "error_cut_vs_simple": round(1 - g["model"] / g["simple"], 3)} for w, g in groups.items()}
    (REPORTS / "rank_check.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
