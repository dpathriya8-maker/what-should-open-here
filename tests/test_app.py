"""The app's answers, the cost sums, the server and the agent."""
import datetime
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient

from app import core
from app.agent import agent
from app.agent.llm import Connected, Offline, Sample
from app.agent.rules import invented_numbers
from app.server import app
from src.config import ROOT

web = TestClient(app)
OLD_MAP = (datetime.date.today() - datetime.date.fromisoformat(core.load("areas")["shops_date"])).days > 2 * 366
AREAS = core.load("areas")["areas"]
QUESTIONS = json.loads((ROOT / "tests" / "agent_questions.json").read_text(encoding="utf-8"))["questions"]


def place(name):
    return core.search(name)[0]["area"] if name else None


# --- the data the app shows
def test_every_square_makes_sense():
    assert len(AREAS) > 900
    for a in AREAS:
        for t in a["types"].values():
            assert t["expected"] >= 0 and 0 <= t["low"] <= t["high"] and 0 <= t["score"] <= 100
            assert t["confidence"] in ("Low", "Medium", "High")
            assert not (OLD_MAP and t["confidence"] == "High"), "a map older than 2 years can never give High"


def test_only_types_that_passed_the_test_are_shown():
    test = core.load("test")["types"]
    assert set(core.type_labels()) == {k for k, t in test.items() if t["kept"]}


def test_more_mapped_shops_never_raises_the_score():
    """Same expectation, more shops already there: the gap must shrink. Checked on neighbours in the data."""
    for kind in core.type_labels():
        same = {}
        for a in AREAS:
            t = a["types"][kind]
            same.setdefault(round(t["expected"], 1), []).append((t["mapped"], t["score"]))
        for rows in same.values():
            none = [s for m, s in rows if m == 0]
            many = [s for m, s in rows if m >= 3]
            if none and many:
                assert max(many) <= max(none) + 1


def test_report_has_risks_and_no_percent_promise():
    for a in AREAS[::40]:
        r = core.report(a["id"])
        assert len(r["risks"]) >= 3 and r["options"]
        assert "chance of success" not in json.dumps(r).lower()


# --- costs
def test_break_even():
    r = core.break_even(50000, 40000, 120, 50, 80, 26, 300000)
    assert r["break_even_customers"] == 50 and r["profit"] == 55600 and r["sales"] == 249600
    assert r["months_to_recover"] == 5.4


def test_break_even_edges():
    assert core.break_even(1000, 0, 10, 10, 5, 30)["break_even_customers"] is None
    assert core.break_even(0, 0, 10, 5, 0, 30)["break_even_customers"] == 0
    assert core.break_even(9e4, 0, 100, 0, 1, 30, 100)["months_to_recover"] is None
    assert core.break_even(3000, 0, 100, 0, 1, 30)["break_even_customers"] == 1
    for bad in ((-1, 0, 10, 5, 1, 30), (1, 0, 0, 0, 1, 30), (1, 0, 10, 5, 1, 0), (float("nan"), 0, 10, 5, 1, 30)):
        with pytest.raises(ValueError):
            core.break_even(*bad)


# --- the server
def test_pages_and_errors():
    assert web.get("/").status_code == 200 and "What should open here?" in web.get("/").text
    assert len(web.get("/api/map").json()["features"]) == len(AREAS)
    assert web.get("/api/area/999999").status_code == 404
    assert web.get("/api/locate?lat=28.7&lon=77.1").status_code == 404
    assert "South Delhi" in web.get("/api/locate?lat=28.7&lon=77.1").json()["detail"]
    assert web.get("/api/best/nonsense").status_code == 422
    assert web.get("/api/basemap/..%2Fareas").status_code == 404
    assert web.post("/api/costs", json={"rent": 1}).status_code == 422
    assert web.post("/api/ask", json={"question": "x" * 500}).status_code == 422


def test_search():
    for name in ("SDA", "saket", "Hauz Khas", "GK 2", "satya niketan"):
        assert web.get("/api/search", params={"q": name}).json(), name
    assert web.get("/api/search?q=zzzz").json() == []


def test_only_this_computer_can_connect():
    text = (ROOT / "app" / "server.py").read_text(encoding="utf-8")
    assert 'host="127.0.0.1"' in text and "0.0.0.0" not in text


# --- the agent
@pytest.mark.parametrize("case", QUESTIONS, ids=[c["q"][:45] for c in QUESTIONS])
def test_agent_questions(case):
    if "not judged" in case.get("says", []) and "gym" in core.type_labels():
        pytest.skip("fresh data: gym is judged now")
    r = agent.ask(case["q"], place(case["place"]), Offline(), save=False)
    assert r["kind"] == case["kind"], r
    for tool in case.get("tools", []):
        assert tool in r["steps"]
    whole = json.dumps(r, ensure_ascii=False)
    for words in case.get("says", []):
        assert words.lower() in whole.lower()
    assert not any(w in whole.lower() for w in agent.FORBIDDEN if w != "chance of success")
    if case["kind"] == "no_data":
        assert not r["sections"]


def test_report_numbers_come_from_the_tools():
    for name in ("Saket", "Satya Niketan", "Lajpat Nagar"):
        area = place(name)
        r = agent.ask("What is missing here?", area, Offline(), save=False)
        full = core.report(area)
        rivals = [core.competitors(core.get_area(area), k) for k in core.type_labels()]
        text = " ".join([r["answer"], *(i for s in r["sections"] for i in s["items"])])
        assert invented_numbers(text, [full, rivals, 100, core.nice_date()]) == []


def test_sample_good_answer_is_used_and_labelled():
    r = agent.ask("What is missing in Saket?", None, Sample("good_answer", place("Saket")), save=False)
    assert r["by_model"] and "SAMPLE" in r["mode"] and not r["is_ai"]


def test_invented_numbers_and_promises_are_removed():
    r = agent.ask("What is missing here?", place("Saket"), Sample("invents_numbers", place("Saket")), save=False)
    assert not r["by_model"] and "87431" not in json.dumps(r) and "will succeed" not in json.dumps(r)


def test_step_limit():
    r = agent.ask("What is missing here?", place("Saket"), Sample("never_stops", place("Saket")), save=False)
    assert len(r["steps"]) == agent.MAX_STEPS


def test_broken_tool_calls_do_not_crash():
    r = agent.ask("What is missing here?", place("Saket"), Sample("broken_calls", place("Saket")), save=False)
    assert r["kind"] == "report"


def test_traces_are_saved(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "TRACES", tmp_path)
    monkeypatch.setenv("TRACES", "off")
    agent.ask("What is missing here?", place("Saket"), Offline())
    assert not list(tmp_path.iterdir())                  # the switch for a public server works
    monkeypatch.setenv("TRACES", "on")
    r = agent.ask("What is missing here?", place("Saket"), Offline())
    saved = json.loads((tmp_path / f"{r['trace']}.json").read_text(encoding="utf-8"))
    assert [s["tool"] for s in saved["steps"]] == r["steps"] and saved["report"]["title"] == r["title"]


class FakeModel(BaseHTTPRequestHandler):
    """A pretend chat server on this computer, to test the real connection code without any AI."""
    replies, seen = [], []
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeModel.seen.append(body)
        content = FakeModel.replies.pop(0) if FakeModel.replies else "no json here"
        data = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
    def log_message(self, *_):
        pass


@pytest.fixture
def fake():
    server = HTTPServer(("127.0.0.1", 0), FakeModel)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    FakeModel.replies, FakeModel.seen = [], []
    yield f"http://127.0.0.1:{server.server_port}/v1"
    server.shutdown()


def test_connected_model(fake):
    area = place("Saket")
    FakeModel.replies = [json.dumps({"tool": "gap_scores", "args": {"area": area}}), 'Sure! {"text": "Read the table below and go for a walk."}']
    r = agent.ask("What is missing here?", area, Connected(fake, "test-model"), save=False)
    assert r["is_ai"] and r["by_model"] and r["answer"].startswith("Read the table")
    assert "Tool result" in FakeModel.seen[1]["messages"][-1]["content"]


def test_model_that_talks_nonsense_or_is_down_falls_back(fake):
    for url in (fake, "http://127.0.0.1:9/v1"):
        r = agent.ask("What is missing here?", place("Saket"), Connected(url, "m"), save=False)
        assert r["kind"] == "report" and not r["by_model"]


def test_no_secret_is_written_anywhere():
    for f in ROOT.glob("app/**/*.py"):
        assert not re.search(r"sk-[A-Za-z0-9]{12}|print\(.*LLM_KEY", f.read_text(encoding="utf-8"))
