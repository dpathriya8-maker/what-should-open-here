"""The survey is the final outside test: read only, never used in training, never repaired."""
import re

from src.config import ROOT
from src.survey_check import SURVEY, check, rank_agreement, read_survey

HEAD = "area,visit_date,visit_time,shop_name,category,price_level,footfall_per_hour,notes\n"


def test_no_code_writes_to_the_survey():
    for f in [*ROOT.glob("src/*.py"), *ROOT.glob("app/**/*.py"), ROOT / "rebuild.py"]:
        text = f.read_text(encoding="utf-8")
        if "survey_sheet" in text:
            assert f.name == "survey_check.py"
            assert not re.search(r"SURVEY\.(write|open|unlink)|open\(path[^)]*[\"'][wa]", text)


def test_training_never_reads_the_survey():
    for name in ("train", "build_table", "make_app_data"):
        assert "survey_sheet" not in (ROOT / "src" / f"{name}.py").read_text(encoding="utf-8")


def test_header_is_untouched():
    assert SURVEY.read_text(encoding="utf-8-sig").splitlines()[0] + "\n" == HEAD


def test_empty_sheet_waits(tmp_path):
    f = tmp_path / "s.csv"
    f.write_text(HEAD)
    assert check(f)["status"] == "waiting"


def test_filled_sheet_is_checked_and_bad_rows_are_listed(tmp_path):
    """Made-up rows, only to prove the check runs."""
    f = tmp_path / "s.csv"
    f.write_text(HEAD + "SDA,,,A,cafe,1,,\nSDA,,,A,cafe,1,,\nsda,,,B,cafe,2,,\nSDA,,,C,pharmacy,1,,\nMars,,,D,cafe,1,,\nKamla Nagar,,,E,gym,1,,\n")
    out = check(f)
    assert out["status"] == "checked"
    assert next(r for r in out["rows"] if r["type"] == "cafe")["real"] == 2
    assert any("unknown area" in p for p in out["problems"]) and any("twice" in p for p in out["problems"])
    assert any("Kamla Nagar" in s for s in out["skipped"])


def test_rank_agreement():
    assert rank_agreement([1, 2, 3], [10, 20, 30]) == (1.0, 3)
    assert rank_agreement([3, 2, 1], [1, 2, 3]) == (0.0, 3)
    assert rank_agreement([1, 1], [1, 2])[0] is None
