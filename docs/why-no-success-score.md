# Can the app show a "chance of success"? Decision: NO

The app shows a **gap score** with a confidence word. It never shows a percentage chance of success.

## Why not
To learn success, a model needs to see shops that opened and then **survived or closed**. Checked on 23 Dec 2026:

| Possible source | What was found | Usable? |
|---|---|---|
| Closure marks in the OpenStreetMap data | **2 of 2,205** businesses are marked closed (`reports/closure_check.json`). Many shops close every year, so closures are simply not recorded. | No |
| Comparing two dated OpenStreetMap copies | 19 Oct and 6 Nov 2019 both contain all 151 central Delhi shops. 18 days is far too short to learn from. | Not yet |
| OpenStreetMap edit history (2019 to now) | I could not reach the server while building this. Even with it, "gone from the map" can mean closed, moved, merged or tidied up. OpenStreetMap editors themselves [disagree about deleting closed shops](https://www.openstreetmap.org/changeset/149796980). | Weak at best |
| [Foursquare Open Source Places](https://docs.foursquare.com/data-products/docs/places-os-data-schema) | Has a `date_closed` field, but its own guide says this is when the closure was *noted*, not when it happened. Needs a free account, so not used yet. | Maybe later |

## Exactly what data would be needed
1. A list of shops in Delhi with **type, place, opening month and closing month (or "still open")**.
2. At least about 100 closures per shop type, spread over many areas, and at least 2-3 years of history.
3. Closures checked on foot for a random sample of about 50 shops, to measure how often the list is wrong.
4. Better still: rent, shop size and rough sales, because location is only one reason a shop fails.

Possible sources: municipal health trade licences and drug licences (new, renewed, lapsed), asked for through a Right to
Information request; or my own re-survey of the same streets every 6 months.

## How it would then be built
Survival model (chance of still being open after 24 months), trained on earlier years, tested on **later** years, with a
calibration chart: of the shops given 70%, about 70% should survive. Only then would a percentage appear in the app.
