# Same-day beyond the Randstad

Amazon.nl offers same-day delivery only in the Randstad and plans to bring it to other Dutch regions in 2027 and 2028. This repository measures where one more same-day origin would reach the most people, and how much of each new area lies in the zero-emission zones whose van rules tighten on 1 January 2027 and 2028/2029.

Live page: https://nl-same-day-reach.bot-pulse.workers.dev

## What it finds (28 November 2026)

- 39.3% of Dutch residents live within 45 minutes' drive of the two Amazon sites I assume serve same-day today: the DNL1 delivery station near Schiphol and the fulfilment centre in Waddinxveen.
- One more site adds the most people in north-east Brabant, in Bernheze between 's-Hertogenbosch, Oss and Uden: 2.53 million, lifting reach to 53.5%. Valkenswaard, where a station was rumoured in October, adds 1.20 million.
- The ranking holds at 35 and 55 minutes. Five sites would reach 79.9%.
- Today 10.7% of the people reached live inside a zone, but 23.7% live in a 2 km square that touches one. In the best new area the shares are 6.1% and 15.1%.

## How it works

- **People:** CBS 100 m grid, 1 January 2025. Hidden cells (1 to 4 residents) count as 2.5.
- **Drive time:** minutes = 12.8 + 0.88 x straight-line km, fitted on 594 free-flow car routes from the public OSRM server. Mean error 4.9 minutes.
- **Threshold:** the smallest drive time that reaches Amsterdam, Rotterdam, The Hague, Utrecht and Haarlem from the two origins, rounded up: 45 minutes.
- **Search:** greedy maximal covering over 5,828 candidate points on a 2.5 km grid, plus 17 named towns for comparison.
- **Zones:** NDW emission zone polygons (CC0) with their start dates.

## What changed while building it

I started with a second delivery station for next-day parcels, after the Valkenswaard reports. Then I found Amazon's announcement of the same-day expansion for 2027 and 2028 and reframed the question around it. I also expected zones to matter most in the new regions. The data says the Randstad area is the more exposed one, mostly because of Rotterdam's large zone. Counting people inside zones understated the effect on vans, so I added the 2 km route-area stand-in.

## Decisions and trade-offs

- **Straight-line distance with a calibrated line** instead of a full road network. It is transparent, the workbook refits it with LINEST, and it is off by about 5 minutes on average.
- **Free-flow times.** Evening traffic shrinks every catchment. The threshold is calibrated on the Randstad cities, which absorbs part of that.
- **Greedy search.** At least 63% of the optimum by construction and easy to explain.
- **Residents, not orders.** Amazon has order density per postcode; the model runs the same way on it.

## Not validated yet

- Where same-day parcels leave from today and the drive time Amazon allows.
- Grid capacity and land near the best area. This is the next check.
- The 2 km squares as a stand-in for routes.
- Nobody at Amazon has seen this.

## Run it

```
python3 -m venv .venv && .venv/bin/pip install pandas numpy scipy shapely pyproj geopandas pyogrio openpyxl pillow pytest
```

Inputs in `.cache/`:
- `cbs100/cbs_vk100_2025_v1.gpkg` from https://download.cbs.nl/vierkant/100/2026-cbs_vk100_2025_v1.zip
- `ndw_zones.geojson` from https://data.ndw.nu/api/rest/static-road-data/emission-zones/v1/map
- `coropgebied_gegeneraliseerd.geojson`, `provincie_gegeneraliseerd.geojson`, `gemeente_gegeneraliseerd.geojson`, `gemeente_labelpoint.geojson` from the PDOK WFS https://service.pdok.nl/cbs/gebiedsindelingen/2025/wfs/v1_0
- `osrm_calibration.json`: 594 routes (a copy ships as `public/data/calibration.json`)

```
.venv/bin/python src/build.py    # numbers and Excel workbook (about 40 seconds)
.venv/bin/python src/maps.py     # the map
.venv/bin/python src/inject.py   # table data into the page
.venv/bin/python -m pytest -q    # tests, including that every number in the page prose matches the build
```

## Sources and licences

Residents and boundaries: CBS. Zones: NDW, CC0. Routes: OSRM on © OpenStreetMap contributors, ODbL. Amazon facts are linked on the page. Code: MIT.

Independent analysis on public data, not affiliated with or endorsed by Amazon. Built with Claude Code.

## Author

Julius Petersen, MSc Impact Entrepreneurship & Innovation, Nova SBE, Lisbon. [LinkedIn](https://www.linkedin.com/in/julius-petersen-is)
