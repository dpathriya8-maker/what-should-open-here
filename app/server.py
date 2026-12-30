"""The web server. Run:  python -m app.server   then open http://127.0.0.1:8013

It only listens on this computer (127.0.0.1), so nobody else can open it.
"""
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import core
from .agent.agent import ask
from .agent.llm import pick_model

HERE = Path(__file__).parent
app = FastAPI(title="What should open here?", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.exception_handler(core.OutsideArea)
def outside(_: Request, problem: core.OutsideArea):
    return JSONResponse({"detail": str(problem)}, status_code=404)


@app.exception_handler(ValueError)
def bad_input(_: Request, problem: ValueError):
    return JSONResponse({"detail": str(problem)}, status_code=422)


@app.middleware("http")
async def headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
                                                   "worker-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'")
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "public, max-age=86400" if request.url.path.startswith("/static/vendor") else "no-cache"
    return response


@app.get("/api/meta")
def meta():
    """Shop types, test results and dates."""
    test = core.load("test")
    s = [a["box"] for a in core.load("areas")["areas"]]
    model = pick_model()
    return {"types": core.type_labels(), "test": test["types"], "ranges": test["ranges"], "shops_date": core.nice_date(),
            "bounds": [min(b[0] for b in s), min(b[1] for b in s), max(b[2] for b in s), max(b[3] for b in s)],
            "areas": len(s), "ask_mode": model.label, "ask_is_ai": model.is_ai}


@app.get("/api/map")
def map_squares():
    """All squares as map shapes. v_* = 0 nothing, 1 weak hint, 2 clear gap, -1 too little mapped to judge."""
    features = []
    for a in core.load("areas")["areas"]:
        w, s, e, n = a["box"]
        props = {"id": a["id"], "name": a["name"]}
        for kind, t in a["types"].items():
            props[f"v_{kind}"] = core.level(a, t) if core.judged(a) else -1
        props["v_any"] = max(v for k, v in props.items() if k.startswith("v_"))
        features.append({"type": "Feature", "id": a["id"], "properties": props,
                         "geometry": {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, n], [w, n], [w, s]]]}})
    return {"type": "FeatureCollection", "features": features}


@app.get("/api/area/{area_id}")
def area(area_id: int):
    return core.report(area_id)


@app.get("/api/locate")
def locate(lat: float, lon: float):
    return {"area": core.locate(lat, lon)["id"]}


@app.get("/api/search")
def search(q: str = ""):
    return core.search(q[:60])


@app.get("/api/competitors/{area_id}/{kind}")
def competitors(area_id: int, kind: str):
    return core.competitors(core.get_area(area_id), kind, 60)


@app.get("/api/best/{kind}")
def best(kind: str):
    return core.best_areas(kind)


@app.get("/api/compare")
def compare(a: int, b: int):
    return core.compare(a, b)


class Costs(BaseModel):
    rent: float
    other_fixed: float
    price: float
    cost_per_sale: float
    customers_per_day: float
    days_open: float
    setup: float = 0


@app.post("/api/costs")
def costs(c: Costs):
    return core.break_even(**c.model_dump())


class Question(BaseModel):
    question: str = Field(max_length=400)
    area: int | None = None


@app.post("/api/ask")
def ask_area(q: Question):
    if q.area is not None:
        core.get_area(q.area)
    return ask(q.question, q.area)


BASEMAP = {"land", "roads", "metro"}


@app.get("/api/basemap/{name}")
def basemap(name: str):
    if name not in BASEMAP:
        raise HTTPException(404, "No such map layer.")
    return FileResponse(core.DATA / f"basemap_{name}.json", media_type="application/json")


app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")


@app.get("/")
def home():
    return FileResponse(HERE / "static" / "index.html")


if __name__ == "__main__":
    import uvicorn
    print("\n  Open this in your browser:  http://127.0.0.1:8013\n  To stop: press Ctrl + C here\n")
    uvicorn.run(app, host="127.0.0.1", port=8013, log_level="warning")
