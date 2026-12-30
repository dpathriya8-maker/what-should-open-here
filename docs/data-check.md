# Data check: how good is the data?

**Short answer: good for roads, land and buildings; poor for shops.** The shop map is from 6 Nov 2019 and shows only a
small part of the real shops. So the model learns *mapped* shops, not real shops.

## Sources
| What | Source | Date | Licence |
|---|---|---|---|
| Shops, metro stations, bus stops, schools, hospitals, offices, banks, hotels | OpenStreetMap points, from [codefeeder/POI](https://github.com/codefeeder/POI) | 6 Nov 2019 | ODbL 1.0 |
| Roads, land use, water, metro lines, buildings and heights | OpenStreetMap, Overture Maps and Google Open Buildings, from [isometric-delhi](https://github.com/rohilla-aditya/isometric-delhi) | Nov 2026 | ODbL 1.0; heights partly CC BY 4.0 |
| Delhi boundary | [DataMeet](https://github.com/datameet/Municipal_Spatial_Data) | undated | CC BY-SA 2.5 India |

Each source is pinned to one exact version in `src/get_data.py`.

**Not available here:** population (WorldPop) and night lights, because I could not reach those servers while building this. No
number was invented for them. Street length and home-land share stand in for "many people live here", and are named as
what they are.

## Test against well-known places
| Place | Published number | On our map | Share |
|---|---|---|---|
| Khan Market | [154 original shops](https://en.wikipedia.org/wiki/Khan_Market) | 20 businesses within 250 m | about 13% |
| Hauz Khas Village | [67 eateries](https://www.millenniumpost.in/crammed-illegal-food-joints-a-constant-threat-204991); court papers say [120](https://zeenews.india.com/delhi/delhi-hc-questions-licences-to-restaurants-in-hauz-khas-village-2026589.html) | 20 businesses within 250 m | well under a third |
| Pharmacies, all Delhi | [more than 25,000 chemist shops](https://www.pressreader.com/india/millennium-post/20180417/281676845501098) (drug department estimate, 2018) | 111 | about 0.4% |

The published numbers count slightly different things (all shops, eateries, licences), so the shares are rough. The
message is not: most shops are missing.

## Which types have enough examples?
Needed: 60 mapped shops in 40 squares, not counting the survey squares (fixed before training).

| Tested | Dropped: too few |
|---|---|
| fast food, restaurant, cafe, convenience, supermarket, pharmacy, salon, bakery | **gym** (27), clothes (88 but in only 38 squares), dairy (42), fruit & vegetable (37), books & stationery (46), mobile (64 but in only 34 squares) |

Gym was one of the 6 types in the README. It cannot be judged with this data.

## Other limits
- Only map *points* are in the 2019 file. Shops drawn as building outlines are missing.
- Shops are from 2019 and roads from 2026. New metro stations opened after 2019 are missing.
- The building source leaves out small buildings in crowded squares, so only buildings above 300 m2 are used.
- 331 street vendors in one place (one 2015 NGO import) were removed: they carried people's names and photos.
- Mapped shops cluster where volunteers were active. A feature called `map_detail` lets the model see that.
