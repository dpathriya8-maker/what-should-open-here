![Map of South Delhi with shop gaps marked](docs/cover.png)

# What Should Open Here?

A map that shows which kinds of shop are missing in each part of South Delhi, for someone choosing where to open one.

**Pick a 500 m square. See what it has fewer of than similar places, how sure the model is, and why.**

`FastAPI` · `MapLibre` · `XGBoost` · `OpenStreetMap`

![A square in Lajpat Nagar with fewer cafes than usual on the map](docs/screenshots/desktop-place.png)

## The project on one page

<a href="docs/poster.png"><img src="docs/poster.png" width="480" alt="Poster: the problem, what I built and the result. The model beat simple guesses for 7 of 8 shop types"></a>

## The problem

People often choose a shop location by walking around and guessing. The useful question is: compared with similar areas, what is this one missing?

## What you can do

| View | What you get |
|---|---|
| This place | One clear answer, a likely range, how sure it is, the reasons and the risks |
| Best areas | The strongest gaps for one type of shop |
| Compare | Two squares side by side |
| Costs | Break-even from numbers you type in |
| Ask | A one-page report with things to check in person |

<img src="docs/screenshots/desktop-best-areas.png" width="620" alt="Best areas for one shop type"> <img src="docs/screenshots/phone-place.png" width="170" alt="The same view on a phone">

## Product decisions

- **No "chance of success" score.** The data has almost no record of shops that closed, so any percentage would be made up. [Why](docs/why-no-success-score.md).
- **It says "too little mapped to judge".** That is the answer for 694 of 973 squares. A blank is better than a wrong answer.
- **Confidence can never be High** while the shop map is this old.
- **Weak shop types are removed.** A type stays only if the model beats three simple guesses.
- **Works offline,** with no account or key.

## Does the model work?

I hid whole 3 km blocks of Delhi and asked the model to predict their shops. Lower error is better.

| Shop type | City average | Similar squares | Busy-street rule | Model | Kept |
|---|---|---|---|---|---|
| Fast food | 0.333 | 0.144 | 0.144 | **0.129** | Yes |
| Cafe | 0.250 | 0.117 | 0.112 | **0.098** | Yes |
| Convenience store | 0.166 | 0.091 | 0.089 | **0.075** | Yes |
| Supermarket | 0.098 | 0.090 | 0.068 | **0.065** | Yes |
| Pharmacy | 0.180 | 0.101 | 0.088 | **0.076** | Yes |
| Salon | 0.110 | 0.057 | 0.054 | **0.045** | Yes |
| Bakery and sweets | 0.107 | 0.072 | 0.064 | **0.056** | Yes |
| Restaurant | 0.461 | 0.193 | 0.228 | 0.180 | No, not reliable enough |

The model is far better than the city average, but only 5 to 17% better than the simple rule "more shops open where shops already are". For ranking squares, it is no better than that rule.

## Limits

- **The shop map is from November 2019 and misses most shops.** It shows 20 businesses near Khan Market, which has about 154. [Data check](docs/data-check.md).
- There is no data on rent, income, sales or footfall.
- The real test is a street survey, and that has not been done yet.
- A gap is a reason to visit an area. It is not advice to open a shop.

## Run it

```bash
pip install -r requirements-app.txt
python -m app.server        # then open http://127.0.0.1:8013
```

Tests: `pip install -r requirements.txt`, then `python -m pytest`. To rebuild the data and model, run `python rebuild.py` (about 40 minutes).

## Data credits

Map data © OpenStreetMap contributors, [ODbL](https://www.openstreetmap.org/copyright). Also Overture Maps, Google Open Buildings (CC BY 4.0) and DataMeet (CC BY-SA 2.5 India). The tables in `app/data` are made from OpenStreetMap, so they stay under ODbL. Map software: MapLibre GL JS (BSD-3). Typeface: Anek Latin (OFL).
