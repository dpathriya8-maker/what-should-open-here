"""Do the data steps and the honest test do what the README says?"""
import numpy as np
import pandas as pd
import pytest

from src.build_table import find_shops, is_business, other_shops, types_of
from src.config import CELL_M, SURVEY_AREAS, TYPES, cell_of, to_lonlat, to_metres
from src.get_data import KEEP_TAGS, PlainUnpickler, clean_points
from src.train import block_folds, block_ids, deviance, hidden_predictions, touching


def grid(n=18):
    cells = pd.DataFrame([(c, r) for c in range(n) for r in range(n)], columns=["col", "row"])
    return cells


def test_metres_and_back():
    lon, lat = to_lonlat(*to_metres(77.2, 28.55))
    assert abs(lon - 77.2) < 1e-9 and abs(lat - 28.55) < 1e-9


def test_no_personal_tags_are_kept():
    assert not KEEP_TAGS & {"owner", "operator", "phone", "email", "image", "contact:phone"}
    out = clean_points([{"id": 1, "lat": 1, "lon": 1, "tags": {"shop": "clothes", "owner": "A Person", "phone": "1"}},
                        {"id": 2, "lat": 1, "lon": 1, "tags": {"shop": "street_vendor", "name": "x"}}])
    assert [p["tags"] for p in out] == [{"shop": "clothes"}]


def test_pickle_reader_refuses_code():
    import io, os, pickle
    class Bad:
        def __reduce__(self):
            return os.system, ("echo bad",)
    with pytest.raises(pickle.UnpicklingError):
        PlainUnpickler(io.BytesIO(pickle.dumps(Bad()))).load()


def test_double_entries_count_once():
    p = lambda i, d=0: {"id": i, "lat": 28.55 + d, "lon": 77.2, "tags": {"amenity": "cafe", "name": "Same"}}
    assert len(find_shops([p(1), p(2, 0.0001), p(3, 0.01)])) == 2


def test_own_type_never_leaks_into_other_shops():
    """A place that is a cafe AND a bakery must not be counted as an 'other shop' for either type."""
    cells = grid(3)
    middle = 1.5 * CELL_M
    both = {"types": ["cafe", "bakery"], "x": middle, "y": middle}
    plain = {"types": [], "x": middle, "y": middle}
    out = other_shops(cells, [both, plain])
    i = cells.index[(cells.col == 1) & (cells.row == 1)][0]
    assert out.at[i, "others_here__cafe"] == 1 and out.at[i, "others_here__bakery"] == 1
    assert out.at[i, "others_here__pharmacy"] == 2


def test_blocks_stay_whole_and_neighbours_are_dropped():
    cells = grid()
    fold = block_folds(cells, seed=3)
    assert all(len(set(fold[block_ids(cells) == b])) == 1 for b in block_ids(cells).unique())
    test = fold == 0
    train = ~touching(cells, test)
    hidden = set(zip(cells.col[test], cells.row[test]))
    for c, r in zip(cells.col[train], cells.row[train]):
        assert not any((c + i, r + j) in hidden for i in (-1, 0, 1) for j in (-1, 0, 1))


def test_banned_squares_are_never_trained_on(monkeypatch):
    """Give the survey squares an absurd count. If any model saw them, predictions would jump."""
    import src.train as t
    cells = grid()
    cells["n__cafe"] = 1
    banned = np.zeros(len(cells), bool)
    banned[[5, 100, 200]] = True
    cells.loc[banned, "n__cafe"] = 10_000
    monkeypatch.setattr(t, "features_for", lambda c, n: pd.DataFrame({"others_here": 0.0, "others_around": 0.0}, index=c.index))
    out = hidden_predictions(cells, "cafe", 1, {"city_average": t.fit_city_average}, banned)
    assert np.allclose(out["city_average"], 1)


def test_deviance():
    assert deviance(np.array([2.0]), np.array([2.0]))[0] == 0
    assert deviance(np.array([0.0]), np.array([0.5]))[0] == pytest.approx(1.0)


def test_types_and_survey_squares():
    assert types_of({"shop": "chemist"}) == ["pharmacy"] and types_of({"amenity": "bank"}) == []
    assert not is_business({"shop": "vacant"})
    assert len({cell_of(lon, lat) for lat, lon in SURVEY_AREAS.values()}) == 6
    assert set(TYPES) >= {"fast_food", "cafe", "convenience", "pharmacy", "salon", "gym"}
