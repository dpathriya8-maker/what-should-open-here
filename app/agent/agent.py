"""The agent loop: ask the model for a step, run the tool, repeat, then write a one-page report.

Safety, in order: 1) questions we have no data for are answered with "no data", whatever the model wants;
2) at most 6 tool steps; 3) every number in the model's text must exist in a tool result, else the text is thrown away;
4) the report's own numbers come straight from the tools; 5) every run is saved as a trace.
"""
import json
import os
import time
import uuid
from pathlib import Path

from .. import core
from . import tools
from .llm import Offline, kind_in, on_topic, pick_model, places_in
from .rules import NO_DATA, invented_numbers, missing_topics, outside_place

MAX_STEPS = 6
TRACES = Path(__file__).resolve().parents[2] / "traces"
FORBIDDEN = ("will succeed", "guaranteed", "sure to", "chance of success", "success rate", "certain to")
VISIT = [
    "Walk every lane in the square and count the real shops of this type. The map misses most of them.",
    "Stand there on a weekday and a Sunday, 6 to 8 pm. Count people passing for 10 minutes.",
    "Look for shut shops of this type. Ask the neighbours why they closed.",
    "Ask two or three brokers for the rent and deposit in that exact lane.",
    "Ask five people where they go for this today, and what annoys them about it.",
    "Check that the building may be used for a shop, and which licences you need.",
]


def ask(question, area=None, model=None, save=True):
    model = model or pick_model()
    question = " ".join(str(question).split())[:400]
    trace = {"id": uuid.uuid4().hex[:10], "time": time.strftime("%Y-%m-%d %H:%M:%S"), "question": question, "area": area,
             "model": model.label, "steps": [], "events": []}
    report = _answer(question, area, model, trace)
    report.update(mode=model.label, is_ai=model.is_ai, trace=trace["id"], steps=[s["tool"] for s in trace["steps"]])
    trace["report"] = report
    if save and os.environ.get("TRACES", "on") != "off":           # switch off on a public server
        TRACES.mkdir(exist_ok=True)
        (TRACES / f"{trace['id']}.json").write_text(json.dumps(trace, indent=1, ensure_ascii=False), encoding="utf-8")
    return report


def refuse(title, text, offer="You can ask about gaps, nearby shops, the best areas for a shop type, or your own costs."):
    return {"kind": "no_data", "title": title, "answer": text, "sections": [], "visit": [], "offer": offer}


def _answer(question, area, model, trace):
    if len(question) < 4:
        return refuse("Ask a full question", "For example: what is missing in Saket?")
    outside = outside_place(question)
    if outside and not places_in(question):
        trace["events"].append(f"outside: {outside}")
        return refuse(f"{outside} is outside this map", "This app only covers South Delhi, so there is nothing honest to say about it.")

    if not on_topic(question) and not missing_topics(question):
        trace["events"].append("off topic")
        return refuse("That is not about shops here", "I can only help with shop gaps, places and costs in South Delhi.")

    missing = missing_topics(question)
    no_data = [f"I have no data on {NO_DATA[m][1]}." for m in missing]
    money = Offline.money(question.lower())
    if money:                                                     # the user gave all the numbers, so sums are fine
        missing = [m for m in missing if m not in ("rent", "earnings")]
        no_data = [f"I have no data on {NO_DATA[m][1]}." for m in missing]
    asks_more = bool(money) or any(w in question.lower() for w in ("gap", "what is missing", "what's missing", "competitor", "how many shops", "compare", "which business", "what business", "what should", "what shop", "facts", "nearby"))
    if missing and not asks_more:
        trace["events"].append(f"no data: {', '.join(missing)}")
        return refuse("No data for that", " ".join(no_data))

    kind = kind_in(question)
    dropped = core.load("test")["types"]
    if kind and kind not in core.type_labels():
        why = dropped[kind].get("reason", "not enough data")
        why = "in my tests the model did not clearly beat a simple guess" if "resamples" in why else why
        trace["events"].append(f"type not judged: {kind}")
        return refuse(f"{dropped[kind]['label']} is not judged", f"I tested this type and left it out: {why}. A guess here would not be honest.")

    if outside:
        no_data.append(f"{outside} is outside this map, so I left it out.")

    text = ""
    for _ in range(MAX_STEPS):
        try:
            step = model.next(question, area, trace["steps"])
        except Exception as problem:                              # server down, bad format...
            trace["events"].append(f"model problem: {type(problem).__name__}")
            model = Offline()
            continue
        if "tool" not in step:
            text = str(step.get("text", "")).strip()
            break
        args = step.get("args") if isinstance(step.get("args"), dict) else {}
        trace["steps"].append({"tool": str(step["tool"]), "args": args, "result": tools.run(step["tool"], args)})
    else:
        trace["events"].append("step limit reached")

    results = {s["tool"]: s["result"] for s in trace["steps"] if "error" not in s["result"]}
    asked = [s["result"]["asked"] for s in trace["steps"] if "asked" in s["result"]]
    if text:
        bad = invented_numbers(text, [question, [s["result"] for s in trace["steps"]]])
        promise = next((w for w in FORBIDDEN if w in text.lower()), None)
        if bad or promise:
            trace["events"].append(f"model text removed: {'numbers not from tools ' + str(bad) if bad else 'promise: ' + promise}")
            text = ""
    return write_report(results, text, no_data, trace, asked)


def option_line(o):
    return (f"{o['label']}: {o['mapped']} on the map, about {o['expected']:.1f} expected (likely range {o['low']} to {o['high']}). "
            f"{o['finding'][0].upper() + o['finding'][1:]}, score {o['score']} of 100, {o['confidence'].lower()} confidence.")


def write_report(results, text, no_data, trace, asked=()):
    """The page. Built from tool results only; the model's text, if it passed the checks, goes on top."""
    sections, title, own, visit = [], "Report", "", VISIT
    if "break_even" in results:
        r = results["break_even"]
        title = "Your costs"
        if r["break_even_customers"] is None:
            own = "Each sale costs you as much as it brings in, so no number of customers makes this work."
        else:
            own = (f"You need {r['break_even_customers']} customers a day to cover costs. With your numbers the month ends at "
                   f"Rs {r['profit']:,}{' (a loss)' if r['profit'] < 0 else ''}.")
        sections.append({"head": "The sums", "items": [f"Sales Rs {r['sales']:,} a month", f"Fixed costs Rs {r['fixed']:,} a month", f"You keep Rs {r['margin']:g} per bill"]})
        visit = [VISIT[1], VISIT[3]]
    elif "model_test" in results:
        r = results["model_test"]
        title = "How far can you trust this?"
        own = "As a hint for where to walk, yes. As a reason to invest, no."
        sections.append({"head": "How the model did on hidden areas", "items": [f"{t['label']}: {t['error_cut_percent']}% less error than the best simple guess, learned from {t['learned_from_shops']} mapped shops" for t in r["types"]]})
        sections.append({"head": "How much it can judge", "items": [f"{r['judged_squares']} of {r['all_squares']} squares have enough on the map."]})
        visit = []
    elif "best_areas" in results:
        r = results["best_areas"]
        title = f"Where the map shows fewer {r['many']} than usual"
        own = (f"{r['found']} squares show at least a weak hint, {r['clear']} of them a clear gap. The strongest come first."
               if r["found"] else "No square shows even a weak hint for this type. That is a real answer: the map gives no reason to pick one area over another.")
        sections.append({"head": "Areas to look at", "items": [f"{a['name']}: {a['mapped']} on the map, about {a['expected']:.1f} expected, {'clear gap' if a['level'] == 2 else 'weak hint'}, {a['confidence'].lower()} confidence" for a in r["areas"]] or ["None"]})
    elif "compare_areas" in results:
        r = results["compare_areas"]
        title = " and ".join(asked) if len(asked) == 2 else f"{r['a']} and {r['b']}"
        own = "The same shop types in both places. A higher score means a bigger gap on the map, not a better business."
        sections.append({"head": "Side by side", "items": [f"{x['label']}: score {x['a_score']} in {r['a']} ({x['a_mapped']} on the map), {x['b_score']} in {r['b']} ({x['b_mapped']} on the map)" for x in r["rows"]]})
    elif "gap_scores" in results:
        r = results["gap_scores"]
        title = f"{asked[0]} (map square: {r['name']})" if asked and core.plain(asked[0]) not in core.plain(r["name"]) else r["name"]
        rival = results.get("competitors")
        asked = next((o for o in r["options"] if rival and o["type"] == rival["type"]), r["options"][0])
        numbers = f"{asked['mapped']} on the map, about {asked['expected']:.1f} expected"
        own = ("Too few businesses are mapped around here to judge any shop type. Go and look." if not r["enough_mapped"] else
               f"{'There are fewer' if asked['finding'] == 'clear gap' else 'A weak hint: fewer'} {asked['many']} than usual here: {numbers}. {asked['confidence']} confidence." if asked["finding"] != "no clear gap" else
               f"There is no clear gap for {asked['many']} here: {numbers}.")
        sections.append({"head": "What the model says", "items": [option_line(o) for o in r["options"][:4]]})
        sections.append({"head": f"Why, for {asked['many']}", "items": asked["reasons"] or ["Nothing stands out about this square."]})
        if rival:
            names = ", ".join(f"{s['name']} ({s['km']:g} km)" for s in rival["shops"][:4])
            sections.append({"head": "Already there", "items": [f"{rival['count']} mapped within {rival['within_km']:g} km" + (f": {names}" if names else "")]})
    else:
        trace["events"].append("no result")
        return refuse("Which place?", " ".join(no_data) or "Pick a square on the map, or name a place in South Delhi.")
    if "area_facts" in results:
        sections.append({"head": "What could make this wrong", "items": results["area_facts"]["risks"]})
    elif "break_even" not in results:
        sections.append({"head": "What could make this wrong", "items": [f"The shop map is from {core.nice_date()} and misses most shops.", "A gap is a place to look at, not a promise."]})
    if no_data:
        sections.append({"head": "What I cannot tell you", "items": no_data})
    return {"kind": "report", "title": title, "answer": text or own, "by_model": bool(text), "sections": sections, "visit": visit, "offer": ""}
