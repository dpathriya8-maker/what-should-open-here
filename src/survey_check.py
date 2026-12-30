"""The final exam: a street survey done on foot against the app. Reads the survey, never writes to it.

    python -m src.survey_check

Works as soon as survey/survey_sheet.csv has rows. An area is only counted once every row for it is complete enough:
rows with an unknown area or category are listed, not repaired or guessed.
"""
import csv
import json

from .config import APP_DATA, REPORTS, ROOT, SURVEY_AREAS, SURVEY_CATEGORIES, cell_of

SURVEY = ROOT / "survey" / "survey_sheet.csv"


def read_survey(path=SURVEY):
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = [r for r in csv.DictReader(f) if any((v or "").strip() for v in r.values())]
    areas = {a.lower(): a for a in SURVEY_AREAS}
    good, problems, seen = [], [], set()
    for number, r in enumerate(rows, start=2):
        area, category = areas.get((r.get("area") or "").strip().lower()), (r.get("category") or "").strip().lower()
        if area is None or category not in SURVEY_CATEGORIES:
            problems.append(f"line {number}: unknown {'area' if area is None else 'category'}")
            continue
        name = (r.get("shop_name") or "").strip().lower()
        if name and (area, category, name) in seen:
            problems.append(f"line {number}: same shop twice, counted once")
            continue
        seen.add((area, category, name))
        good.append((area, SURVEY_CATEGORIES[category]))
    return good, problems


def rank_agreement(a, b):
    """Of all pairs that differ in both lists, the share put in the same order. 0.5 = coin toss."""
    same = total = 0
    for i in range(len(a)):
        for j in range(i + 1, len(a)):
            if a[i] != a[j] and b[i] != b[j]:
                total += 1
                same += (a[i] - a[j]) * (b[i] - b[j]) > 0
    return (same / total, total) if total else (None, 0)


def check(path=SURVEY, app_file=APP_DATA / "areas.json"):
    good, problems = read_survey(path)
    if not good:
        return {"status": "waiting", "message": "The survey sheet has no shops yet. Nothing was checked.", "problems": problems}
    app = json.loads(app_file.read_text(encoding="utf-8"))
    by_name = {a["survey"]: a for a in app["areas"] if a["survey"]}
    surveyed = {a for a, _ in good}
    table, skipped = [], []
    for area in SURVEY_AREAS:
        if area not in surveyed:
            continue
        if area not in by_name:
            skipped.append(f"{area}: outside the app's map")
            continue
        for kind in sorted(set(SURVEY_CATEGORIES.values())):
            real = sum(1 for x in good if x == (area, kind))
            t = by_name[area]["types"].get(kind)
            if t is None:
                skipped.append(f"{area}, {kind}: this type is not judged by the app")
                continue
            table.append({"area": area, "type": kind, "real": real, "mapped": t["mapped"], "expected": t["expected"]})
    out = {"status": "checked", "areas": len(surveyed), "rows": table, "skipped": skipped, "problems": problems}
    if table:
        real = [r["real"] for r in table]
        total = sum(real)
        out["map_shows"] = round(sum(min(r["mapped"], r["real"]) for r in table) / total, 3) if total else None
        for key in ("expected", "mapped"):
            share, pairs = rank_agreement([r[key] for r in table], real)
            out[f"order_agreement_{key}"] = {"share": None if share is None else round(share, 3), "pairs": pairs}
        out["note"] = "0.5 = no better than a coin toss. Few areas, so treat this as a reality check, not proof."
    return out


if __name__ == "__main__":
    result = check()
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "survey_check.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(result, indent=1, ensure_ascii=False))
