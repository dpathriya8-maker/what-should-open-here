"""The agent's tools. Each one returns plain facts from app/core.py. The agent has no other source of numbers."""
from .. import core

TOOLS = {
    "find_place": {"about": "Find a South Delhi place by name. Returns its area id.", "args": {"name": "text"}},
    "area_facts": {"about": "Roads, transport, schools and mapped businesses of one area.", "args": {"area": "number"}},
    "gap_scores": {"about": "Model result for every shop type in one area: mapped, expected, range, gap score, confidence, reasons.", "args": {"area": "number"}},
    "competitors": {"about": "Mapped shops of one type within 1 km.", "args": {"area": "number", "type": "shop type"}},
    "best_areas": {"about": "Areas with the largest gap for one shop type.", "args": {"type": "shop type"}},
    "compare_areas": {"about": "Model result for two areas side by side.", "args": {"first": "number", "second": "number"}},
    "model_test": {"about": "How well the model did on hidden areas, and how much of the map can be judged.", "args": {}},
    "break_even": {"about": "Monthly profit and break-even, from numbers the user gave. Never fill in missing numbers.",
                   "args": {"rent": "number", "other_fixed": "number", "price": "number", "cost_per_sale": "number",
                            "customers_per_day": "number", "days_open": "number"}},
}


def slim(options):
    return [{k: o[k] for k in ("type", "label", "many", "mapped", "expected", "low", "high", "score", "confidence")}
            | {"finding": ("no clear gap", "weak hint of a gap", "clear gap")[o["level"]]}
            | {"reasons": [f"{r['text']} ({'raises' if r['effect'] == 'up' else 'lowers'} the expected number)" for r in o["reasons"][:3]]}
            for o in options]


def run(name, args):
    """Run one tool. Mistakes come back as a message the agent can read, never as a crash."""
    try:
        if name == "find_place":
            found = core.search(str(args["name"]), 3)
            return {"asked": str(args["name"]), "places": [{"name": p["name"], "area": p["area"]} for p in found]} if found else {"error": "No such place in South Delhi."}
        if name == "area_facts":
            area = core.get_area(int(args["area"]))
            return {"area": area["id"], "name": area["name"], "facts": core.facts(area), "risks": core.risks(area), "shops_date": core.nice_date()}
        if name == "gap_scores":
            area = core.get_area(int(args["area"]))
            return {"area": area["id"], "name": area["name"], "enough_mapped": core.judged(area), "options": slim(core.options_for(area))}
        if name == "competitors":
            found = core.competitors(core.get_area(int(args["area"])), str(args["type"]), 5)
            return {**found, "shops": [{"name": s["name"], "km": s["km"]} for s in found["shops"]]}
        if name == "best_areas":
            return core.best_areas(str(args["type"]), 5)
        if name == "compare_areas":
            both = core.compare(int(args["first"]), int(args["second"]))
            return {"a": both["a"]["name"], "b": both["b"]["name"],
                    "rows": [{"label": r["label"], **{f"{s}_{k}": r[s][k] for s in "ab" for k in ("mapped", "expected", "score", "confidence")}} for r in both["rows"]]}
        if name == "model_test":
            return core.model_test()
        if name == "break_even":
            return core.break_even(**{k: float(args[k]) for k in TOOLS["break_even"]["args"]})
        return {"error": f"There is no tool called {name}."}
    except KeyError as missing:
        return {"error": f"Missing input: {missing}"}
    except (ValueError, TypeError) as problem:
        return {"error": str(problem)}
